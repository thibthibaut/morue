#!/usr/bin/env python3
"""Independent Python oracle for morue's BasicEval (E6-b pin verification).

Reimplements src/eval.rs from scratch (tables parsed out of the source
file, not transcribed) so the Rust test pins can be hand-computed with
an independent implementation and cross-checked against both the
reference binary (old genes) and the worktree binary (new genes).

Board convention (from the project brief): offset 64-square array,
a1 = 0, square = rank*8 + file with rank 0 = rank 1. FEN lists rank 8
first. White pieces read PST index square ^ 56; black pieces read the
square directly. Eval is White-perspective, turn-independent.

Usage:
  uv run --with python-chess tools/eval_oracle.py check --engine BIN --fens FILE
      Compare the oracle (with the genes currently in src/eval.rs) against
      the engine's --eval batch output on every FEN in FILE (one per line,
      or fen\\tcp lines). Exits non-zero on any mismatch.
  uv run --with python-chess tools/eval_oracle.py pins --fens FILE
      Print oracle scores for each FEN (for hand-computing test pins).
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_RS = ROOT / "src" / "eval.rs"

PIECE_CHARS = {"P": "Pawn", "N": "Knight", "B": "Bishop",
               "R": "Rook", "Q": "Queen", "K": "King"}


def parse_tables(content):
    tables = {}
    for name in ("PAWN_TABLE", "KNIGHT_TABLE", "BISHOP_TABLE", "ROOK_TABLE",
                 "QUEEN_TABLE", "KING_TABLE_MIDDLEGAME", "KING_TABLE_ENDGAME"):
        m = re.search(rf"const {name}: \[i32; 64\] = \[(.*?)\];", content, re.S)
        if not m:
            raise RuntimeError(f"table {name} not found")
        vals = [int(v) for v in re.findall(r"-?\d+", m.group(1))]
        if len(vals) != 64:
            raise RuntimeError(f"table {name}: expected 64 entries, got {len(vals)}")
        tables[name] = vals
    return tables


def parse_genes(content):
    genes = {}
    for name in ("PAWN_VALUE", "KNIGHT_VALUE", "BISHOP_VALUE", "ROOK_VALUE",
                 "QUEEN_VALUE", "KING_VALUE", "BISHOP_PAIR_BONUS",
                 "KING_TAPER_CAP", "PST_SCALE"):
        m = re.search(rf"const {name}: i32 = (-?[\d_]+);", content)
        if not m:
            raise RuntimeError(f"gene {name} not found")
        genes[name] = int(m.group(1).replace("_", ""))
    return genes


def trunc_div(a, b):
    """Rust i32 division: truncates toward zero."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


class Oracle:
    def __init__(self, content, overrides=None):
        self.t = parse_tables(content)
        self.g = parse_genes(content)
        for k, v in (overrides or {}).items():
            if k not in self.g:
                raise RuntimeError(f"unknown gene {k}")
            self.g[k] = v

    def material_value(self, kind):
        return {"Pawn": self.g["PAWN_VALUE"], "Knight": self.g["KNIGHT_VALUE"],
                "Bishop": self.g["BISHOP_VALUE"], "Rook": self.g["ROOK_VALUE"],
                "Queen": self.g["QUEEN_VALUE"], "King": self.g["KING_VALUE"]}[kind]

    def game_phase(self, pieces):
        return sum(self.material_value(k) for _, k, _ in pieces
                   if k not in ("Pawn", "King"))

    def tapered_king_value(self, index, phase):
        mg = self.t["KING_TABLE_MIDDLEGAME"][index]
        cap = self.g["KING_TAPER_CAP"]
        if phase >= cap:
            return mg
        eg = self.t["KING_TABLE_ENDGAME"][index]
        return trunc_div(mg * phase + eg * (cap - phase), cap)

    def piece_square_value(self, kind, square, white, phase):
        index = (square ^ 56) if white else square
        raw = {"Pawn": self.t["PAWN_TABLE"], "Knight": self.t["KNIGHT_TABLE"],
               "Bishop": self.t["BISHOP_TABLE"], "Rook": self.t["ROOK_TABLE"],
               "Queen": self.t["QUEEN_TABLE"]}[kind][index] if kind != "King" \
            else self.tapered_king_value(index, phase)
        return trunc_div(raw * self.g["PST_SCALE"], 100)

    def evaluate(self, fen):
        board = fen.split()[0]
        pieces = []  # (square, kind, white)
        square = 56  # FEN starts at rank 8 = squares 56..63 (a8 = 56)
        for ch in board:
            if ch == "/":
                # Current rank is complete: square = rank_start + 8, so the
                # next rank down starts at square - 16 (a7 = 48 after a8's rank).
                square -= 16
                continue
            if ch.isdigit():
                square += int(ch)
                continue
            kind = PIECE_CHARS[ch.upper()]
            pieces.append((square, kind, ch.isupper()))
            square += 1
        phase = self.game_phase(pieces)
        score = 0
        white_bishops = black_bishops = 0
        for sq, kind, white in pieces:
            value = self.material_value(kind) + self.piece_square_value(kind, sq, white, phase)
            score += value if white else -value
            if kind == "Bishop":
                if white:
                    white_bishops += 1
                else:
                    black_bishops += 1
        if white_bishops >= 2:
            score += self.g["BISHOP_PAIR_BONUS"]
        if black_bishops >= 2:
            score -= self.g["BISHOP_PAIR_BONUS"]
        return score


def load_fens(path):
    fens = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            fens.append(line.split("\t")[0])
    return fens


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["check", "pins"])
    ap.add_argument("--engine", default=None)
    ap.add_argument("--fens", required=True)
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="override a gene (e.g. PST_SCALE=100 to emulate the "
                         "pre-E6-b eval against the reference binary)")
    args = ap.parse_args()

    overrides = {}
    for pair in args.set:
        name, _, value = pair.partition("=")
        overrides[name] = int(value)
    content = EVAL_RS.read_text()
    oracle = Oracle(content, overrides)
    fens = load_fens(args.fens)
    scores = [oracle.evaluate(fen) for fen in fens]

    if args.cmd == "pins":
        for fen, s in zip(fens, scores):
            print(f"{s}\t{fen}")
        return 0

    engine = args.engine or str(ROOT / "target" / "release" / "moruesec")
    proc = subprocess.run([engine, "--eval"], input=("\n".join(fens) + "\n").encode(),
                          capture_output=True, timeout=300)
    got = proc.stdout.decode().split()
    if len(got) != len(fens):
        print(f"engine returned {len(got)} scores for {len(fens)} FENs")
        return 1
    bad = 0
    for fen, want, g in zip(fens, scores, got):
        if g == "ERROR" or int(g) != want:
            bad += 1
            if bad <= 20:
                print(f"MISMATCH {fen}: oracle {want} vs engine {g}")
    print(f"oracle vs {engine}: {len(fens) - bad}/{len(fens)} match")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
