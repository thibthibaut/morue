#!/usr/bin/env python3
"""Ablation study for the E6-c recognizers — quantifies each recognizer
separately on the canonical 46,553-position dev set (public dev TSV only;
no sealed heldout access).

Variants (built by commenting out blocks in apply_endgame_recognizers,
one cargo build each, src/eval.rs restored from git after every build):
  none            - all recognizer blocks disabled (must equal reference)
  kqkp            - only the KQKP win bonus active
  kbnk            - only the KBNK corner scale active
  fortress        - only the ram-fence cap active
  kbnk+fortress   - KQKP block disabled
  all             - current committed binary (no patch)

Per variant: FULL + bucket MAE (equal |label|<100, endgame <10 pieces,
decisive |label|>=300), delta vs reference, fire count, sign flips,
per-recognizer fire attribution and MAE-delta sums, plus evals of the
pinned win-flip counterexample FENs.

Usage: python3 tools/ablation.py [--skip-build] [--variants none,kqkp,...]
"""

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV_TSV = "/tmp/sample_dev.tsv"
REF_BIN = "/Users/thibaut/ws/morue-main-ref/moruesec"
MINE_BIN = os.path.join(ROOT, "target/release/moruesec")
EVAL_RS = os.path.join(ROOT, "src/eval.rs")
CACHE = os.path.join(ROOT, "target/ablation")

BLOCKS = {
    "kqkp": """    if let Some(attacker) = kqkp_win_bonus_side(board, counts) {
        score = add_advantage(score, attacker, KQKP_WIN_BONUS);
    }
""",
    "kbnk": """    if let Some((attacker, distance)) = kbnk_corner_distance(board, counts) {
        score = scale_advantage(score, attacker, distance);
    }
""",
    "fortress": """    if let Some(advantaged) = fortress_blocked_side(board, counts) {
        score = cap_advantage(score, advantaged, FORTRESS_DRAW_CAP);
    }
""",
}

VARIANTS = {
    "none": ["kqkp", "kbnk", "fortress"],
    "kqkp": ["kbnk", "fortress"],
    "kbnk": ["kqkp", "fortress"],
    "fortress": ["kqkp", "kbnk"],
    "kbnk+fortress": ["kqkp"],
    "all": [],
}

COUNTEREXAMPLES = [
    ("KQKP win CE (mate-in-1 Qxa2#)", "8/8/8/8/8/1K6/p2Q4/k7 w - - 0 1"),
    ("KQKP draw pin (oracle D, must not fire)", "7K/8/8/8/8/1Q6/p7/k7 w - - 0 1"),
    ("KBNK win CE (wrong corner, d=7)", "8/8/8/3N4/3K4/1B6/8/k7 w - - 0 1"),
    ("KBNK correct corner (d=0, no scale)", "k7/8/8/3N4/3K4/1B6/8/8 w - - 0 1"),
    ("fortress sample (proven draw)", "4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w - - 0 1"),
    ("fortress gap CE (open file)", "7k/8/8/ppp5/PPPP4/8/8/K7 w - - 0 1"),
]


def batch_evals(engine, fens, timeout=900):
    p = subprocess.run([engine, "--eval"], input=("\n".join(fens) + "\n").encode(),
                       capture_output=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"{engine} exited {p.returncode}: {p.stderr.decode()[:300]}")
    scores = p.stdout.decode().split()
    assert len(scores) == len(fens), (len(scores), len(fens))
    assert "ERROR" not in scores
    return [int(s) for s in scores]


def piece_count(fen):
    return sum(1 for c in fen.split()[0] if c.isalpha())


def attribute(fen):
    """Which recognizer signature does this FEN match?"""
    board = fen.split()[0]
    pieces = {}
    for c in board:
        if c.isalpha():
            pieces[c] = pieces.get(c, 0) + 1
    total = sum(pieces.values())
    white = sum(v for k, v in pieces.items() if k.isupper())
    black = total - white
    has = lambda ch: pieces.get(ch, 0) > 0
    if total == 4:
        # KQKP: one side K+Q, other K+P
        for q, k, p in (("Q", "K", "p"), ("q", "k", "P")):
            if has(q) and has(k) and has(p) and pieces.get(q) == 1 and pieces.get(p) == 1:
                others = total - pieces.get(q, 0) - pieces.get(k, 0) - pieces.get(p, 0) - 1  # minus the other king
                if others == 0:
                    return "kqkp"
        # KBNK: one side K+B+N, other lone K
        for b, n, k in (("B", "N", "k"), ("b", "n", "K")):
            if has(b) and has(n) and has(k) and pieces.get(b) == 1 and pieces.get(n) == 1:
                return "kbnk"
    # fortress: kings + pawns only, unequal pawn counts
    non_pawn = {k: v for k, v in pieces.items() if k.lower() not in ("k", "p")}
    if not non_pawn and has("K") and has("k"):
        wp = pieces.get("P", 0)
        bp = pieces.get("p", 0)
        if wp != bp:
            return "fortress"
    return "other"


def mae(scores, labels, sel):
    pairs = [(s, l) for s, l, k in zip(scores, labels, sel) if k]
    if not pairs:
        return None, 0
    return sum(abs(s - l) for s, l in pairs) / len(pairs), len(pairs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--skip-build", action="store_true")
    args = ap.parse_args()
    os.makedirs(CACHE, exist_ok=True)

    fens, labels = [], []
    with open(DEV_TSV) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2:
                fens.append(parts[0])
                labels.append(int(parts[1]))
    print(f"dev positions: {len(fens)}", flush=True)

    # reference scores (cached)
    ref_cache = os.path.join(CACHE, "ref_scores.txt")
    if os.path.exists(ref_cache):
        ref = [int(x) for x in open(ref_cache).read().split()]
    else:
        ref = batch_evals(REF_BIN, fens)
        with open(ref_cache, "w") as f:
            f.write("\n".join(map(str, ref)))
    assert len(ref) == len(fens)

    buckets = {
        "equal": [abs(l) < 100 for l in labels],
        "endgame": [piece_count(f) < 10 for f in fens],
        "decisive": [abs(l) >= 300 for l in labels],
    }
    ce_fens = [f for _, f in COUNTEREXAMPLES]
    ref_ce = batch_evals(REF_BIN, ce_fens)

    with open(EVAL_RS) as f:
        pristine = f.read()
    for block in BLOCKS.values():
        assert block in pristine, "block not found in eval.rs"

    results = {}
    for variant in args.variants.split(","):
        disabled = VARIANTS[variant]
        if not args.skip_build or variant == "all":
            src = pristine
            for name in disabled:
                src = src.replace(BLOCKS[name], "".join(
                    "// ABLATION DISABLED\n// " + ln + "\n" for ln in BLOCKS[name].splitlines()))
            with open(EVAL_RS, "w") as f:
                f.write(src)
            r = subprocess.run(["cargo", "build", "--release"], cwd=ROOT,
                               capture_output=True, text=True)
            if r.returncode != 0:
                print(r.stderr[-2000:])
                sys.exit(2)
        mine = batch_evals(MINE_BIN, fens)
        mine_ce = batch_evals(MINE_BIN, ce_fens)
        # restore
        with open(EVAL_RS, "w") as f:
            f.write(pristine)

        fires = [(f, m, r, l) for f, m, r, l in zip(fens, mine, ref, labels) if m != r]
        flips = [(f, m, r) for f, m, r in zip(fens, mine, ref)
                 if m != r and (m > 0) != (r > 0) and m != 0 and r != 0]
        attr = {}
        for f, m, r, l in fires:
            a = attribute(f)
            d = attr.setdefault(a, {"n": 0, "mae_delta": 0})
            d["n"] += 1
            d["mae_delta"] += abs(m - l) - abs(r - l)
        row = {"fires": len(fires), "flips": len(flips), "attr": attr, "ce": mine_ce}
        full_sel = [True] * len(fens)
        for name, sel in [("FULL", full_sel)] + list(buckets.items()):
            m_mine, n = mae(mine, labels, sel)
            m_ref, _ = mae(ref, labels, sel)
            row[name] = (m_mine, m_ref, n)
        results[variant] = row
        print(f"[{variant}] fires={len(fires)} flips={len(flips)} "
              f"FULL {row['FULL'][0]:.4f} (ref {row['FULL'][1]:.4f})", flush=True)

    # restore + rebuild the committed binary
    with open(EVAL_RS, "w") as f:
        f.write(pristine)
    subprocess.run(["cargo", "build", "--release"], cwd=ROOT, capture_output=True)

    # ---- report ----
    print("\n=== ABLATION TABLE (canonical dev set, n=46553) ===")
    header = f"{'variant':14s} {'fires':>6s} {'flips':>6s} " + " ".join(
        f"{b:>22s}" for b in ("FULL", "equal", "endgame", "decisive"))
    print(header)
    for variant, row in results.items():
        cells = []
        for b in ("FULL", "equal", "endgame", "decisive"):
            m_mine, m_ref, n = row[b]
            d = m_mine - m_ref
            cells.append(f"{m_mine:8.4f} ({d:+.4f},{100*d/m_ref:+.3f}%)")
        print(f"{variant:14s} {row['fires']:6d} {row['flips']:6d} " + " ".join(f"{c:>22s}" for c in cells))
    print("\n=== per-recognizer attribution (fires, MAE-delta sum vs label) ===")
    for variant, row in results.items():
        parts = [f"{a}: n={d['n']} delta={d['mae_delta']:+d}cp" for a, d in sorted(row["attr"].items())]
        print(f"  {variant:14s} " + ("; ".join(parts) if parts else "(no fires)"))
    print("\n=== counterexample evals (mine per variant vs ref) ===")
    print(f"{'counterexample':42s} " + " ".join(f"{v:>14s}" for v in results) + f" {'ref':>6s}")
    for i, (desc, fen) in enumerate(COUNTEREXAMPLES):
        cells = " ".join(f"{results[v]['ce'][i]:14d}" for v in results)
        print(f"{desc:42s} {cells} {ref_ce[i]:6d}")


if __name__ == "__main__":
    main()
