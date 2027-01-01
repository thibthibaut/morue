#!/usr/bin/env python3
"""Local proxy for the pre-registered E6-c target (static MAE bands).

Reads the canonical dev TSV (FEN<TAB>lichess cloud-eval cp label,
White-perspective — same convention as the canonical static_mae_dev
panel metric), batch-evals every FEN through two engines' `--eval`
mode (one process each, one score per line), and prints FULL + bucket
MAEs (canonical panel buckets: equal |label|<100, endgame <10 pieces,
decisive |label|>=300) for both engines plus the deltas.

The official screen is run LATER by the main agent on pookie; this
script only provides the local measurement. Usage:

    python3 tools/mae_dev_local.py <tsv> <mine_binary> <ref_binary>
"""
import subprocess
import sys


def batch_evals(engine, fens):
    """One `engine --eval` process over all FENs; one cp score per line."""
    proc = subprocess.run(
        [engine, "--eval"],
        input=("\n".join(fens) + "\n").encode(),
        capture_output=True,
        timeout=900,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{engine} exited {proc.returncode}: {proc.stderr.decode()[:400]}")
    scores = proc.stdout.decode().split()
    if len(scores) != len(fens):
        raise RuntimeError(f"expected {len(fens)} scores, got {len(scores)}")
    if "ERROR" in scores:
        raise RuntimeError(f"engine reported ERROR for {scores.count('ERROR')} FENs")
    return [int(s) for s in scores]


def piece_count(fen):
    return sum(1 for c in fen.split()[0] if c.isalpha())


def mae(scores, labels, sel):
    pairs = [(s, l) for s, l, keep in zip(scores, labels, sel) if keep]
    if not pairs:
        return None, 0
    return sum(abs(s - l) for s, l in pairs) / len(pairs), len(pairs)


def main():
    tsv, mine_bin, ref_bin = sys.argv[1], sys.argv[2], sys.argv[3]
    fens, labels = [], []
    with open(tsv) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2:
                fens.append(parts[0])
                labels.append(int(parts[1]))
    print(f"tsv={tsv} n={len(fens)}")

    mine = batch_evals(mine_bin, fens)
    ref = batch_evals(ref_bin, fens)

    buckets = {
        "equal": [abs(l) < 100 for l in labels],
        "endgame": [piece_count(f) < 10 for f in fens],
        "decisive": [abs(l) >= 300 for l in labels],
    }
    full_sel = [True] * len(fens)
    print(f"{'bucket':10s} {'n':>7s} {'MAE mine':>10s} {'MAE ref':>10s} {'delta':>8s} {'delta%':>8s}")
    for name, sel in [("FULL", full_sel)] + list(buckets.items()):
        m_mine, n = mae(mine, labels, sel)
        m_ref, _ = mae(ref, labels, sel)
        if m_mine is None:
            continue
        d = m_mine - m_ref
        print(f"{name:10s} {n:7d} {m_mine:10.4f} {m_ref:10.4f} {d:+8.4f} {100 * d / m_ref:+7.3f}%")

    diffs = [(f, m, r, l) for f, m, r, l in zip(fens, mine, ref, labels) if m != r]
    flips = [(f, m, r, l) for f, m, r, l in diffs
             if (m > 0) != (r > 0) and m != 0 and r != 0]
    print(f"\npositions where mine != ref (recognizer fired): {len(diffs)}")
    print(f"sign flips (excluding zeros): {len(flips)}")
    for name, sel in buckets.items():
        k = sum(1 for f, *_ in diffs if sel[fens.index(f)])
        print(f"  fired in {name} bucket: {k}")
    if diffs:
        print("sample diffs (fen, mine, ref, label):")
        for f, m, r, l in diffs[:15]:
            print(f"  {f}  mine={m} ref={r} label={l}")
    if flips:
        print("SIGN FLIPS:")
        for f, m, r, l in flips[:15]:
            print(f"  {f}  mine={m} ref={r} label={l}")


if __name__ == "__main__":
    main()
