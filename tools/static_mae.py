#!/usr/bin/env python3
"""Fast sharded static-MAE scorer (the <=15min fast loop's core metric).

Uses the engine's `--eval` batch mode (one process per shard, FENs on
stdin, one cp score per line). Shards the TSV across --jobs workers so
a full 46k-position dev screen takes ~1-2 min on a laptop. Deterministic
(no movetime), so it can run anywhere anytime.

Output: MAE overall + by label magnitude + by piece count + Spearman +
sign agreement, same buckets as hl_measure.py (cross-checked against
it: main @ 139e4c9 must reproduce 138.6 / 107.3 / 216.4 / 515.8 /
122.0 / 140.4 / 158.4, rho 0.300, sign 0.760).

Usage: python3 tools/static_mae.py --engine <binary> --tsv <file> [--jobs 6]
"""
import argparse
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor


def piece_count(fen: str) -> int:
    return sum(c.isalpha() for c in fen.split()[0])


def eval_chunk(engine: str, fens: list[str]) -> list[float | None]:
    """Batch-eval FENs (4-field) via the engine's --eval mode."""
    stdin = "\n".join(fens) + "\n"
    proc = subprocess.run([engine, "--eval"], input=stdin, capture_output=True,
                          text=True, timeout=600)
    out = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        out.append(None if line == "ERROR" else float(line))
    if len(out) != len(fens):
        raise RuntimeError(f"eval count mismatch: {len(out)} vs {len(fens)}")
    return out


def spearman(xs: list[float], ys: list[float]) -> float:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    n = len(xs)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--tsv", required=True)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    rows = []
    with open(args.tsv) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2:
                rows.append((parts[0], int(parts[1])))
    if args.limit:
        rows = rows[: args.limit]
    n = len(rows)
    fens = [r[0] for r in rows]
    labels = [float(r[1]) for r in rows]

    # shard
    k = max(1, min(args.jobs, n))
    chunks = [fens[i::k] for i in range(k)]
    with ThreadPoolExecutor(max_workers=k) as ex:
        results = list(ex.map(lambda c: eval_chunk(args.engine, c), chunks))
    scores: list[float | None] = [None] * n
    for i in range(k):
        for j, s in enumerate(results[i]):
            scores[i + j * k] = s

    pairs = [(s, l, f) for s, l, f in zip(scores, labels, fens) if s is not None]
    m = len(pairs)
    mae = sum(abs(s - l) for s, l, _ in pairs) / m
    print(f"=== static MAE over {m}/{n} positions ===")
    print(f"MAE: {mae:.1f} cp")

    def bucket(name, pred):
        sel = [(s, l) for s, l, f in pairs if pred(l, f)]
        if sel:
            b = sum(abs(s - l) for s, l in sel) / len(sel)
            print(f"  {name:28s} n={len(sel):6d}  MAE={b:7.1f} cp")

    print("--- by label magnitude ---")
    bucket("|label| <100 (equal)", lambda l, f: abs(l) < 100)
    bucket("|label| 100-500", lambda l, f: 100 <= abs(l) < 500)
    bucket("|label| >=500", lambda l, f: abs(l) >= 500)
    print("--- by piece count ---")
    bucket(">=20 pieces", lambda l, f: piece_count(f) >= 20)
    bucket("10-19", lambda l, f: 10 <= piece_count(f) <= 19)
    bucket("<10 (endgame)", lambda l, f: piece_count(f) < 10)

    ours = [s for s, _, _ in pairs]
    labs = [l for _, l, _ in pairs]
    print(f"Spearman rho: {spearman(ours, labs):.3f}")
    dec = [(s, l) for s, l, _ in pairs if abs(l) >= 100]
    if dec:
        sign = sum(1 for s, l in dec if (s > 0) == (l > 0)) / len(dec)
        print(f"sign agreement (|label|>=100, n={len(dec)}): {sign:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())