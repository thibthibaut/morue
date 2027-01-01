#!/usr/bin/env python3
"""Reusable, low-noise loss-position benchmark: fixed-depth morue vs SF19.

Design goals (low noise):
- FIXED DEPTH searches only (contention-immune per BASELINE_E3.md §1),
  never movetime; a generous wall-clock safety cap prevents hangs and is
  flagged per row (`capped`), with the achieved depth recorded.
- FRESH ENGINE PROCESS per search (cold TT/hash) — determinism by
  construction; every (fen, depth) is additionally searched TWICE and a
  `deterministic` flag records whether move+score+nodes repeated exactly.
- morue is driven via raw UCI subprocess (it emits a single final
  `info depth D score ... nodes N` line, no PV; python-chess play()
  does not surface it). SF19 via python-chess analyse() with Threads=1,
  Hash=16, fresh process per search.
- Static evals via batch modes: morue `--eval` (stdin batch) and SF
  `eval` (batch subprocess; SF19 returns "none (in check)" for in-check
  positions -> recorded as null, row kept).
- Metadata recorded for reproducibility: engine paths + sha256, SF
  version string, requested depths, safety cap, load average, date.

Usage:
  uv run --with python-chess tools/loss_bench.py \
      --fens analysis/critical_fens.txt --depths 4,6,8 \
      --out analysis/bench --morue /Users/thibaut/ws/morue-main-ref/moruesec

Outputs (in --out dir):
  loss_bench.csv   one row per (fen, depth) — flat, diff-friendly
  loss_bench.json  rows + per-depth aggregates + static-eval summary + metadata
  README.md        schema documentation (written only if absent)

Score convention: all scores in centipawns from WHITE's perspective
(engine UCI scores are side-to-move; converted here; mates mapped near
+/-100000). static_diff_cp = morue_static - sf_static;
score_diff_cp = morue_search - sf_search.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import chess
import chess.engine
import e8_common
from e8_common import ToolError

DEFAULT_MORUE = "/Users/thibaut/ws/morue-main-ref/moruesec"
DEFAULT_SF = "/opt/homebrew/opt/stockfish/bin/stockfish"
MATE_CP = 100000


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def mate_to_cp(mate_moves, side_to_move_white):
    """UCI 'mate N' (side-to-move perspective) -> cp, White perspective."""
    sign = 1 if mate_moves > 0 else -1
    cp = sign * (MATE_CP - abs(mate_moves))
    return cp if side_to_move_white else -cp


def cp_to_white(cp, side_to_move_white):
    return cp if side_to_move_white else -cp


def morue_static_batch(morue_path, fens):
    """Validated batch (e8_common): output length == input length checked loudly,
    ERROR rows mapped cleanly (None + .errors + stderr warning), subprocess
    timeout/returncode/stderr validated."""
    return e8_common.morue_static_batch(morue_path, fens)


def sf_static_batch(sf_path, fens, chunk=40):
    """Validated SF `eval` batch (e8_common). In-check positions yield None and
    are recorded in .in_check (legitimate, SF19 refuses static eval in check) —
    NOT errors; hard mismatches go to .errors with a loud warning."""
    return e8_common.sf_static_batch(sf_path, fens, chunk=chunk)


def morue_search_raw(morue_path, fen, depth, cap_s, watchdog_margin_s=60):
    """One fixed-depth morue search in a FRESH process (cold TT).
    Parses the single final info line + bestmove directly, tolerantly (extra
    info fields ignored, e8_common.parse_morue_info_line). A SIGALRM watchdog
    kills the process group if it stalls past cap + watchdog_margin_s.
    Error codes: exited_without_bestmove (EOF, no bestmove line),
    bestmove_without_parsed_info (bestmove seen but no info line parsed),
    null_bestmove_on_nonterminal (bestmove 0000 on a non-terminal board),
    timeout_no_bestmove (watchdog fired)."""
    import signal

    class _Timeout(Exception):
        pass

    def _alarm(signum, frame):
        raise _Timeout()

    board = chess.Board(fen)
    stm_white = board.turn == chess.WHITE
    cap_ms = int(cap_s * 1000)
    cmds = (f"uci\nisready\nposition fen {fen}\n"
            f"go depth {depth} movetime {cap_ms}\n")
    t0 = time.perf_counter()
    proc = e8_common.spawn_managed([morue_path])
    proc.stdin.write(cmds)
    proc.stdin.flush()
    info = {}
    bestmove = None
    timed_out = False
    old_handler = signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(max(1, int(cap_s + watchdog_margin_s)))
    try:
        while True:
            line = proc.stdout.readline()
            if not line:
                break
            line = line.strip()
            parsed = e8_common.parse_morue_info_line(line)
            if parsed:
                if parsed["cp"] is not None:
                    cp = cp_to_white(parsed["cp"], stm_white)
                else:
                    cp = mate_to_cp(parsed["mate"], stm_white)
                info = {"depth": parsed["depth"], "score_cp": cp, "nodes": parsed["nodes"]}
            if line.startswith("bestmove"):
                bestmove = line.split()[1]
                break
    except _Timeout:
        timed_out = True
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)
    wall = time.perf_counter() - t0
    try:
        proc.stdin.write("quit\n")
        proc.stdin.flush()
        proc.wait(timeout=5)
    except Exception:
        e8_common._kill_group(proc)
    stderr_tail = ""
    try:
        stderr_tail = (proc.stderr.read() or "")[-500:]
    except Exception:
        pass
    returncode = proc.returncode
    achieved = info.get("depth")
    error = None
    if timed_out:
        error = "timeout_no_bestmove"
    elif bestmove is None:
        error = "exited_without_bestmove"
    elif not info:
        error = "bestmove_without_parsed_info"
    elif bestmove == "0000" and not board.is_game_over(claim_draw=True):
        error = "null_bestmove_on_nonterminal"
    return {
        "move": None if bestmove in (None, "0000") else bestmove,
        "score_cp": info.get("score_cp"),
        "nodes": info.get("nodes"),
        "achieved_depth": achieved,
        "wall_s": round(wall, 2),
        "capped": timed_out or bool(achieved is not None and achieved < depth) or wall >= cap_s,
        "error": error,
        "stderr_tail": stderr_tail,
        "returncode": returncode,
    }


def sf_search_fresh(sf_path, fen, depth, cap_s, watchdog_margin_s=60):
    """One fixed-depth SF19 search in a FRESH process (cold TT), Threads=1.
    Hardened via e8_common.UCIEngine: own process group, stderr captured,
    watchdog around analyse (kills the group on stall), returncode/stderr
    validated on close and recorded per row."""
    board = chess.Board(fen)
    out = {"move": None, "score_cp": None, "nodes": None, "achieved_depth": None,
           "wall_s": None, "capped": False, "pv": [], "error": None,
           "returncode": None, "stderr_tail": ""}
    eng = None
    try:
        eng = e8_common.UCIEngine(sf_path, name="sf", timeout=30)
        eng.configure({"Threads": 1, "Hash": 16})
        t0 = time.perf_counter()
        info = eng.analyse(board, chess.engine.Limit(depth=depth, time=cap_s),
                           watchdog_s=cap_s + watchdog_margin_s)
        wall = time.perf_counter() - t0
        pv = info.get("pv") or []
        score = info.get("score")
        cp = None
        if score is not None:
            s = score.pov(chess.WHITE)  # White-relative
            if s.is_mate():
                m = s.mate()
                cp = (MATE_CP - abs(m)) if m > 0 else -(MATE_CP - abs(m))
            else:
                cp = s.cp
        achieved = info.get("depth")
        out.update({
            "move": pv[0].uci() if pv else None,
            "score_cp": cp,
            "nodes": info.get("nodes"),
            "achieved_depth": achieved,
            "wall_s": round(wall, 2),
            "capped": bool(achieved is not None and achieved < depth) or wall >= cap_s,
            "pv": [m.uci() for m in pv[:5]],
        })
    except ToolError as e:
        out["error"] = str(e)
        out["capped"] = True
        if eng is not None:
            eng.kill()  # don't wait out the close watchdog on a hung engine
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
        if eng is not None:
            eng.kill()
    finally:
        if eng is not None:
            try:
                info = eng.close()
                out["returncode"] = info["returncode"]
                out["stderr_tail"] = info["stderr_tail"]
                if info["returncode"] not in (0, None) and out["error"] is None:
                    out["error"] = f"sf exit code {info['returncode']}"
            except Exception as e:
                out["error"] = out["error"] or f"close failed: {e}"
    return out


def bench_fen(morue_path, sf_path, fen, depths, cap_s):
    board = chess.Board(fen)
    rows = []
    if board.is_game_over(claim_draw=True):
        return [{"fen": fen, "terminal": True, "result": board.result(claim_draw=True)}]
    for d in depths:
        m1 = morue_search_raw(morue_path, fen, d, cap_s)
        m2 = morue_search_raw(morue_path, fen, d, cap_s)
        s1 = sf_search_fresh(sf_path, fen, d, cap_s)
        s2 = sf_search_fresh(sf_path, fen, d, cap_s)
        row = {
            "fen": fen,
            "terminal": False,
            "side_to_move": "white" if board.turn == chess.WHITE else "black",
            "in_check": board.is_check(),
            "depth_requested": d,
            "morue_move": m1["move"], "morue_score_cp": m1["score_cp"],
            "morue_nodes": m1["nodes"], "morue_achieved_depth": m1["achieved_depth"],
            "morue_wall_s": m1["wall_s"], "morue_capped": m1["capped"],
            "morue_error": m1.get("error"), "morue_stderr_tail": m1.get("stderr_tail", ""),
            "morue_returncode": m1.get("returncode"),
            "morue_deterministic": (m1["move"] == m2["move"] and m1["score_cp"] == m2["score_cp"]
                                    and m1["nodes"] == m2["nodes"]),
            "sf_move": s1["move"], "sf_score_cp": s1["score_cp"],
            "sf_nodes": s1["nodes"], "sf_achieved_depth": s1["achieved_depth"],
            "sf_wall_s": s1["wall_s"], "sf_capped": s1["capped"],
            "sf_error": s1.get("error"), "sf_returncode": s1.get("returncode"),
            "sf_stderr_tail": s1.get("stderr_tail", ""),
            "sf_deterministic": (s1["move"] == s2["move"] and s1["score_cp"] == s2["score_cp"]
                                 and s1["nodes"] == s2["nodes"]),
            "sf_pv": s1["pv"],
        }
        row["move_agree"] = (row["morue_move"] is not None and row["morue_move"] == row["sf_move"])
        row["score_diff_cp"] = (row["morue_score_cp"] - row["sf_score_cp"]
                                if row["morue_score_cp"] is not None and row["sf_score_cp"] is not None
                                else None)
        rows.append(row)
        print(f"  d{d}: morue {row['morue_move']} ({row['morue_score_cp']}) "
              f"vs sf {row['sf_move']} ({row['sf_score_cp']}) agree={row['move_agree']} "
              f"det(m/s)={row['morue_deterministic']}/{row['sf_deterministic']} "
              f"[{m1['wall_s'] + m2['wall_s'] + s1['wall_s'] + s2['wall_s']:.1f}s]", flush=True)
    return rows


def write_readme(out_dir):
    readme = out_dir / "README.md"
    if readme.exists():
        return
    e8_common.atomic_write_text(readme, """# loss_bench output schema

Generated by `tools/loss_bench.py` (fixed-depth morue vs SF19 benchmark).
Re-run: `uv run --with python-chess tools/loss_bench.py --fens <file.fen> --depths 4,6,8 --out <dir>`

## Noise policy
- Fixed depth only (contention-immune per BASELINE_E3.md §1), never movetime.
- Fresh engine process per search (cold TT/hash) — determinism by construction.
- Every (fen, depth) searched twice per engine; `*_deterministic` flags verify
  move+score+nodes repeated exactly.
- SF19: Threads=1, Hash=16. morue: raw UCI subprocess (single final info line).
- A wall-clock safety cap (`--cap`, default 300s) prevents hangs; truncated
  searches are flagged `*_capped` with `*_achieved_depth` recorded.
- Outputs are checkpointed after every FEN (`metadata.complete` flips to
  true only on a full run) — safe to interrupt under heavy shared load.
- Static evals: morue `--eval` batch; SF `eval` batch (null for in-check
  positions — SF19 prints "Final evaluation: none (in check)").
- Benchmark numbers for paper/merge decisions still come from the main
  agent's pookie screens — this tool is a dev diagnostic.

## loss_bench.csv — one row per (fen, depth)
| column | meaning |
|---|---|
| fen | exact position (6-field FEN) |
| side_to_move / in_check | position metadata |
| depth_requested | requested fixed depth |
| morue_move / sf_move | best move (UCI) |
| morue_score_cp / sf_score_cp | search score, cp, WHITE perspective (mates near +/-100000) |
| morue_nodes / sf_nodes | node counts |
| morue_achieved_depth / sf_achieved_depth | depth actually reached |
| morue_wall_s / sf_wall_s | wall time of one search (s) |
| morue_capped / sf_capped | safety cap truncated the search (noisy row) |
| morue_deterministic / sf_deterministic | second identical search reproduced move+score+nodes |
| move_agree | morue_move == sf_move |
| score_diff_cp | morue_score_cp - sf_score_cp (White perspective) |
| morue_static_cp / sf_static_cp | static evals (White perspective); sf null if in-check |
| static_diff_cp | morue_static_cp - sf_static_cp |
| morue_error / sf_error | hard failure codes (exited_without_bestmove, bestmove_without_parsed_info, null_bestmove_on_nonterminal, timeout_no_bestmove, sf exit code...) |
| morue_returncode / sf_returncode | engine process exit codes |

## loss_bench.json
`rows` (CSV columns plus sf_pv/sf_stderr_tail/morue_stderr_tail), `aggregates` (per-depth move-agreement
rate, mean/mean-abs score diff, determinism rates, capped-row counts;
static-eval MAE/mean diff over comparable positions), `metadata` (date,
engine paths + sha256, SF id name, depths, cap, load averages, FEN file).
""")


def compute_aggregates(rows, depths):
    agg = {"per_depth": {}, "static": {}}
    for d in depths:
        sub = [r for r in rows if not r.get("terminal") and r["depth_requested"] == d]
        if not sub:
            continue
        agree = [r for r in sub if r["move_agree"]]
        diffs = [r["score_diff_cp"] for r in sub if r["score_diff_cp"] is not None]
        agg["per_depth"][str(d)] = {
            "n": len(sub),
            "move_agree_rate": round(len(agree) / len(sub), 3),
            "mean_score_diff_cp": round(sum(diffs) / len(diffs), 1) if diffs else None,
            "mean_abs_score_diff_cp": round(sum(abs(x) for x in diffs) / len(diffs), 1) if diffs else None,
            "morue_deterministic_rate": round(sum(1 for r in sub if r["morue_deterministic"]) / len(sub), 3),
            "sf_deterministic_rate": round(sum(1 for r in sub if r["sf_deterministic"]) / len(sub), 3),
            "capped_rows": sum(1 for r in sub if r["morue_capped"] or r["sf_capped"]),
        }
    stat = [r for r in rows if not r.get("terminal") and r.get("static_diff_cp") is not None]
    seen = set()
    stat_unique = [r for r in stat if not (r["fen"] in seen or seen.add(r["fen"]))]
    if stat_unique:
        diffs = [r["static_diff_cp"] for r in stat_unique]
        agg["static"] = {
            "n_compared": len(stat_unique),
            "n_in_check_excluded": len({r["fen"] for r in rows
                                         if not r.get("terminal") and r.get("sf_static_cp") is None}),
            "mae_cp": round(sum(abs(x) for x in diffs) / len(diffs), 1),
            "mean_diff_cp": round(sum(diffs) / len(diffs), 1),
        }
    return agg


CSV_COLS = ["fen", "side_to_move", "in_check", "depth_requested",
            "morue_move", "morue_score_cp", "morue_nodes", "morue_achieved_depth",
            "morue_wall_s", "morue_capped", "morue_deterministic", "morue_error",
            "morue_returncode",
            "sf_move", "sf_score_cp", "sf_nodes", "sf_achieved_depth",
            "sf_wall_s", "sf_capped", "sf_deterministic", "sf_error", "sf_returncode",
            "move_agree", "score_diff_cp",
            "morue_static_cp", "sf_static_cp", "static_diff_cp"]


def write_outputs(out_dir, rows, depths, metadata):
    """Checkpoint writer: called after every FEN so partial results survive.
    All writes atomic (temp file + os.replace, e8_common)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    agg = compute_aggregates(rows, depths)
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLS, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        if not r.get("terminal"):
            w.writerow(r)
    e8_common.atomic_write_text(out_dir / "loss_bench.csv", buf.getvalue())
    e8_common.atomic_write_json(out_dir / "loss_bench.json",
                                {"metadata": metadata, "aggregates": agg, "rows": rows})
    write_readme(out_dir)
    return agg


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fens", default="analysis/critical_fens.txt")
    ap.add_argument("--depths", default="4,6,8")
    ap.add_argument("--out", default="analysis/bench")
    ap.add_argument("--morue", default=DEFAULT_MORUE)
    ap.add_argument("--sf", default=DEFAULT_SF)
    ap.add_argument("--cap", type=float, default=300.0,
                    help="wall-clock safety cap per search (s); flagged per row")
    args = ap.parse_args(argv)

    fens = [l.strip() for l in open(args.fens) if l.strip()]
    fens = [f if len(f.split()) == 6 else f + " 0 1" for f in fens]
    if not fens:
        raise ToolError(f"loss_bench: no FENs loaded from {args.fens} — refusing empty run")
    depths = [int(d) for d in args.depths.split(",")]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"loss_bench: {len(fens)} FENs, depths {depths}, cap {args.cap}s", flush=True)
    print(f"load average at start: {os.getloadavg()}", flush=True)

    morue_static = morue_static_batch(args.morue, fens)
    sf_static = sf_static_batch(args.sf, fens)
    e8_common.validate_batch_lengths("loss_bench morue static", len(fens), len(morue_static))
    e8_common.validate_batch_lengths("loss_bench sf static", len(fens), len(sf_static))

    metadata = {
        "date_utc": datetime.now(timezone.utc).isoformat(),
        "morue_path": args.morue, "morue_sha256": sha256(args.morue),
        "sf_path": args.sf, "sf_sha256": sha256(args.sf),
        "depths_requested": depths, "safety_cap_s": args.cap,
        "sf_threads": 1, "sf_hash_mb": 16, "fresh_process_per_search": True,
        "load_avg_start": list(os.getloadavg()),
        "fens_file": args.fens, "n_fens": len(fens),
        "morue_static_errors": list(getattr(morue_static, "errors", [])),
        "sf_static_in_check": list(getattr(sf_static, "in_check", [])),
        "sf_static_errors": list(getattr(sf_static, "errors", [])),
        "complete": False,
    }

    rows = []
    for i, fen in enumerate(fens):
        print(f"[{i + 1}/{len(fens)}] {fen}", flush=True)
        for row in bench_fen(args.morue, args.sf, fen, depths, args.cap):
            if row.get("terminal"):
                rows.append(row)
                continue
            row["morue_static_cp"] = morue_static[i]
            row["sf_static_cp"] = sf_static[i]
            row["static_diff_cp"] = (morue_static[i] - sf_static[i]
                                     if morue_static[i] is not None and sf_static[i] is not None
                                     else None)
            rows.append(row)
        metadata["load_avg_now"] = list(os.getloadavg())
        write_outputs(out_dir, rows, depths, metadata)  # checkpoint
        print(f"  checkpoint written ({len(rows)} rows)", flush=True)

    metadata["complete"] = True
    metadata["load_avg_end"] = list(os.getloadavg())
    agg = write_outputs(out_dir, rows, depths, metadata)

    print("\n== aggregates ==", flush=True)
    print(json.dumps(agg, indent=1), flush=True)
    print(f"wrote {out_dir}/loss_bench.csv, loss_bench.json, README.md", flush=True)


if __name__ == "__main__":
    main()
