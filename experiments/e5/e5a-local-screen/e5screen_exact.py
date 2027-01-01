#!/usr/bin/env python3
"""Exact arithmetic re-derivation from the EXISTING per-position score dump
(/tmp/e5screen_scores.tsv). No engine execution, no new screen: pure
arithmetic on scores already computed in the previous session.

Outputs: precise MAEs per engine per canonical bucket, exact target
thresholds, miss margins, sub-bucket table, simulation bounds, and
per-passer-color signed bias on blocked-passer positions (light
python-chess re-classification of the 7,493 has_blocked FENs only).
"""
import csv
import chess

ROWS = list(csv.DictReader(open("/tmp/e5screen_scores.tsv"), delimiter="\t"))
ENG = ["main", "e5a", "e5a2", "e5a3"]
labels = [float(r["label"]) for r in ROWS]
S = {e: [float(r[e]) for r in ROWS] for e in ENG}

def pc(fen):
    return sum(c.isalpha() for c in fen.split()[0])

PCS = [pc(r["fen"]) for r in ROWS]

def mae(e, pred):
    sel = [(s, l) for s, l, r in zip(S[e], labels, ROWS) if pred(r, labels[ROWS.index(r)] if False else 0)] if False else None
    return None

def mae2(e, idxs):
    sel = [(S[e][i], labels[i]) for i in idxs]
    return sum(abs(s - l) for s, l in sel) / len(sel), len(sel)

ALL = list(range(len(ROWS)))
BUCKETS = {
    "full": ALL,
    "equal": [i for i in ALL if abs(labels[i]) < 100],
    "100-500": [i for i in ALL if 100 <= abs(labels[i]) < 500],
    ">=500": [i for i in ALL if abs(labels[i]) >= 500],
    ">=20pc": [i for i in ALL if PCS[i] >= 20],
    "10-19pc": [i for i in ALL if 10 <= PCS[i] <= 19],
    "<10pc": [i for i in ALL if PCS[i] < 10],
}

print("=== precise MAE (3 decimals) ===")
prec = {}
for b, idxs in BUCKETS.items():
    row = []
    for e in ENG:
        m, n = mae2(e, idxs)
        prec[(e, b)] = m
        row.append(f"{m:9.3f}")
    print(f"{b:8s} n={len(idxs):6d} " + " ".join(row))

print("\n=== exact target thresholds ===")
m_full = prec[("main", "full")]
m_eq = prec[("main", "equal")]
m_end = prec[("main", "<10pc")]
print(f"main precise: full={m_full:.4f} equal={m_eq:.4f} endgame={m_end:.4f}")
print(f"full  +0.5% band : {m_full:.4f} x 1.005 = {m_full*1.005:.4f}  (rounded-canonical 138.6 x 1.005 = {138.6*1.005:.4f})")
print(f"equal +2%   band : {m_eq:.4f} x 1.02  = {m_eq*1.02:.4f}  (rounded-canonical 107.3 x 1.02  = {107.3*1.02:.4f})")
print(f"endgame -3% target: {m_end:.4f} x 0.97  = {m_end*0.97:.4f}  (rounded-canonical 158.4 x 0.97  = {158.4*0.97:.4f})")

print("\n=== verdict arithmetic per variant ===")
for e in ["e5a", "e5a2", "e5a3"]:
    for b, thr, kind in [("full", m_full*1.005, "band"), ("equal", m_eq*1.02, "band"), ("<10pc", m_end*0.97, "target")]:
        v = prec[(e, b)]
        d = v - prec[("main", b)]
        pct = 100 * d / prec[("main", b)]
        if kind == "band":
            margin = v - thr
            verdict = "PASS" if margin <= 0 else "FAIL"
            print(f"{e:5s} {b:7s}: {v:8.3f} vs main {prec[('main',b)]:8.3f} -> {d:+6.3f}cp ({pct:+.2f}%) | {kind} <= {thr:.3f} | miss {margin:+.3f}cp -> {verdict}")
        else:
            need = prec[("main", b)] - thr  # improvement required
            gap = v - thr
            verdict = "PASS" if v <= thr else "FAIL"
            print(f"{e:5s} {b:7s}: {v:8.3f} vs main {prec[('main',b)]:8.3f} -> {d:+6.3f}cp ({pct:+.2f}%) | target <= {thr:.3f} (needed {-need:+.3f}cp improvement, got {d:+.3f}) | gap {gap:+.3f}cp -> {verdict}")

print("\n=== sub-buckets (precise) ===")
for b in ["no_passer", "free_only", "has_blocked"]:
    idxs = [i for i in ALL if ROWS[i]["bucket"] == b]
    cells = []
    for e in ENG:
        m, n = mae2(e, idxs)
        cells.append(m)
    base = cells[0]
    print(f"{b:12s} n={len(idxs):6d} main={base:8.3f} " + " ".join(f"{e}={c:8.3f}({c-base:+6.3f})" for e, c in zip(ENG[1:], cells[1:])))
for b in ["free_only", "has_blocked"]:
    idxs = [i for i in ALL if ROWS[i]["bucket"] == b and PCS[i] < 10]
    cells = [mae2(e, idxs)[0] for e in ENG]
    base = cells[0]
    print(f"endgame&{b:12s} n={len(idxs):6d} main={base:8.3f} " + " ".join(f"{e}={c:8.3f}({c-base:+6.3f})" for e, c in zip(ENG[1:], cells[1:])))

print("\n=== simulation: e5-a2 with blocked passers zeroed (precise) ===")
def cls(r):
    np_, nb = int(r["n_pass"]), int(r["n_blocked"])
    if np_ == 0: return "no_passer"
    if nb == 0: return "all_free"
    if nb == np_: return "all_blocked"
    return "mixed"
classes = [cls(r) for r in ROWS]
from collections import Counter
print("classes:", dict(Counter(classes)))
sim_low, sim_high = [], []
for i, r in enumerate(ROWS):
    c = classes[i]
    if c in ("no_passer", "all_blocked"):
        sim_low.append(S["main"][i]); sim_high.append(S["main"][i])
    elif c == "all_free":
        sim_low.append(S["e5a2"][i]); sim_high.append(S["e5a2"][i])
    else:
        sim_low.append(S["main"][i]); sim_high.append(S["e5a2"][i])
def mae_list(xs, idxs):
    return sum(abs(xs[i] - labels[i]) for i in idxs) / len(idxs)
for name, xs in [("main", S["main"]), ("e5a2 actual", S["e5a2"]), ("SIM low", sim_low), ("SIM high", sim_high)]:
    mf = mae_list(xs, ALL); me = mae_list(xs, BUCKETS["<10pc"]); mq = mae_list(xs, BUCKETS["equal"])
    print(f"{name:12s} full={mf:8.3f} endgame={me:8.3f} equal={mq:8.3f}")
print(f"thresholds: full<={m_full*1.005:.3f} endgame<={m_end*0.97:.3f} equal<={m_eq*1.02:.3f}")

print("\n=== per-passer-color signed bias on has_blocked (main + e5a2) ===")
# light re-classification of only the 7,493 has_blocked FENs
groups = {"white_only": [], "black_only": [], "both": []}
for i, r in enumerate(ROWS):
    if r["bucket"] != "has_blocked":
        continue
    fen = r["fen"]
    if len(fen.split()) == 4:
        fen += " 0 1"
    board = chess.Board(fen)
    colors = set()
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
                colors.add(p.color)
    key = "both" if len(colors) == 2 else ("white_only" if colors == {chess.WHITE} else "black_only")
    groups[key].append(i)
for g, idxs in groups.items():
    if not idxs:
        continue
    line = f"{g:12s} n={len(idxs):5d}"
    for e in ["main", "e5a2"]:
        bias = sum(S[e][i] - labels[i] for i in idxs) / len(idxs)
        m = mae2(e, idxs)[0]
        line += f" | {e}: bias {bias:+7.2f} MAE {m:7.2f}"
    print(line)
# endgame-only split
print("--- endgame (<10pc) has_blocked only ---")
for g, idxs in groups.items():
    idxs = [i for i in idxs if PCS[i] < 10]
    if not idxs:
        continue
    line = f"{g:12s} n={len(idxs):5d}"
    for e in ["main", "e5a2"]:
        bias = sum(S[e][i] - labels[i] for i in idxs) / len(idxs)
        m = mae2(e, idxs)[0]
        line += f" | {e}: bias {bias:+7.2f} MAE {m:7.2f}"
    print(line)
