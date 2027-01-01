#!/usr/bin/env python3
"""Generate a DETERMINISTIC local book-exit suite for the E4-b fixed-depth A/B.

IMPORTANT — local reconstruction, NOT pookie's book_exits20.fen:
the gate suite (book_exits20.fen) was sampled on pookie from the dev set
(50 exits, |cloud-eval cp|<=50, >=20 pieces, seed 42; EXPERIMENTS.md
"Measurement protocol upgrade"). Neither book_exits20.fen nor sample_dev.tsv
exists on this machine, and pookie must not be touched during the exclusive
window. This script builds an equivalent-style suite locally with a fully
documented, deterministic method so the A/B is reproducible:

  1. For each of the 20 legal White first moves (sorted by UCI string):
     start from startpos, play that move, then let the MAIN reference
     binary play BOTH sides at a fixed depth (default 3) until ply 12.
  2. Candidate exit = position at ply 12. Filters (mirroring the original
     protocol's "balanced, >=20 pieces"):
       - at least 20 pieces on the board (python-chess);
       - |morue static eval| <= 50 cp, White perspective, via the
         engine's own `--eval` batch mode (local cp source standing in
         for the unavailable cloud-eval labels).
  3. If a candidate fails, the same line is extended to ply 14, 16, 18,
     20 and re-checked at each even ply; the first passing position is
     kept. Lines still failing at ply 20 are dropped and reported.

Determinism: fixed search depth, fixed first-move order, a fresh engine
process per line (no TT/history carry-over), no randomness anywhere.
Re-running with the same binary and depth reproduces the suite exactly.

Usage:
  uv run --with python-chess make_book_exits_local.py \
      --engine /path/to/main/moruesec --out book_exits_local.fen [--depth 3]
"""
import argparse
import subprocess
import sys

import chess

FIRST_MOVES = sorted(m.uci() for m in chess.Board().legal_moves)  # 20 moves
PIECE_MIN = 20
EVAL_ABS_MAX = 50
PLY_START = 12
PLY_MAX = 20


class Uci:
    """Minimal blocking UCI driver (one process per line: fresh state)."""

    def __init__(self, path, depth):
        self.depth = depth
        self.proc = subprocess.Popen(
            [path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
        self._send("uci")
        self._read_until("uciok")
        self._send("isready")
        self._read_until("readyok")

    def _send(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def _read_until(self, prefix):
        for line in self.proc.stdout:
            line = line.strip()
            if line.startswith(prefix):
                return line
        raise RuntimeError(f"engine closed stdout waiting for {prefix!r}")

    def bestmove(self, fen):
        self._send(f"position fen {fen}")
        self._send(f"go depth {self.depth}")
        line = self._read_until("bestmove")
        return line.split()[1]

    def close(self):
        try:
            self._send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def static_evals(binary, fens):
    """White-perspective cp per FEN via the engine's --eval batch mode."""
    out = subprocess.run(
        [binary, "--eval"], input="\n".join(fens) + "\n",
        capture_output=True, text=True, check=True,
    ).stdout.strip().splitlines()
    if len(out) != len(fens):
        raise RuntimeError(f"--eval returned {len(out)} lines for {len(fens)} FENs")
    return [None if line == "ERROR" else int(line) for line in out]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--engine", required=True, help="main reference binary")
    ap.add_argument("--out", required=True, help="output FEN file")
    ap.add_argument("--depth", type=int, default=3, help="fixed gen depth (default 3)")
    args = ap.parse_args()

    exits = []
    for first in FIRST_MOVES:
        board = chess.Board()
        board.push_uci(first)
        eng = Uci(args.engine, args.depth)
        try:
            chosen = None
            ply = 1
            while ply < PLY_MAX:
                # engine plays the side to move at fixed depth (self-play)
                move = eng.bestmove(board.fen())
                if move == "0000":
                    break  # terminal position
                board.push_uci(move)
                ply += 1
                if ply >= PLY_START and ply % 2 == 0:
                    fen = board.fen()
                    pieces = chess.popcount(board.occupied)
                    if pieces >= PIECE_MIN:
                        chosen = (fen, ply, pieces)
                        break
            if chosen is None:
                print(f"DROP {first}: no position with >= {PIECE_MIN} pieces "
                      f"by ply {PLY_MAX}", file=sys.stderr)
                continue
            exits.append((first,) + chosen)
        finally:
            eng.close()

    # balance filter via the engine's own static eval (batch mode)
    evals = static_evals(args.engine, [e[1] for e in exits])
    kept = []
    for (first, fen, ply, pieces), cp in zip(exits, evals):
        if cp is not None and abs(cp) <= EVAL_ABS_MAX:
            kept.append((first, fen, ply, pieces, cp))
        else:
            print(f"DROP {first}: |eval|={cp} exceeds {EVAL_ABS_MAX} cp "
                  f"(ply {ply}, {pieces} pieces)", file=sys.stderr)

    with open(args.out, "w") as f:
        for _, fen, _, _, _ in kept:
            f.write(fen + "\n")
    print(f"wrote {len(kept)} book exits to {args.out} "
          f"(depth {args.depth}, plies {PLY_START}..{PLY_MAX}, "
          f">= {PIECE_MIN} pieces, |eval| <= {EVAL_ABS_MAX} cp)")
    for first, fen, ply, pieces, cp in kept:
        print(f"  {first:6s} ply {ply:2d}  {pieces:2d} pc  eval {cp:+5d}  {fen}")


if __name__ == "__main__":
    main()
