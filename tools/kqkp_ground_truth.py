#!/usr/bin/env python3
"""KQKP7 ground truth under the (fixed) retrograde oracle — E6-c.

Enumerates the COMPLETE KQKP7 domain (defender pawn on its 7th rank on
rook/bishop files a/h/c/f, both defender colors, all king/queen
squares, both sides to move), queries the oracle for every position,
and reports:

  1. Shipped win-box gate precision: of the placements where the
     attacking king is inside the box (|df|<=4, |dr|<=3 from the
     promotion square), the fraction that are true attacker wins
     (win_any = in at least one stm variant, win_both = in both),
     by file class (RP/BP) and defender color; also with the
     defender-king corner-zone variant gate for comparison.
  2. Full-domain recall context: how many placements do NOT fire and
     are still attacker wins (what the bonus misses).
  3. Wikipedia published-line pins re-verified.

Usage:
  python3 tools/kqkp_ground_truth.py --oracle ./target/retro_oracle \
      --oracle-dir target/oracle [--chunk 40000]
"""

import argparse
import subprocess
import sys
from collections import Counter

FILES_RP = (0, 7)
FILES_BP = (2, 5)


def fen_from_pieces(pieces, stm):
    ranks = []
    for r in range(7, -1, -1):
        row = ''
        empty = 0
        for f in range(8):
            sq = r * 8 + f
            if sq in pieces:
                if empty:
                    row += str(empty)
                    empty = 0
                row += pieces[sq]
            else:
                empty += 1
        if empty:
            row += str(empty)
        ranks.append(row)
    return f"{'/'.join(ranks)} {stm} - - 0 1"


def cheb(a, b):
    return max(abs(a % 8 - b % 8), abs(a // 8 - b // 8))


def manh(a, b):
    return abs(a % 8 - b % 8) + abs(a // 8 - b // 8)


def gen_placements():
    """Yield (pieces_w, pieces_b, def_black, pawn_file, promo, att_k, def_k)."""
    for def_black in (True, False):
        for pf in FILES_RP + FILES_BP:
            if def_black:
                bp = 8 + pf           # black pawn on rank 2 (its 7th)
                promo = bp - 8
                ak, aq, dkc, dp = 'K', 'Q', 'k', 'p'
            else:
                bp = 48 + pf          # white pawn on rank 7 (its 7th)
                promo = bp + 8
                ak, aq, dkc, dp = 'k', 'q', 'K', 'P'
            for att_k in range(64):
                for def_k in range(64):
                    if def_k == bp or att_k == bp or att_k == def_k:
                        continue
                    if cheb(att_k, def_k) <= 1:
                        continue
                    for q in range(64):
                        if q in (att_k, def_k, bp):
                            continue
                        pieces = {att_k: ak, q: aq, def_k: dkc, bp: dp}
                        yield (pieces, def_black, pf, promo, att_k, def_k, q)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oracle", default="./target/retro_oracle")
    ap.add_argument("--oracle-dir", default="target/oracle")
    ap.add_argument("--chunk", type=int, default=40000,
                    help="placements per oracle spawn")
    args = ap.parse_args()

    stats = Counter()
    chunk_fens = []
    chunk_meta = []

    def flush():
        if not chunk_fens:
            return
        p = subprocess.run(
            [args.oracle, "query", args.oracle_dir],
            input="\n".join(chunk_fens) + "\n",
            capture_output=True, text=True, timeout=3600)
        wdl = p.stdout.split()
        assert len(wdl) == len(chunk_fens), (len(wdl), len(chunk_fens))
        # pairs: (w, b) per placement
        for i in range(0, len(chunk_fens), 2):
            meta = chunk_meta[i // 2]
            v_w, v_b = wdl[i], wdl[i + 1]
            (def_black, pf, promo, att_k, def_k, in_box, in_zone) = meta
            if v_w == 'X' or v_b == 'X':
                stats[('illegal',)] += 1
                continue
            if v_w == '?' or v_b == '?':
                stats[('unmodeled',)] += 1
                continue
            aw = def_black  # attacker is White iff defender is Black
            # attacker wins this stm variant?
            w_w = (v_w == 'W') if aw else (v_w == 'L')
            w_b = (v_b == 'L') if aw else (v_b == 'W')
            cls = 'RP' if pf in FILES_RP else 'BP'
            dc = 'defB' if def_black else 'defW'
            for gate_name, fired in (("box", in_box), ("box+zone", in_box and in_zone)):
                key = (gate_name, cls, dc, fired)
                stats[key + ('total',)] += 1
                if w_w or w_b:
                    stats[key + ('win_any',)] += 1
                if w_w and w_b:
                    stats[key + ('win_both',)] += 1
            stats[('domain', cls, dc, 'total')] += 1
            if w_w or w_b:
                stats[('domain', cls, dc, 'win_any')] += 1
        chunk_fens.clear()
        chunk_meta.clear()

    n = 0
    for pieces, def_black, pf, promo, att_k, def_k, q in gen_placements():
        df = abs(att_k % 8 - promo % 8)
        dr = abs(att_k // 8 - promo // 8)
        in_box = df <= 4 and dr <= 3
        in_zone = cheb(def_k, promo) <= 1
        for stm in ('w', 'b'):
            chunk_fens.append(fen_from_pieces(pieces, stm))
        chunk_meta.append((def_black, pf, promo, att_k, def_k, in_box, in_zone))
        n += 1
        if len(chunk_meta) >= args.chunk:
            flush()
            if n % 200000 == 0:
                print(f"  ... {n} placements", flush=True)
    flush()
    print(f"total placements: {n}")

    print("\n=== shipped box gate precision (fired placements) ===")
    for gate in ("box", "box+zone"):
        for cls in ("RP", "BP"):
            for dc in ("defB", "defW"):
                key = (gate, cls, dc, True)
                tot = stats[key + ('total',)]
                if tot == 0:
                    continue
                wa = stats[key + ('win_any',)]
                wb = stats[key + ('win_both',)]
                print(f"  {gate:8s} {cls} {dc}: fired={tot} "
                      f"win_any={wa} ({100.0*wa/tot:.2f}%) "
                      f"win_both={wb} ({100.0*wb/tot:.2f}%)")
    print("\n=== full domain (all placements, fired or not) ===")
    for cls in ("RP", "BP"):
        for dc in ("defB", "defW"):
            key = ('domain', cls, dc)
            tot = stats[key + ('total',)]
            wa = stats[key + ('win_any',)]
            print(f"  {cls} {dc}: total={tot} win_any={wa} ({100.0*wa/tot:.2f}%)")
    print("\n=== not-fired placements that are still attacker wins (bonus misses) ===")
    for cls in ("RP", "BP"):
        for dc in ("defB", "defW"):
            fired = stats[('box', cls, dc, True, 'total')]
            fired_wa = stats[('box', cls, dc, True, 'win_any')]
            tot = stats[('domain', cls, dc, 'total')]
            tot_wa = stats[('domain', cls, dc, 'win_any')]
            miss = (tot - fired)
            miss_wa = tot_wa - fired_wa
            print(f"  {cls} {dc}: not fired={miss} of which win_any={miss_wa} "
                  f"({100.0*miss_wa/miss:.2f}% of not-fired)" if miss else f"  {cls} {dc}: none")
    print(f"\nillegal: {stats[('illegal',)]}  unmodeled: {stats[('unmodeled',)]}")

    # ---- Wikipedia pins ----------------------------------------------------
    pins = [
        ("RP stalemate line end (Wikipedia)", "7K/8/8/8/8/1Q6/p7/k7 w - - 0 1", "D"),
        ("RP win (Wikipedia)", "8/8/8/3Q4/8/4K3/p7/k7 w - - 0 1", "W"),
        ("BP trap (Wikipedia)", "7K/8/8/8/8/8/2p1Q3/k7 w - - 0 1", "D"),
        ("BP lee win (Wikipedia)", "8/8/8/8/2K5/8/2p1Q3/k7 w - - 0 1", "W"),
        ("KQKQ pin (exploratory)", "8/8/8/8/8/3K4/3Q4/qk6 w - - 0 1", None),
    ]
    p = subprocess.run([args.oracle, "query", args.oracle_dir],
                       input="\n".join(f for _, f, _ in pins) + "\n",
                       capture_output=True, text=True, timeout=600)
    got = p.stdout.split()
    print("\n=== pins ===")
    for (desc, fen, expect), g in zip(pins, got):
        mark = "" if expect is None else ("OK" if g == expect else "MISMATCH")
        print(f"  [{mark or 'info'}] {desc}: oracle={g} expected={expect}  {fen}")


if __name__ == "__main__":
    main()
