#!/usr/bin/env python3
"""Analyze morue's losses: find the first ply where morue's move diverges
badly from Stockfish's best (eval swing > 100cp), classify the failure,
and dump critical positions for the eval-comparison step.

Usage:
  uv run --with python-chess tools/analyze_losses.py --games games --out analysis

Classification signals per critical position:
  - morue static eval (moruesec --eval batch) vs SF static eval (`eval` cmd)
  - piece count / non-pawn material (endgame flag)
  - whether morue's move immediately drops material (tactical/horizon)
  - morue's wall time on that move (timing noise flag)
Outputs analysis.json, critical_fens.txt, loss_positions.fen
"""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path

import chess
import chess.engine
import chess.pgn

MORUE = "/Users/thibaut/ws/morue-main-ref/moruesec"
SF = "/opt/homebrew/opt/stockfish/bin/stockfish"
MATE_CP = 100000


def score_cp(pov_score, color):
    """Centipawns from `color`'s perspective; mates mapped near +/-MATE_CP."""
    s = pov_score.pov(color)
    if s.is_mate():
        m = s.mate()
        return MATE_CP - abs(m) if m > 0 else -MATE_CP + abs(m)
    return s.cp


def morue_static_batch(fens):
    """Static eval (centipawns, White perspective) for many FENs in one batch."""
    inp = "\n".join(fens) + "\n"
    out = subprocess.run([MORUE, "--eval"], input=inp, capture_output=True, text=True).stdout
    scores = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        scores.append(None if line == "ERROR" else int(line))
    return scores


class SFStatic:
    """Persistent Stockfish subprocess for `eval` static evaluations."""

    def __init__(self, path=SF):
        self.proc = subprocess.Popen([path], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, bufsize=1)
        self.proc.stdout.readline()  # banner

    def eval(self, fen):
        self.proc.stdin.write(f"position fen {fen}\neval\n")
        self.proc.stdin.flush()
        final = None
        while True:
            line = self.proc.stdout.readline()
            if not line:
                break
            m = re.search(r"Final evaluation\s+([+-]?[0-9.]+)", line)
            if m:
                final = float(m.group(1))
            if final is not None and line.strip() == "":
                break
        return None if final is None else int(round(final * 100))  # cp, white perspective

    def close(self):
        try:
            self.proc.stdin.write("quit\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def material_signature(board):
    """(total pieces, non-pawn material cp both sides, queens on board)."""
    pieces = len(board.piece_map())
    npm = 0
    queens = 0
    for p in board.piece_map().values():
        if p.piece_type in (chess.PAWN, chess.KING):
            continue
        npm += {chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 900}[p.piece_type]
        if p.piece_type == chess.QUEEN:
            queens += 1
    return pieces, npm, queens


def piece_value(p):
    return {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
            chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}[p.piece_type]


def analyze_game(pgn_path, morue_white, sf_engine, scan_depth, confirm_depth,
                 swing_threshold):
    """Step through a lost game. Returns (critical_entry_or_None, max_swing_entry,
    max_swing, all_morue_ply_entries). Stops at the first critical ply."""
    with open(pgn_path) as f:
        game = chess.pgn.read_game(f)
    board = game.board()
    morue_color = chess.WHITE if morue_white else chess.BLACK
    moves = list(game.mainline_moves())
    entries = []
    critical = None
    max_swing_entry = None
    max_swing = -10 ** 9
    for ply, move in enumerate(moves):
        if board.turn != morue_color:
            board.push(move)
            continue
        fen_before = board.fen()
        san = board.san(move)
        info = sf_engine.analyse(board, chess.engine.Limit(depth=scan_depth))
        pv = info.get("pv") or [None]
        best_move = pv[0]
        if info.get("score") is None:
            board.push(move)
            continue
        eval_best = score_cp(info["score"], morue_color)
        board.push(move)
        info2 = sf_engine.analyse(board, chess.engine.Limit(depth=scan_depth))
        if info2.get("score") is None:
            board.pop()
            board.push(move)
            continue
        eval_after = score_cp(info2["score"], morue_color)
        board.pop()
        swing = eval_best - eval_after
        entry = {
            "ply": ply, "fen": fen_before, "san": san,
            "morue_move": move.uci(),
            "sf_best": best_move.uci() if best_move else None,
            "eval_best_cp": eval_best, "eval_after_cp": eval_after,
            "swing_cp": swing,
        }
        entries.append(entry)
        if swing > max_swing:
            max_swing = swing
            max_swing_entry = entry
        if swing > swing_threshold:
            # confirm at deeper depth
            b2 = chess.Board(fen_before)
            inf = sf_engine.analyse(b2, chess.engine.Limit(depth=confirm_depth))
            pv2 = inf.get("pv") or [None]
            bm = pv2[0]
            sc = score_cp(inf["score"], morue_color) if inf.get("score") else None
            b2.push(move)
            inf2 = sf_engine.analyse(b2, chess.engine.Limit(depth=confirm_depth))
            sc2 = score_cp(inf2["score"], morue_color) if inf2.get("score") else None
            entry["confirm"] = {
                "depth": confirm_depth,
                "sf_best": bm.uci() if bm else None,
                "eval_best_cp": sc, "eval_after_cp": sc2,
                "swing_cp": (sc - sc2) if sc is not None and sc2 is not None else None,
                "pv": [m.uci() for m in (inf.get("pv") or [])[:6]],
                "pv_after_morue": [m.uci() for m in (inf2.get("pv") or [])[:6]],
            }
            critical = entry
            break
        board.push(move)
    return critical, max_swing_entry, max_swing, entries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", default="games")
    ap.add_argument("--out", default="analysis")
    ap.add_argument("--scan-depth", type=int, default=12)
    ap.add_argument("--confirm-depth", type=int, default=16)
    ap.add_argument("--swing", type=int, default=100)
    args = ap.parse_args()

    games_dir = Path(args.games)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = json.load(open(games_dir / "results.json"))
    losses = [r for r in results if r.get("morue_result") == "loss"]
    print(f"{len(results)} games, {len(losses)} morue losses", flush=True)

    sf = chess.engine.SimpleEngine.popen_uci(SF)
    sf.configure({"Threads": 1, "Hash": 32})
    sf_static = SFStatic()

    all_critical_fens = []
    loss_position_fens = []
    reports = []
    for r in losses:
        pgn = r["pgn"]
        mt = {m[0]: m[2] for m in r.get("move_times", []) if m[1] == "morue"}
        t0 = time.time()
        critical, max_swing_entry, max_swing, entries = analyze_game(
            pgn, r["morue_white"], sf, args.scan_depth, args.confirm_depth, args.swing)

        # collect positions along the loss for the eval comparison
        with open(pgn) as f:
            game = chess.pgn.read_game(f)
        b = game.board()
        morue_color = chess.WHITE if r["morue_white"] else chess.BLACK
        for mv in game.mainline_moves():
            if b.turn == morue_color:
                loss_position_fens.append(b.fen())
            b.push(mv)

        crit = critical or max_swing_entry
        rep = {"game_idx": r["game_idx"], "suite": r["suite"], "sf_elo": r["sf_elo"],
               "morue_white": r["morue_white"], "start_fen": r["fen"],
               "result": r["result"], "plies": r["plies"], "pgn": pgn,
               "max_swing_cp": max_swing, "n_morue_plies_scanned": len(entries),
               "critical": None, "critical_is_max_swing_fallback": critical is None}
        if crit:
            fen = crit["fen"]
            b = chess.Board(fen)
            pieces, npm, queens = material_signature(b)
            morue_static = morue_static_batch([fen])[0]
            sf_static_v = sf_static.eval(fen)
            wall = mt.get(crit["ply"])
            b2 = chess.Board(fen)
            mat_before = sum(piece_value(p) for p in b2.piece_map().values())
            b2.push(chess.Move.from_uci(crit["morue_move"]))
            mat_after = sum(piece_value(p) for p in b2.piece_map().values())
            rep["critical"] = {
                "ply": crit["ply"], "fen": fen, "san": crit["san"],
                "morue_move": crit["morue_move"], "sf_best": crit["sf_best"],
                "swing_cp": crit["swing_cp"],
                "eval_best_cp": crit["eval_best_cp"], "eval_after_cp": crit["eval_after_cp"],
                "confirm": crit.get("confirm"),
                "morue_static_cp": morue_static, "sf_static_cp": sf_static_v,
                "static_diff_cp": (morue_static - sf_static_v)
                    if morue_static is not None and sf_static_v is not None else None,
                "pieces": pieces, "non_pawn_material": npm, "queens": queens,
                "morue_wall_s": wall,
                "material_lost_immediately": mat_before - mat_after,
            }
            all_critical_fens.append(fen)
        reports.append(rep)
        c = rep["critical"]
        print(f"game {r['game_idx']} ({r['suite']} sf{r['sf_elo']} morue="
              f"{'W' if r['morue_white'] else 'B'}): ply={c['ply'] if c else '-'} "
              f"swing={c['swing_cp'] if c else max_swing}cp "
              f"static_diff={c['static_diff_cp'] if c else '-'} "
              f"({time.time()-t0:.1f}s)", flush=True)
        with open(out_dir / "analysis.json", "w") as f:
            json.dump(reports, f, indent=1)

    sf.quit()
    sf_static.close()

    seen = set()
    crit_unique = [f for f in all_critical_fens if not (f in seen or seen.add(f))]
    seen2 = set()
    loss_unique = [f for f in loss_position_fens if not (f in seen2 or seen2.add(f))]
    with open(out_dir / "critical_fens.txt", "w") as f:
        f.write("\n".join(crit_unique) + "\n")
    with open(out_dir / "loss_positions.fen", "w") as f:
        f.write("\n".join(loss_unique) + "\n")
    print(f"critical FENs: {len(crit_unique)}, loss positions: {len(loss_unique)}")


if __name__ == "__main__":
    main()
