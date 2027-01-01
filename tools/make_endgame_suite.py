#!/usr/bin/env python3
"""Build the tricky-endgame gate suite.

Two sources:
1. Dataset-sampled: <10-piece positions with |cp| <= 100 (balanced,
   tricky endgames) from the clean dev sample (CC0 lichess data).
2. Handpicked classic patterns (verified with python-chess; invalid
   candidates are skipped with a warning).

Usage: uv run --with python-chess tools/make_endgame_suite.py \
    --sample /path/to/sample_dev.tsv --out tools/endgame_suite.fen
"""
import argparse
import random
import sys

import chess

CLASSICS = [
    # bare-material endgames (draw knowledge / mop-up targets)
    "8/8/8/8/8/8/6k1/4K2R w - - 0 1",    # KRvK
    "8/8/8/8/8/8/6k1/4K2B w - - 0 1",    # KBvK
    "8/8/8/8/8/8/6k1/4K2N w - - 0 1",    # KNvK
    "8/8/8/8/8/8/6k1/4K2Q w - - 0 1",    # KQvK
    "8/8/8/8/8/8/6k1/4K2P w - - 0 1",    # KPK, pawn h2, black king close
    "8/8/8/8/8/8/5k2/4K2P w - - 0 1",   # KPK, pawn h2, king far
    # opposite-colored bishops (drawish-scale target)
    "8/8/8/8/8/2b5/6k1/4K2B w - - 0 1",
    "8/8/8/8/2b5/8/6k1/4K2B w - - 0 1",
    # rook endgames (Tarrasch / rook-behind-passer territory)
    "4r3/8/8/8/8/6k1/6P1/4K2R w - - 0 1",
    "4r3/8/8/8/8/5k2/6P1/4K2R w - - 0 1",
    # queen vs pawn on the 7th (classic draw/win boundary)
    "8/8/8/8/8/2k5/2p5/4K2Q w - - 0 1",
    "8/8/8/8/8/2k5/1p6/4K2Q w - - 0 1",
    # knight vs bishop ending
    "8/8/8/8/8/2b1k3/8/4K1N1 w - - 0 1",
    # two knights vs pawn (the KNNvKP win family)
    "8/8/8/8/8/2k5/2p5/4K1N1 w - - 0 1",
]


def piece_count(fen: str) -> int:
    board = fen.split()[0]
    return sum(c.isalpha() for c in board)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", required=True, help="clean dev TSV (fen\tcp)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-sample", type=int, default=40)
    ap.add_argument("--max-pieces", type=int, default=9)
    ap.add_argument("--max-abs-cp", type=int, default=100)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    eligible = []
    with open(args.sample) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 2:
                continue
            fen, cp = parts[0], int(parts[1])
            if piece_count(fen) <= args.max_pieces and abs(cp) <= args.max_abs_cp:
                eligible.append(fen)
    rng = random.Random(args.seed)
    rng.shuffle(eligible)
    sampled = eligible[: args.n_sample]

    classics = []
    for fen in CLASSICS:
        try:
            board = chess.Board(fen)
            if not board.is_valid():
                print(f"skip invalid classic: {fen}", file=sys.stderr)
                continue
            classics.append(fen)
        except ValueError:
            print(f"skip unparseable classic: {fen}", file=sys.stderr)

    seen = set()
    out = []
    for fen in classics + sampled:
        key = " ".join(fen.split()[:4])
        if key not in seen:
            seen.add(key)
            out.append(fen)
    with open(args.out, "w") as f:
        f.write("\n".join(out) + "\n")
    print(f"wrote {len(out)} FENs ({len(classics)} classics + "
          f"{len(sampled)} sampled of {len(eligible)} eligible) to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())