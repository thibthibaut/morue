#!/usr/bin/env python3
"""Offline simulation: e5-a2 with blocked passers earning ZERO bonus.

bonus_i = score_e5a2 - score_main is the EXACT per-position passer-term
contribution of e5-a2 (the only eval difference between the two
binaries). Simulated variant S zeroes the bonus on blocked passers:
  - no_passer / all_free positions: unchanged (exact)
  - all_blocked positions: score = main (exact)
  - mixed positions (free AND blocked passers): split unknown ->
    report lower bound (zero whole bonus) and upper bound (keep whole
    bonus).
Reads /tmp/e5screen_scores.tsv written by e5screen_buckets.py.
"""
import csv

ROWS = []
with open("/tmp/e5screen_scores.tsv") as f:
    r = csv.DictReader(f, delimiter="\t")
    for row in r:
        ROWS.append(row)

def classify(row):
    np_, nb = int(row["n_pass"]), int(row["n_blocked"])
    if np_ == 0:
        return "no_passer"
    if nb == 0:
        return "all_free"
    if nb == np_:
        return "all_blocked"
    return "mixed"

counts = {}
for row in ROWS:
    c = classify(row)
    counts[c] = counts.get(c, 0) + 1
print("position classes:", counts)

def mae(scores, labels, pred=lambda i: True):
    sel = [(s, l) for i, (s, l) in enumerate(zip(scores, labels)) if pred(i)]
    return sum(abs(s - l) for s, l in sel) / len(sel), len(sel)

labels = [float(r["label"]) for r in ROWS]
main = [float(r["main"]) for r in ROWS]
a2 = [float(r["e5a2"]) for r in ROWS]
endgame = [r["endgame"] == "1" for r in ROWS]
classes = [classify(r) for r in ROWS]

# simulated scores under both bounds for mixed positions
sim_low, sim_high = [], []
for i, row in enumerate(ROWS):
    c = classes[i]
    if c in ("no_passer", "all_blocked"):
        sim_low.append(main[i]); sim_high.append(main[i])
    elif c == "all_free":
        sim_low.append(a2[i]); sim_high.append(a2[i])
    else:  # mixed
        sim_low.append(main[i])   # zero the whole bonus (lower bound of score)
        sim_high.append(a2[i])    # keep the whole bonus (upper bound)

print("\n=== full dev (46,553) ===")
for name, s in [("main", main), ("e5-a2 actual", a2),
                ("SIM e5-a2+blocked=0 (low)", sim_low),
                ("SIM e5-a2+blocked=0 (high)", sim_high)]:
    m, n = mae(s, labels)
    print(f"{name:32s} MAE={m:7.2f}  (delta vs main {m - mae(main, labels)[0]:+.2f})")

print("\n=== endgame bucket (<10 pieces, n=11,844) ===")
for name, s in [("main", main), ("e5-a2 actual", a2),
                ("SIM low", sim_low), ("SIM high", sim_high)]:
    m, n = mae(s, labels, lambda i: endgame[i])
    base, _ = mae(main, labels, lambda i: endgame[i])
    print(f"{name:32s} MAE={m:7.2f}  (delta vs main {m - base:+.2f})")

print("\n=== equal bucket (|label|<100) ===")
eq = [abs(l) < 100 for l in labels]
for name, s in [("main", main), ("e5-a2 actual", a2),
                ("SIM low", sim_low), ("SIM high", sim_high)]:
    m, n = mae(s, labels, lambda i: eq[i])
    base, _ = mae(main, labels, lambda i: eq[i])
    print(f"{name:32s} MAE={m:7.2f}  (delta vs main {m - base:+.2f})")

# target check
base_full, _ = mae(main, labels)
base_end, _ = mae(main, labels, lambda i: endgame[i])
base_eq, _ = mae(main, labels, lambda i: eq[i])
print(f"\ntargets: full <= {base_full*1.005:.2f} (+0.5%), endgame <= {base_end*0.97:.2f} (-3%), equal <= {base_eq*1.02:.2f} (+2%)")
for name, s in [("SIM low", sim_low), ("SIM high", sim_high)]:
    mf, _ = mae(s, labels)
    me, _ = mae(s, labels, lambda i: endgame[i])
    mq, _ = mae(s, labels, lambda i: eq[i])
    print(f"{name}: full {mf:.2f} {'PASS' if mf <= base_full*1.005 else 'FAIL'}, "
          f"endgame {me:.2f} {'PASS' if me <= base_end*0.97 else 'FAIL'}, "
          f"equal {mq:.2f} {'PASS' if mq <= base_eq*1.02 else 'FAIL'}")
