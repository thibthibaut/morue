#!/usr/bin/env python3
"""Offline simulation of the PENALTY-ONLY blockaded-passer idea on top of
main's eval, from EXISTING per-position scores (no engine execution).

P(c) = main_score - c*(white blocked passers) + c*(black blocked passers)
(White-perspective: a blocked WHITE passer lowers White's score by c;
a blocked BLACK passer raises it by c.)

Sweeps c and reports full/equal/endgame MAE vs the pre-registered
thresholds. Also reports the per-color bias after penalty at each c.
Light python-chess re-classification of the 7,493 has_blocked FENs only.
"""
import csv
import chess

ROWS = list(csv.DictReader(open("/tmp/e5screen_scores.tsv"), delimiter="\t"))
labels = [float(r["label"]) for r in ROWS]
main = [float(r["main"]) for r in ROWS]
PCS = [sum(c.isalpha() for c in r["fen"].split()[0]) for r in ROWS]
ALL = list(range(len(ROWS)))
EQ = [i for i in ALL if abs(labels[i]) < 100]
END = [i for i in ALL if PCS[i] < 10]

# per-position blocked-passer counts by color (has_blocked rows only)
W = [0] * len(ROWS)
B = [0] * len(ROWS)
for i, r in enumerate(ROWS):
    if r["bucket"] != "has_blocked":
        continue
    fen = r["fen"] + (" 0 1" if len(r["fen"].split()) == 4 else "")
    board = chess.Board(fen)
    for sq in chess.SQUARES:
        p = board.piece_at(sq)
        if not p or p.piece_type != chess.PAWN:
            continue
        f, rk = chess.square_file(sq), chess.square_rank(sq)
        d = 1 if p.color == chess.WHITE else -1
        passed = True
        rr = rk + d
        while 0 <= rr <= 7:
            for df in (-1, 0, 1):
                ff = f + df
                if 0 <= ff <= 7:
                    q = board.piece_at(chess.square(ff, rr))
                    if q and q.piece_type == chess.PAWN and (q.color != p.color or df == 0):
                        passed = False
            rr += d
        if passed:
            stop = chess.square(f, rk + d)
            if 0 <= rk + d <= 7 and board.piece_at(stop) is not None:
                if p.color == chess.WHITE:
                    W[i] += 1
                else:
                    B[i] += 1

def mae(xs, idxs):
    return sum(abs(xs[i] - labels[i]) for i in idxs) / len(idxs)

m_full = mae(main, ALL); m_eq = mae(main, EQ); m_end = mae(main, END)
print(f"main: full={m_full:.3f} equal={m_eq:.3f} endgame={m_end:.3f}")
print(f"thresholds: full<={m_full*1.005:.3f} equal<={m_eq*1.02:.3f} endgame<={m_end*0.97:.3f}")
print(f"\n{'c':>4s} {'full':>8s} {'equal':>8s} {'endgame':>8s}  verdicts (full/equal/endgame)")
for c in [0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 80]:
    xs = [main[i] - c * W[i] + c * B[i] for i in ALL]
    mf, mq, me = mae(xs, ALL), mae(xs, EQ), mae(xs, END)
    v = lambda x, t: "P" if x <= t else "F"
    print(f"{c:4d} {mf:8.3f} {mq:8.3f} {me:8.3f}  {v(mf, m_full*1.005)}/{v(mq, m_eq*1.02)}/{v(me, m_end*0.97)}"
          f"   deltas vs main: {mf-m_full:+.3f}/{mq-m_eq:+.3f}/{me-m_end:+.3f}")

# best-c detail: per-color bias at c=20 and c=30 on has_blocked
for c in [20, 30]:
    print(f"\nper-color bias at c={c} (has_blocked):")
    for name, pred in [("white_only", lambda i: W[i] > 0 and B[i] == 0),
                       ("black_only", lambda i: B[i] > 0 and W[i] == 0),
                       ("both", lambda i: W[i] > 0 and B[i] > 0)]:
        idxs = [i for i in ALL if ROWS[i]["bucket"] == "has_blocked" and pred(i)]
        if not idxs:
            continue
        b0 = sum(main[i] - labels[i] for i in idxs) / len(idxs)
        xs = [main[i] - c * W[i] + c * B[i] for i in ALL]
        b1 = sum(xs[i] - labels[i] for i in idxs) / len(idxs)
        print(f"  {name:12s} n={len(idxs):5d} bias main {b0:+7.2f} -> P({c}) {b1:+7.2f}")
