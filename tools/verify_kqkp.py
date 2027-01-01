#!/usr/bin/env python3
"""Exhaustive KQKP recognizer verification for E6-c (see E6-LOG.md).

Enumerates the COMPLETE firing domain of the KQKP recognizer: every
KQKP position with the defender's pawn on its 7th rank on a rook or
bishop file (a/h/c/f), both defender colors, all king and queen
squares, both sides to move (~4M positions), processed in chunks.

For each position:
  1. mine --eval  -> classified draw iff eval == 0 while the
     reference (no recognizers) eval != 0 (cap gene KQKP_DRAW_CAP = 0)
  2. oracle query -> exact WDL (side-to-move perspective) from the
     independent retrograde tablebase (tools/retro_oracle.rs)

WIN-FLIP GUARD: a classified-draw position must NOT be an attacker
win in EITHER side-to-move variant (the recognizer is
turn-independent, so both variants must be non-wins).

Also reports coverage on a sample, and the Wikipedia published-line
pins. Exits non-zero if any win-flip is found.

Usage:
  uv run python3 tools/verify_kqkp.py \
      --mine ./target/release/moruesec \
      --ref /Users/thibaut/ws/morue-main-ref/moruesec \
      --oracle ./target/retro_oracle --oracle-dir target/oracle
"""

import argparse
import subprocess
import sys

FILES_RP = (0, 7)
FILES_BP = (2, 5)
CHUNK = 100000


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


def kings_adjacent(a, b):
    return max(abs(a % 8 - b % 8), abs(a // 8 - b // 8)) <= 1


def gen_domain():
    """Yield (fen, attacker_is_white, pawn_file) for the full domain."""
    for def_black in (True, False):
        for pf in FILES_RP + FILES_BP:
            if def_black:
                bp = 8 + pf          # black pawn on rank 2
                att_k_ch, att_q_ch, def_k_ch, def_p_ch = 'K', 'Q', 'k', 'p'
            else:
                bp = 48 + pf         # white pawn on rank 7
                att_k_ch, att_q_ch, def_k_ch, def_p_ch = 'k', 'q', 'K', 'P'
            for att_k in range(64):
                for def_k in range(64):
                    if def_k == bp or att_k == bp or att_k == def_k:
                        continue
                    if kings_adjacent(att_k, def_k):
                        continue
                    for q in range(64):
                        if q in (att_k, def_k, bp):
                            continue
                        pieces = {att_k: att_k_ch, q: att_q_ch,
                                  def_k: def_k_ch, bp: def_p_ch}
                        for stm in ('w', 'b'):
                            yield (fen_from_pieces(pieces, stm),
                                   def_black, pf)


def run_batch(cmd, fens, timeout=1200):
    p = subprocess.run(cmd, input="\n".join(fens) + "\n",
                       capture_output=True, text=True, timeout=timeout)
    vals = p.stdout.split()
    assert len(vals) == len(fens), (len(vals), len(fens), p.stderr[-300:])
    return vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mine", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--oracle", required=True)
    ap.add_argument("--oracle-dir", default="target/oracle")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    stats = {
        'total': 0, 'fired': 0, 'illegal_fired': 0, 'win_flips': 0,
        'true_draws': 0, 'attacker_losses': 0, 'oracle_unknown': 0,
    }
    by_file = {}
    win_flip_examples = []
    cov = {'sampled': 0, 'illegal': 0, 'true_draw': 0, 'caught': 0}
    sample_every = 64  # ~1/64 of the domain for coverage

    gen = gen_domain()
    chunk = []
    chunk_meta = []
    done = False
    while not done:
        chunk, chunk_meta = [], []
        for _ in range(CHUNK):
            try:
                fen, aw, pf = next(gen)
            except StopIteration:
                done = True
                break
            chunk.append(fen)
            chunk_meta.append((aw, pf))
            if args.limit and stats['total'] + len(chunk) >= args.limit:
                done = True
                break
        if not chunk:
            break
        stats['total'] += len(chunk)

        mine = [int(x) for x in run_batch([args.mine, "--eval"], chunk)]
        ref = [int(x) for x in run_batch([args.ref, "--eval"], chunk)]

        fired_idx = [i for i in range(len(chunk))
                     if mine[i] == 0 and ref[i] != 0]
        stats['fired'] += len(fired_idx)

        if fired_idx:
            fired_fens = [chunk[i] for i in fired_idx]
            wdl = run_batch([args.oracle, "query", args.oracle_dir], fired_fens)
            for k, i in enumerate(fired_idx):
                aw, pf = chunk_meta[i]
                v = wdl[k]
                stm_white = chunk[i].split()[1] == 'w'
                key = ('RP' if pf in FILES_RP else 'BP',
                       'defBlack' if aw else 'defWhite')
                st = by_file.setdefault(key, {'fired': 0, 'win_flip': 0,
                                              'draw': 0, 'loss': 0, 'illegal': 0})
                st['fired'] += 1
                if v == 'X':
                    stats['illegal_fired'] += 1
                    st['illegal'] += 1
                    continue
                if v == '?':
                    stats['oracle_unknown'] += 1
                    continue
                attacker_to_move = (stm_white == aw)
                attacker_wins = (v == 'W') if attacker_to_move else (v == 'L')
                attacker_loses = (v == 'L') if attacker_to_move else (v == 'W')
                if attacker_wins:
                    stats['win_flips'] += 1
                    st['win_flip'] += 1
                    if len(win_flip_examples) < 25:
                        win_flip_examples.append(
                            (chunk[i], v, mine[i], ref[i]))
                elif attacker_loses:
                    stats['attacker_losses'] += 1
                    st['loss'] += 1
                else:
                    stats['true_draws'] += 1
                    st['draw'] += 1

        # coverage sample
        for i in range(0, len(chunk), sample_every):
            aw, pf = chunk_meta[i]
            cov['sampled'] += 1
            # oracle query one at a time is slow; batch below instead
        # batch the coverage sample for this chunk
        sample_idx = list(range(0, len(chunk), sample_every))
        if sample_idx:
            sample_fens = [chunk[i] for i in sample_idx]
            sample_wdl = run_batch([args.oracle, "query", args.oracle_dir],
                                   sample_fens)
            for k, i in enumerate(sample_idx):
                v = sample_wdl[k]
                if v == 'X':
                    cov['illegal'] += 1
                    continue
                if v == '?':
                    continue
                aw, pf = chunk_meta[i]
                stm_white = chunk[i].split()[1] == 'w'
                attacker_to_move = (stm_white == aw)
                attacker_wins = (v == 'W') if attacker_to_move else (v == 'L')
                attacker_loses = (v == 'L') if attacker_to_move else (v == 'W')
                if not attacker_wins and not attacker_loses:
                    cov['true_draw'] += 1
                    if mine[i] == 0 and ref[i] != 0:
                        cov['caught'] += 1

        print(f"\rprocessed {stats['total']} positions, "
              f"fired {stats['fired']}, win-flips {stats['win_flips']}",
              end='', flush=True)

    print("\n\n=== WIN-FLIP GUARD RESULT (exhaustive over firing domain) ===")
    print(f"domain positions processed: {stats['total']}")
    print(f"classified draws (recognizer fired): {stats['fired']}")
    print(f"  illegal positions among fired (skipped): {stats['illegal_fired']}")
    print(f"  oracle unknown: {stats['oracle_unknown']}")
    print(f"  ATTACKER WINS among classified draws: {stats['win_flips']}")
    print(f"  true draws among classified: {stats['true_draws']}")
    print(f"  attacker losses among classified: {stats['attacker_losses']}")
    for f, v, m, r in win_flip_examples:
        print(f"  WIN-FLIP: {f} oracle={v} mine={m} ref={r}")
    print("\nby file class / defender color:")
    for key, st in sorted(by_file.items()):
        print(f"  {key}: {st}")
    print(f"\ncoverage sample: {cov}")
    if cov['true_draw']:
        print(f"draw coverage: {cov['caught']}/{cov['true_draw']} = "
              f"{100.0 * cov['caught'] / cov['true_draw']:.1f}%")

    print("\n=== Wikipedia published-line pins ===")
    pins = [
        ("RP stalemate line end (Qb3, Ka1, Pa2, K far) - draw",
         "7K/8/8/8/8/1Q6/p7/k7 w - - 0 1", 'D'),
        ("RP win: K e3 close (Wikipedia win-area example)",
         "8/8/8/3Q4/8/4K3/p7/k7 w - - 0 1", 'W'),
        ("BP lee trap line end (Qe2, Ka1, Pc2, K far) - draw",
         "7K/8/8/8/8/8/2p1Q3/k7 w - - 0 1", 'D'),
        ("BP lee win: K c4 reaches b3 in one move",
         "8/8/8/8/2K5/8/2p1Q3/k7 w - - 0 1", 'W'),
        ("KQKQ mate-in-1 after promotion (Wikipedia RP line 3.Qc2#)",
         "8/8/8/8/8/3K4/3Q4/qk6 w - - 0 1", 'W'),
    ]
    pin_wdl = run_batch([args.oracle, "query", args.oracle_dir],
                        [p[1] for p in pins])
    for (desc, fen, expect), got in zip(pins, pin_wdl):
        ok = "OK " if got == expect else "MISMATCH"
        print(f"  [{ok}] {desc}: expected {expect}, oracle {got}  ({fen})")

    sys.exit(1 if stats['win_flips'] else 0)


if __name__ == "__main__":
    main()
