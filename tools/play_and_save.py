#!/usr/bin/env python3
"""Play morue vs Stockfish (UCI_Elo-limited) from FEN suites, save PGNs + results.

Usage:
  uv run --with python-chess tools/play_and_save.py \
      --morue /Users/thibaut/ws/morue-main-ref/moruesec \
      --stockfish /opt/homebrew/opt/stockfish/bin/stockfish \
      --out games/ --movetime 150 --max-plies 160

Match plan (modest, shared CPU): picks a spread of FENs from each suite,
alternates morue's color, plays vs SF at two Elo levels.
Every game is saved as PGN; results + per-move wall times go to results.json.
Timing noise is flagged via per-move wall time and load average sampling.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import chess
import chess.engine
import chess.pgn

import e8_common
from e8_common import ToolError


def load_fens(path, limit=None, offset=0):
    fens = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) == 4:
                line = line + " 0 1"
            fens.append(line)
    if limit is not None:
        fens = fens[offset:offset + limit]
    return fens


def pick_spread(fens, n):
    """Pick n FENs spread evenly across the list, skipping positions where
    the game is already over (dead draws give no signal)."""
    playable = [f for f in fens if not chess.Board(f).is_game_over(claim_draw=True)]
    skipped = len(fens) - len(playable)
    if skipped:
        print(f"  (skipped {skipped} immediately-over FENs)")
    if n >= len(playable):
        return list(playable)
    step = len(playable) / n
    return [playable[int(i * step)] for i in range(n)]


def play_game(morue_path, sf_path, fen, morue_white, sf_elo, movetime_ms,
              max_plies, game_idx, out_dir, suite_name):
    """Play one game and save its PGN. Hardened: engines spawned via
    e8_common.UCIEngine (own process group, stderr capture, watchdog around
    every play call, SF configure failure cleanup, returncode/stderr validated
    on close, process-group cleanup on parent kill).

    Ply-cap and null-move games are recorded as termination
    'ply_cap_adjudicated'/'null_move_adjudicated' with morue_result
    'adjudicated' and PGN Result '*' — they are NEVER counted as real draws
    (use summarize_results)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    board = chess.Board(fen)
    game = chess.pgn.Game()
    game.headers["Event"] = f"morue vs SF{sf_elo} analysis match"
    game.headers["Site"] = "local mac"
    game.headers["Date"] = time.strftime("%Y.%m.%d")
    game.headers["White"] = "morue" if morue_white else f"Stockfish-{sf_elo}"
    game.headers["Black"] = f"Stockfish-{sf_elo}" if morue_white else "morue"
    game.headers["SetUp"] = "1"
    game.headers["FEN"] = fen
    game.headers["Suite"] = suite_name
    game.headers["MorueMovetimeMs"] = str(movetime_ms)
    game.headers["SFElo"] = str(sf_elo)

    out = {"game_idx": game_idx, "suite": suite_name, "fen": fen,
           "morue_white": morue_white, "sf_elo": sf_elo}
    morue = sf = None
    node = game
    move_times = []  # (ply, engine, wall_seconds)
    plies = 0
    load_samples = []
    termination = "normal"
    adjudicated = False
    error = None
    try:
        try:
            morue = e8_common.UCIEngine(morue_path, name="morue", timeout=30)
            sf = e8_common.UCIEngine(sf_path, name="sf", timeout=30)
            sf.configure({"UCI_LimitStrength": True, "UCI_Elo": sf_elo,
                          "Threads": 1, "Hash": 16})  # kills engine on failure
            limit = chess.engine.Limit(time=movetime_ms / 1000.0)
            watchdog_s = movetime_ms / 1000.0 + 60
            while not board.is_game_over(claim_draw=True) and plies < max_plies:
                load_samples.append(os.getloadavg()[0])
                is_morue_turn = (board.turn == chess.WHITE) == morue_white
                engine = morue if is_morue_turn else sf
                t0 = time.perf_counter()
                result = engine.play(board, limit, watchdog_s)
                dt = time.perf_counter() - t0
                if result.move is None:
                    termination = "null_move_adjudicated"
                    adjudicated = True
                    break
                move_times.append((plies, "morue" if is_morue_turn else "sf", round(dt, 3)))
                node = node.add_variation(result.move)
                board.push(result.move)
                plies += 1
            if not adjudicated and not board.is_game_over(claim_draw=True) and plies >= max_plies:
                termination = "ply_cap_adjudicated"
                adjudicated = True
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            termination = "engine_error"

        if error is not None:
            result_str, morue_result = "*", "error"
        elif adjudicated:
            result_str, morue_result = "*", "adjudicated"
        else:
            result_str = board.result(claim_draw=True)
            if result_str == "1-0":
                morue_result = "win" if morue_white else "loss"
            elif result_str == "0-1":
                morue_result = "loss" if morue_white else "win"
            else:
                morue_result = "draw"
        game.headers["Result"] = result_str
        game.headers["Termination"] = {
            "normal": "normal",
            "ply_cap_adjudicated": "ply cap adjudicated (NOT counted as a draw)",
            "null_move_adjudicated": "engine null move adjudicated (NOT counted as a draw)",
            "engine_error": f"engine error: {error}",
        }[termination]

        # timing noise flags
        mt = movetime_ms / 1000.0
        slow = [m for m in move_times if m[2] > 2.5 * mt]
        avg_load = sum(load_samples) / len(load_samples) if load_samples else 0.0

        pgn_path = out_dir / f"game_{game_idx:02d}_{suite_name}_sf{sf_elo}_{'w' if morue_white else 'b'}.pgn"
        e8_common.atomic_write_text(pgn_path, str(game) + "\n\n")

        out.update({
            "result": result_str,
            "morue_result": morue_result,
            "plies": plies,
            "termination": termination,
            "adjudicated": adjudicated,
            "pgn": str(pgn_path),
            "move_times": move_times,
            "slow_moves": slow,
            "avg_load": round(avg_load, 2),
            "max_load": round(max(load_samples), 2) if load_samples else 0.0,
        })
        if error is not None:
            out["error"] = error
    finally:
        cleanup = {}
        for name, eng in (("morue", morue), ("sf", sf)):
            if eng is not None:
                try:
                    cleanup[name] = eng.close()  # validates returncode + stderr
                except Exception as e:
                    cleanup[name] = {"close_error": f"{type(e).__name__}: {e}"}
        out["engine_cleanup"] = cleanup
    return out


def summarize_results(results):
    """Count outcomes. Adjudicated (ply-cap / null-move) and error games are
    reported SEPARATELY and never counted as real draws."""
    s = {"win": 0, "loss": 0, "draw": 0, "adjudicated": 0, "error": 0,
         "total": len(results)}
    for r in results:
        mr = r.get("morue_result")
        if "error" in r or mr == "error":
            s["error"] += 1
        elif mr == "adjudicated" or r.get("adjudicated"):
            s["adjudicated"] += 1
        elif mr in ("win", "loss", "draw"):
            s[mr] += 1
        else:
            s["error"] += 1
    return s


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--morue", default=e8_common.DEFAULT_MORUE)
    ap.add_argument("--stockfish", default=e8_common.DEFAULT_SF)
    ap.add_argument("--out", default="games")
    ap.add_argument("--movetime", type=int, default=150, help="ms per move")
    ap.add_argument("--max-plies", type=int, default=160)
    ap.add_argument("--book-exits", default="/tmp/book_exits.fen")
    ap.add_argument("--endgame-suite", default="/Users/thibaut/ws/morue/tools/endgame_suite.fen")
    ap.add_argument("--book-games", type=int, default=12, help="games from book exits")
    ap.add_argument("--endgame-games", type=int, default=12, help="games from endgame suite")
    ap.add_argument("--elo-split", type=int, default=2,
                    help="of the games per suite, this many at the higher Elo (rest at 1800)")
    args = ap.parse_args(argv)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    plan = []  # (suite_name, fen, sf_elo)
    if args.book_games > 0:
        if os.path.exists(args.book_exits):
            fens = pick_spread(load_fens(args.book_exits), args.book_games)
            hi = args.elo_split
            for i, fen in enumerate(fens):
                elo = 2500 if i < hi else 1800
                plan.append(("book", fen, elo))
        else:
            print(f"WARNING: requested book suite missing: {args.book_exits} "
                  f"({args.book_games} games skipped)", file=sys.stderr)
    if args.endgame_games > 0:
        if os.path.exists(args.endgame_suite):
            fens = pick_spread(load_fens(args.endgame_suite), args.endgame_games)
            hi = args.elo_split
            for i, fen in enumerate(fens):
                elo = 2500 if i < hi else 1800
                plan.append(("endgame", fen, elo))
        else:
            print(f"WARNING: requested endgame suite missing: {args.endgame_suite} "
                  f"({args.endgame_games} games skipped)", file=sys.stderr)
    if (args.book_games > 0 or args.endgame_games > 0) and not plan:
        raise ToolError("no games planned: every requested suite file is missing "
                        f"(book={args.book_exits}, endgame={args.endgame_suite})")

    print(f"Plan: {len(plan)} games, movetime={args.movetime}ms, max_plies={args.max_plies}")
    print(f"Load average at start: {os.getloadavg()}")
    results = []
    for idx, (suite, fen, elo) in enumerate(plan):
        morue_white = (idx % 2 == 0)
        t0 = time.time()
        r = play_game(args.morue, args.stockfish, fen, morue_white, elo,
                      args.movetime, args.max_plies, idx, out_dir, suite)
        r["wall_seconds"] = round(time.time() - t0, 1)
        results.append(r)
        status = r.get("morue_result", r.get("error", "?"))
        print(f"[{idx+1}/{len(plan)}] {suite} sf{elo} morue={'W' if morue_white else 'B'} "
              f"-> {r.get('result')} (morue {status}, {r.get('termination')}) "
              f"plies={r.get('plies')} wall={r['wall_seconds']}s load={r.get('avg_load')}",
              flush=True)
        # checkpoint after each game (atomic)
        e8_common.atomic_write_json(out_dir / "results.json", results)

    s = summarize_results(results)
    print(f"\nFinal: morue {s['win']}W {s['loss']}L {s['draw']}D, "
          f"adjudicated={s['adjudicated']} (ply-cap/null-move, NOT real draws), "
          f"errors={s['error']}")
    print(f"Load average at end: {os.getloadavg()}")
    e8_common.atomic_write_json(out_dir / "results.json", results)
    return s


if __name__ == "__main__":
    main()
