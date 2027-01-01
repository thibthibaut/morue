#!/usr/bin/env python3
"""Decompose morue's BasicEval into components (material, PST, bishop pair,
king taper) for given FENs, replicating src/eval.rs exactly, and verify
against `moruesec --eval`. Prints a per-position breakdown to support
heuristic hypotheses.

Usage: uv run --with python-chess tools/decompose_eval.py FEN [FEN ...]
       uv run --with python-chess tools/decompose_eval.py --file analysis/critical_fens.txt
"""
import subprocess
import sys

import chess

P, N, B, R, Q, K = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING
MAT = {P: 100, N: 320, B: 330, R: 500, Q: 900, K: 20000}

PAWN_TABLE = [
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0,
]
KNIGHT_TABLE = [
    -50,-40,-30,-30,-30,-30,-40,-50,
    -40,-20,  0,  0,  0,  0,-20,-40,
    -30,  0, 10, 15, 15, 10,  0,-30,
    -30,  5, 15, 20, 20, 15,  5,-30,
    -30,  0, 15, 20, 20, 15,  0,-30,
    -30,  5, 10, 15, 15, 10,  5,-30,
    -40,-20,  0,  5,  5,  0,-20,-40,
    -50,-40,-30,-30,-30,-30,-40,-50,
]
BISHOP_TABLE = [
    -20,-10,-10,-10,-10,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5, 10, 10,  5,  0,-10,
    -10,  5,  5, 10, 10,  5,  5,-10,
    -10,  0, 10, 10, 10, 10,  0,-10,
    -10, 10, 10, 10, 10, 10, 10,-10,
    -10,  5,  0,  0,  0,  0,  5,-10,
    -20,-10,-10,-10,-10,-10,-10,-20,
]
ROOK_TABLE = [
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0,
]
QUEEN_TABLE = [
    -20,-10,-10, -5, -5,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5,  5,  5,  5,  0,-10,
     -5,  0,  5,  5,  5,  5,  0, -5,
      0,  0,  5,  5,  5,  5,  0, -5,
    -10,  5,  5,  5,  5,  5,  0,-10,
    -10,  0,  5,  0,  0,  0,  0,-10,
    -20,-10,-10, -5, -5,-10,-10,-20,
]
KING_MG = [
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -20,-30,-30,-40,-40,-30,-30,-20,
    -10,-20,-20,-20,-20,-20,-20,-10,
     20, 20,  0,  0,  0,  0, 20, 20,
     20, 30, 10,  0,  0, 10, 30, 20,
]
KING_EG = [
     0, 0, 0, 0, 0, 0, 0, 0,
     0, 0, 0, 0, 0, 0, 0, 0,
     0, 0, 5, 5, 5, 5, 0, 0,
     0, 0, 5,10,10, 5, 0, 0,
     0, 0, 5,10,10, 5, 0, 0,
     0, 0, 5, 5, 5, 5, 0, 0,
     0, 0, 0, 0, 0, 0, 0, 0,
     0, 0, 0, 0, 0, 0, 0, 0,
]
TABLES = {P: PAWN_TABLE, N: KNIGHT_TABLE, B: BISHOP_TABLE, R: ROOK_TABLE, Q: QUEEN_TABLE}
KING_TAPER_CAP = 2400
BISHOP_PAIR_BONUS = 40


def game_phase(board):
    ph = 0
    for p in board.piece_map().values():
        if p.piece_type not in (P, K):
            ph += MAT[p.piece_type]
    return ph


def tapered_king(index, phase):
    mg = KING_MG[index]
    if phase >= KING_TAPER_CAP:
        return mg, mg, 0
    eg = KING_EG[index]
    val = int((mg * phase + eg * (KING_TAPER_CAP - phase)) / KING_TAPER_CAP)
    return val, mg, eg


def decompose(board):
    phase = game_phase(board)
    material = 0
    pst = 0
    king_mg_total = 0
    king_eg_total = 0
    wb = bb = 0
    detail = []
    for sq, p in board.piece_map().items():
        idx = sq ^ 56 if p.color == chess.WHITE else sq
        sign = 1 if p.color == chess.WHITE else -1
        material += sign * MAT[p.piece_type]
        if p.piece_type == K:
            v, mg, eg = tapered_king(idx, phase)
            king_mg_total += sign * mg
            king_eg_total += sign * eg
            pst += sign * v
            detail.append(("K", chess.square_name(sq), p.color, v, mg, eg))
        else:
            v = TABLES[p.piece_type][idx]
            pst += sign * v
            detail.append((chess.piece_symbol(p.piece_type), chess.square_name(sq), p.color, v, None, None))
        if p.piece_type == B:
            if p.color == chess.WHITE:
                wb += 1
            else:
                bb += 1
    bp = (BISHOP_PAIR_BONUS if wb >= 2 else 0) - (BISHOP_PAIR_BONUS if bb >= 2 else 0)
    return {"phase": phase, "material": material, "pst": pst, "bishop_pair": bp,
            "total": material + pst + bp, "king_mg_part": king_mg_total,
            "king_eg_part": king_eg_total, "detail": detail,
            "white_bishops": wb, "black_bishops": bb}


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--file":
        fens = [l.strip() for l in open(sys.argv[2]) if l.strip()]
    else:
        fens = sys.argv[1:]
    # verify against binary
    out = subprocess.run(["/Users/thibaut/ws/morue-main-ref/moruesec", "--eval"],
                         input="\n".join(fens) + "\n", capture_output=True, text=True).stdout
    binary = [int(l) for l in out.splitlines() if l.strip()]
    for fen, bval in zip(fens, binary):
        board = chess.Board(fen)
        d = decompose(board)
        ok = "OK" if d["total"] == bval else f"MISMATCH binary={bval}"
        print(f"FEN: {fen}")
        print(f"  phase={d['phase']} material={d['material']} pst={d['pst']} "
              f"bishop_pair={d['bishop_pair']} TOTAL={d['total']} ({ok})")
        print(f"  king taper: mg_part={d['king_mg_part']} eg_part={d['king_eg_part']} "
              f"(phase {d['phase']}/{KING_TAPER_CAP})")
        wk = board.king(chess.WHITE)
        bk = board.king(chess.BLACK)
        print(f"  kings: white {chess.square_name(wk) if wk is not None else '-'} "
              f"black {chess.square_name(bk) if bk is not None else '-'} "
              f"castling_rights={bool(board.castling_rights)}")
        print()


if __name__ == "__main__":
    main()
