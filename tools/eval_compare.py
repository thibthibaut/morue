#!/usr/bin/env python3
"""Compare morue's static eval vs Stockfish's static eval on ~200 positions
drawn from the losses, and bucket the disagreements by position features
to surface systematic heuristic gaps.

Usage:
  uv run --with python-chess tools/eval_compare.py \
      --positions analysis/loss_positions.fen analysis/critical_fens.txt \
      --out analysis --n 200

Outputs eval_compare.json + eval_compare.md.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import chess
import e8_common
from e8_common import ToolError

MORUE = e8_common.DEFAULT_MORUE
SF = e8_common.DEFAULT_SF

PIECE_V = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
           chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


def morue_static_batch(fens):
    """Module-level (monkeypatchable) wrapper around the validated e8_common
    batch: output length == input length checked loudly, ERROR rows mapped
    cleanly (None + .errors + stderr warning), timeout/returncode/stderr
    validated. Uses the module global MORUE (set by --morue)."""
    return e8_common.morue_static_batch(MORUE, fens)


def sf_static_batch(fens, chunk=40):
    """Module-level (monkeypatchable) wrapper around the validated e8_common
    SF `eval` batch. In-check positions -> None recorded in .in_check
    (legitimate); hard mismatches -> .errors with loud warning."""
    return e8_common.sf_static_batch(SF, fens, chunk=chunk)


def passed_pawns(board, color):
    """Squares of passed pawns for `color` (no enemy pawn on same/adjacent
    file on any rank ahead)."""
    result = []
    enemy = not color
    enemy_pawns = board.pieces(chess.PAWN, enemy)
    for sq in board.pieces(chess.PAWN, color):
        f = chess.square_file(sq)
        r = chess.square_rank(sq)
        blocked = False
        for esq in enemy_pawns:
            ef = chess.square_file(esq)
            er = chess.square_rank(esq)
            if abs(ef - f) <= 1 and ((color == chess.WHITE and er > r) or
                                     (color == chess.BLACK and er < r)):
                blocked = True
                break
        if not blocked:
            result.append(sq)
    return result


def features(board):
    """Feature dict for bucketing."""
    f = {}
    pm = board.piece_map()
    f["pieces"] = len(pm)
    npm = sum(PIECE_V[p.piece_type] for p in pm.values()
              if p.piece_type not in (chess.PAWN, chess.KING))
    f["non_pawn_material"] = npm
    f["phase"] = "endgame" if e8_common.is_endgame(board) else "middlegame"
    f["queens"] = sum(1 for p in pm.values() if p.piece_type == chess.QUEEN)
    # material balance (white - black), morue values
    wm = sum(PIECE_V[p.piece_type] for p in pm.values() if p.color == chess.WHITE)
    bm = sum(PIECE_V[p.piece_type] for p in pm.values() if p.color == chess.BLACK)
    f["material_balance"] = wm - bm
    f["mat_bucket"] = ("white_up" if wm - bm > 50 else
                       "black_up" if wm - bm < -50 else "even")
    # passed pawns
    wp = passed_pawns(board, chess.WHITE)
    bp = passed_pawns(board, chess.BLACK)
    f["white_passed"] = len(wp)
    f["black_passed"] = len(bp)
    f["passed_bucket"] = ("white_passer" if len(wp) > len(bp) else
                          "black_passer" if len(bp) > len(wp) else
                          "passers_even" if wp else "no_passers")
    # most advanced passer (rank 0..7 from own perspective)
    def advance(sqs, color):
        if not sqs:
            return 0
        return max((chess.square_rank(s) if color == chess.WHITE
                    else 7 - chess.square_rank(s)) for s in sqs)
    f["white_passer_advance"] = advance(wp, chess.WHITE)
    f["black_passer_advance"] = advance(bp, chess.BLACK)
    # doubled / isolated pawns
    def pawn_struct(color):
        files = [0] * 8
        for sq in board.pieces(chess.PAWN, color):
            files[chess.square_file(sq)] += 1
        doubled = sum(1 for c in files if c > 1)
        isolated = 0
        for i, c in enumerate(files):
            if c > 0 and (i == 0 or files[i - 1] == 0) and (i == 7 or files[i + 1] == 0):
                isolated += 1
        return doubled, isolated
    wd, wi = pawn_struct(chess.WHITE)
    bd, bi = pawn_struct(chess.BLACK)
    f["white_doubled"] = wd
    f["black_doubled"] = bd
    f["white_isolated"] = wi
    f["black_isolated"] = bi
    # bishop pair (count-based, like morue) and same-colored check
    wb = [sq for sq in board.pieces(chess.BISHOP, chess.WHITE)]
    bb = [sq for sq in board.pieces(chess.BISHOP, chess.BLACK)]
    f["white_bishops"] = len(wb)
    f["black_bishops"] = len(bb)
    f["white_bishop_pair"] = len(wb) >= 2
    f["black_bishop_pair"] = len(bb) >= 2
    f["white_same_colored_bishops"] = (len(wb) >= 2 and
        len({(chess.square_file(s) + chess.square_rank(s)) % 2 for s in wb}) == 1)
    f["black_same_colored_bishops"] = (len(bb) >= 2 and
        len({(chess.square_file(s) + chess.square_rank(s)) % 2 for s in bb}) == 1)
    # king exposure: king rank advanced + pawn shield missing
    def king_info(color):
        ksq = board.king(color)
        if ksq is None:
            return None
        kr = chess.square_rank(ksq)
        kf = chess.square_file(ksq)
        shield = 0
        for df in (-1, 0, 1):
            ff = kf + df
            if 0 <= ff <= 7:
                r = kr + (1 if color == chess.WHITE else -1)
                if 0 <= r <= 7 and board.piece_at(chess.square(ff, r)) == chess.Piece(chess.PAWN, color):
                    shield += 1
        return {"rank": kr, "file": kf, "shield": shield,
                "advanced": (kr >= 4 if color == chess.WHITE else kr <= 3)}
    f["white_king"] = king_info(chess.WHITE)
    f["black_king"] = king_info(chess.BLACK)
    f["white_king_exposed"] = (f["white_king"] is not None and
        (f["white_king"]["shield"] <= 1 or f["white_king"]["advanced"]))
    f["black_king_exposed"] = (f["black_king"] is not None and
        (f["black_king"]["shield"] <= 1 or f["black_king"]["advanced"]))
    f["side_to_move"] = "white" if board.turn == chess.WHITE else "black"
    f["castling_rights"] = bool(board.castling_rights)
    return f


def bucket_stats(rows, key_fn, min_samples=4):
    """Group rows by key_fn(feature) and compute diff stats per bucket."""
    groups = {}
    for r in rows:
        k = key_fn(r["features"])
        if k is None:
            continue
        groups.setdefault(str(k), []).append(r["diff_cp"])
    out = []
    for k, diffs in groups.items():
        if len(diffs) < min_samples:
            continue
        mean = sum(diffs) / len(diffs)
        out.append({"bucket": k, "n": len(diffs), "mean_diff_cp": round(mean, 1),
                    "min": min(diffs), "max": max(diffs)})
    out.sort(key=lambda x: -abs(x["mean_diff_cp"]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--positions", nargs="+", required=True)
    ap.add_argument("--critical", action="append", default=[],
                    help="critical FEN file(s), repeatable; default convention: "
                         "the LAST --positions file is the critical set")
    ap.add_argument("--out", default="analysis")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--morue", default=e8_common.DEFAULT_MORUE)
    ap.add_argument("--sf", default=e8_common.DEFAULT_SF)
    args = ap.parse_args(argv)
    global MORUE, SF
    MORUE, SF = args.morue, args.sf

    # load + dedupe (order-preserving)
    per_file = {p: [l.strip() for l in open(p) if l.strip()] for p in args.positions}
    fens, seen = [], set()
    for p in args.positions:
        for line in per_file[p]:
            if line not in seen:
                seen.add(line)
                fens.append(line)
    # critical set: explicit --critical files, else LAST --positions file
    # (convention kept from the original tool; research-eval driver relies on it)
    crit_files = args.critical or ([args.positions[-1]] if args.positions else [])
    crit_fens = []
    for p in crit_files:
        lines = per_file.get(p)
        if lines is None:
            lines = [l.strip() for l in open(p) if l.strip()]
        for line in lines:
            if line not in crit_fens:
                crit_fens.append(line)
    n_input = len(fens)
    if len(fens) > args.n:
        # critical-first sampling (e8_common): ALL critical FENs always kept,
        # remaining slots filled by even sampling of the rest. Replaces the old
        # dead `critical_count` code that computed a count and never used it.
        fens = e8_common.critical_first_sample(fens, crit_fens, args.n)
    print(f"evaluating {len(fens)} positions (of {n_input} loaded; "
          f"{len([f for f in crit_fens if f in set(fens)])} critical kept)")

    boards = [chess.Board(f) for f in fens]
    feats = [features(b) for b in boards]
    morue_scores = morue_static_batch(fens)
    e8_common.validate_batch_lengths("eval_compare morue batch", len(fens), len(morue_scores))
    print("morue batch done", flush=True)
    sf_scores = sf_static_batch(fens)
    e8_common.validate_batch_lengths("eval_compare sf batch", len(fens), len(sf_scores))
    print("SF static batch done", flush=True)
    morue_errors = list(getattr(morue_scores, "errors", []))
    sf_errors = list(getattr(sf_scores, "errors", []))
    sf_in_check = list(getattr(sf_scores, "in_check", []))

    rows = []
    n_excluded = 0
    for fen, ft, m, s in zip(fens, feats, morue_scores, sf_scores):
        if m is None or s is None:
            n_excluded += 1
            continue
        rows.append({"fen": fen, "features": ft, "morue_cp": m, "sf_cp": s,
                     "diff_cp": m - s})
    if not rows:
        raise ToolError("eval_compare: zero comparable rows (every static eval "
                        "missing) — refusing to emit empty diffs")
    diffs = [r["diff_cp"] for r in rows]
    mean = sum(diffs) / len(diffs)
    mae = sum(abs(d) for d in diffs) / len(diffs)
    print(f"overall: n={len(rows)} mean_diff={mean:.1f}cp MAE={mae:.1f}cp "
          f"min={min(diffs)} max={max(diffs)}")

    buckets = {
        "phase": bucket_stats(rows, lambda f: f["phase"]),
        "material_balance": bucket_stats(rows, lambda f: f["mat_bucket"]),
        "passed_pawns": bucket_stats(rows, lambda f: f["passed_bucket"]),
        "passer_advance": bucket_stats(rows, lambda f:
            ("white_advanced_passer" if f["white_passer_advance"] >= 5 else
             "black_advanced_passer" if f["black_passer_advance"] >= 5 else
             "no_advanced_passer")),
        "doubled_pawns": bucket_stats(rows, lambda f:
            ("white_doubled" if f["white_doubled"] > f["black_doubled"] else
             "black_doubled" if f["black_doubled"] > f["white_doubled"] else "none")),
        "isolated_pawns": bucket_stats(rows, lambda f:
            ("white_isolated" if f["white_isolated"] > f["black_isolated"] else
             "black_isolated" if f["black_isolated"] > f["white_isolated"] else "none")),
        "bishop_pair": bucket_stats(rows, lambda f:
            ("white_pair_only" if f["white_bishop_pair"] and not f["black_bishop_pair"] else
             "black_pair_only" if f["black_bishop_pair"] and not f["white_bishop_pair"] else
             "both_or_neither")),
        "king_exposure": bucket_stats(rows, lambda f:
            ("white_king_exposed" if f["white_king_exposed"] and not f["black_king_exposed"] else
             "black_king_exposed" if f["black_king_exposed"] and not f["white_king_exposed"] else
             "both_or_neither")),
        "side_to_move": bucket_stats(rows, lambda f: f["side_to_move"]),
        "piece_count": bucket_stats(rows, lambda f:
            ("<=6" if f["pieces"] <= 6 else "7-10" if f["pieces"] <= 10 else
             "11-16" if f["pieces"] <= 16 else ">16")),
        "queens": bucket_stats(rows, lambda f:
            ("no_queens" if f["queens"] == 0 else "queens")),
    }

    top = sorted(rows, key=lambda r: -abs(r["diff_cp"]))[:25]
    out = {"n": len(rows), "mean_diff_cp": round(mean, 1), "mae_cp": round(mae, 1),
           "n_input": n_input, "n_sampled": len(fens), "n_excluded_missing": n_excluded,
           "morue_error_rows": morue_errors, "sf_error_rows": sf_errors,
           "sf_in_check_excluded": sf_in_check,
           "critical_fens_kept": [f for f in crit_fens if f in set(fens)],
           "buckets": buckets,
           "top_disagreements": [
               {"fen": r["fen"], "morue_cp": r["morue_cp"], "sf_cp": r["sf_cp"],
                "diff_cp": r["diff_cp"],
                "features": {k: v for k, v in r["features"].items()
                             if k not in ("white_king", "black_king")}}
               for r in top],
           "rows": rows}
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    e8_common.atomic_write_json(out_dir / "eval_compare.json", out)

    # markdown summary
    lines = ["# morue static eval vs Stockfish static eval\n",
             f"n={len(rows)} positions from lost games; diff = morue - SF (cp, White perspective)\n",
             f"overall mean diff {mean:.1f} cp, MAE {mae:.1f} cp, range [{min(diffs)}, {max(diffs)}]\n"]
    for name, stats in buckets.items():
        lines.append(f"\n## {name}")
        lines.append("| bucket | n | mean diff (cp) | min | max |")
        lines.append("|---|---|---|---|---|")
        for s in stats:
            lines.append(f"| {s['bucket']} | {s['n']} | {s['mean_diff_cp']} | {s['min']} | {s['max']} |")
    lines.append("\n## top-25 individual disagreements")
    lines.append("| FEN | morue | SF | diff |")
    lines.append("|---|---|---|---|")
    for r in top:
        lines.append(f"| `{r['fen']}` | {r['morue_cp']} | {r['sf_cp']} | {r['diff_cp']} |")
    e8_common.atomic_write_text(out_dir / "eval_compare.md", "\n".join(lines) + "\n")
    print(f"wrote {out_dir}/eval_compare.json and eval_compare.md")


if __name__ == "__main__":
    main()
