#!/usr/bin/env python3
"""Independent cross-validation of tools/retro_oracle against python-chess.

For a random sample of valid positions in the modeled families, this
script recomputes the expected WDL (side-to-move perspective) from
python-chess's INDEPENDENT legal move generation plus oracle lookups of
the successor positions, and compares it with the oracle's own value
for the position. Terminals (mate/stalemate/insufficient material) are
classified by python-chess. Successors the oracle does not model as a
family but that are insufficient-material draws (KK/KBK/KNK) are
treated as draws, matching the oracle's Const(DRAW) rule.

This check would have caught the gen_legal captured-piece bug (missing
Qa1xf1+ in F4a_KQKQ): python-chess generates the capture, the oracle's
own move generation did not, and the successor-value recomputation
exposes the inconsistency.

Usage:
  uv run --with python-chess python3 tools/validate_oracle_xcheck.py \
      --oracle ./target/retro_oracle --oracle-dir target/oracle \
      --per-family 1500 --seed 7
"""

import argparse
import random
import subprocess
import sys

import chess

# family name -> material signature (piece symbols, any order)
WANT = {
    "F1a_KQKP7_bp": "KQkp",   # black pawn must be on rank 2 (its 7th)
    "F1b_KQKP7_wp": "KkqP",   # black queen vs white pawn on rank 7 (its 7th)
    "F4a_KQKQ": "KQkq",
    "F8a_KPK_bp": "Kkp",
    "F8b_KPK_wp": "KkP",
    "F2a_KQK_wq": "KQk",
    "F2b_KQK_bq": "Kkq",
}


def pawn_squares(board):
    return [sq for sq, p in board.piece_map().items() if p.piece_type == chess.PAWN]


def sample_positions(rng, per_family):
    samples = {name: [] for name in WANT}
    attempts = 0
    while any(len(v) < per_family for v in samples.values()) and attempts < 2000000:
        attempts += 1
        name = rng.choice(list(WANT))
        sig = WANT[name]
        board = chess.Board.empty()
        for sq, sym in zip(rng.sample(range(64), len(sig)), sig):
            board.set_piece_at(sq, chess.Piece.from_symbol(sym))
        pawns = pawn_squares(board)
        if name == "F1a_KQKP7_bp" and (len(pawns) != 1 or chess.square_rank(pawns[0]) != 1):
            continue
        if name == "F1b_KQKP7_wp" and (len(pawns) != 1 or chess.square_rank(pawns[0]) != 6):
            continue
        if name in ("F8a_KPK_bp", "F8b_KPK_wp") and (
            len(pawns) != 1 or chess.square_rank(pawns[0]) in (0, 7)
        ):
            continue
        for stm in (chess.WHITE, chess.BLACK):
            board.turn = stm
            if not board.is_valid():
                continue
            if len(samples[name]) < per_family:
                samples[name].append(board.fen())
    return samples, attempts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oracle", required=True)
    ap.add_argument("--oracle-dir", default="target/oracle")
    ap.add_argument("--per-family", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    samples, attempts = sample_positions(rng, args.per_family)
    total = sum(len(v) for v in samples.values())
    print(f"sampled {total} positions in {attempts} attempts: "
          + ", ".join(f"{k}={len(v)}" for k, v in samples.items()))

    # ---- gather positions + all successors -------------------------------
    pos_fens = []      # (family, fen)
    pos_index = []     # per position: list of ("query", fen) | ("const_draw", None)
    terminals = []     # per position: "mate" | "draw" | None

    for name, fens in samples.items():
        for fen in fens:
            board = chess.Board(fen)
            pos_fens.append((name, fen))
            if board.is_checkmate():
                terminals.append("mate")
                pos_index.append([])
                continue
            if board.is_stalemate() or board.is_insufficient_material():
                terminals.append("draw")
                pos_index.append([])
                continue
            terminals.append(None)
            idxs = []
            for mv in board.legal_moves:
                b2 = board.copy(stack=False)
                b2.push(mv)
                if b2.is_insufficient_material():
                    idxs.append(("const_draw", None))
                else:
                    idxs.append(("query", b2.fen()))
            pos_index.append(idxs)

    all_query = [fen for _, fen in pos_fens]
    for idxs in pos_index:
        for kind, fen in idxs:
            if kind == "query":
                all_query.append(fen)

    print(f"querying oracle on {len(all_query)} fens ...")
    proc = subprocess.run(
        [args.oracle, "query", args.oracle_dir],
        input=("\n".join(all_query) + "\n").encode(),
        capture_output=True,
        timeout=3600,
    )
    answers = proc.stdout.decode().split()
    if len(answers) != len(all_query):
        print(f"FATAL: expected {len(all_query)} answers, got {len(answers)}")
        sys.exit(2)

    pos_val = {}
    i = 0
    for _, fen in pos_fens:
        pos_val[fen] = answers[i]
        i += 1
    succ_val = {}
    for idxs in pos_index:
        for kind, fen in idxs:
            if kind == "query":
                succ_val[fen] = answers[i]
                i += 1

    # ---- compare ----------------------------------------------------------
    mismatches = []
    validity_flags = []
    unmodeled = 0
    checked = 0
    for (name, fen), term, idxs in zip(pos_fens, terminals, pos_index):
        own = pos_val[fen]
        if own == "?":
            unmodeled += 1
            continue
        if own == "X":
            validity_flags.append((fen, "oracle says illegal but python-chess valid"))
            continue
        if term == "mate":
            expected = "L"
        elif term == "draw":
            expected = "D"
        else:
            vals = []
            ok = True
            for kind, f2 in idxs:
                if kind == "const_draw":
                    vals.append("D")
                else:
                    v = succ_val[f2]
                    if v == "?":
                        ok = False
                        break
                    if v == "X":
                        validity_flags.append((f2, "successor illegal per oracle"))
                        ok = False
                        break
                    vals.append(v)
            if not ok:
                unmodeled += 1
                continue
            if any(v == "L" for v in vals):
                expected = "W"
            elif all(v == "W" for v in vals):
                expected = "L"
            else:
                expected = "D"
        checked += 1
        if expected != own:
            mismatches.append((name, fen, own, expected))

    print(f"checked {checked} positions (skipped unmodeled/invalid: {unmodeled})")
    print(f"validity flags: {len(validity_flags)}")
    for fen, why in validity_flags[:10]:
        print(f"  [{why}] {fen}")
    print(f"WDL MISMATCHES: {len(mismatches)}")
    for name, fen, own, exp in mismatches[:25]:
        print(f"  {name} {fen}  oracle={own} expected={exp}")
    if mismatches or validity_flags:
        sys.exit(1)
    print("OK: oracle agrees with independent move generation on all checked positions")


if __name__ == "__main__":
    main()
