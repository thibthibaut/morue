#!/usr/bin/env python3
"""E6-b3 gene-ablation driver (dev / local-heldout data only — never the
sealed heldout).

Builds each ablation variant by patching the gene constants in src/eval.rs
(via tools/tune_weights.py apply), saves the binary to /tmp/e6b3_bin/<name>,
and measures static MAE on the dev slices with two independent scorers:

  - tools/tune_weights.py mae   (4-decimal FULL + canonical
                                 equal/endgame/decisive buckets)
  - tools/static_mae.py         (MAE + Spearman rho + sign agreement)

Slices (all derived from /tmp/sample_dev.tsv, sha256 beeb97c7…):
  DEV  = /tmp/sample_dev.tsv                                 (46,553)
  HELD = branch e6-b tools/tune_heldout_local.tsv            (2,000, seed 43)
  SUB  = branch e6-b tools/tune_subsample.tsv                (3,000, seed 42)

Variants ablate the components tuned in the E6-b run (V0 endpoint values):
PAIR = BISHOP_PAIR_BONUS 40->29; PST = PST_SCALE 100->50;
MAT  = material N/B/R/Q 320/330/500/900 -> 274/268/438/838;
CAP  = KING_TAPER_CAP 2400->2406 (noise-level movement, included for
completeness). Rows: base, each component alone, pairwise combinations, and
ALL (= the V0 protocol endpoint).

Output: tools/ablation_matrix.tsv (one row per variant) + stdout table.
After the loop the base genes are re-applied and rebuilt, and the test
suite is re-run to confirm the worktree is left clean.

Usage (from the repo root):  python3 tools/run_ablation.py
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = Path("/tmp/e6b3_bin")
DEV = "/tmp/sample_dev.tsv"
HELD = "/Users/thibaut/ws/morue-e6b/tools/tune_heldout_local.tsv"
SUB = "/Users/thibaut/ws/morue-e6b/tools/tune_subsample.tsv"
REF = "/Users/thibaut/ws/morue-main-ref/moruesec"
OUT = ROOT / "tools" / "ablation_matrix.tsv"

BASE = {
    "KNIGHT_VALUE": 320, "BISHOP_VALUE": 330, "ROOK_VALUE": 500,
    "QUEEN_VALUE": 900, "BISHOP_PAIR_BONUS": 40, "KING_TAPER_CAP": 2400,
    "PST_SCALE": 100,
}
MAT = {"KNIGHT_VALUE": 274, "BISHOP_VALUE": 268, "ROOK_VALUE": 438, "QUEEN_VALUE": 838}
PAIR = {"BISHOP_PAIR_BONUS": 29}
PST = {"PST_SCALE": 50}
CAP = {"KING_TAPER_CAP": 2406}


def merge(*dicts):
    v = dict(BASE)
    for d in dicts:
        v.update(d)
    return v


VARIANTS = [
    ("base", merge()),
    ("PAIR", merge(PAIR)),
    ("PST", merge(PST)),
    ("MAT", merge(MAT)),
    ("CAP", merge(CAP)),
    ("PAIR_PST", merge(PAIR, PST)),          # = V2b (branch e6-b)
    ("PAIR_MAT", merge(PAIR, MAT)),
    ("PST_MAT", merge(PST, MAT)),
    ("ALL", merge(PAIR, PST, MAT, CAP)),     # = V0 protocol endpoint
]

COLUMNS = [
    "variant", "genes",
    "dev_full", "dev_equal", "dev_endgame", "dev_decisive",
    "dev_spearman", "dev_sign", "dev_full_static",
    "held_full", "held_equal", "held_endgame", "held_decisive",
    "held_spearman", "held_sign", "held_full_static",
    "sub_full", "sub_equal", "sub_endgame", "sub_decisive",
]


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, **kw)


def parse_mae(out):
    """Parse tools/tune_weights.py mae output."""
    g = lambda pat: float(re.search(pat, out).group(1))
    return {
        "full": g(r"FULL\s+MAE ([\d.]+)"),
        "equal": g(r"equal\s+MAE ([\d.]+)"),
        "endgame": g(r"endgame\s+MAE ([\d.]+)"),
        "decisive": g(r"decisive\s+MAE ([\d.]+)"),
    }


def parse_static(out):
    """Parse tools/static_mae.py output."""
    g = lambda pat: float(re.search(pat, out).group(1))
    return {
        "mae": g(r"MAE: ([\d.]+) cp"),
        "spearman": g(r"Spearman rho: ([\d.]+)"),
        "sign": g(r"sign agreement \(\|label\|>=100, n=\d+\): ([\d.]+)"),
    }


def measure(binary):
    row = {}
    for tag, tsv in (("dev", DEV), ("held", HELD), ("sub", SUB)):
        p = run(["python3", "tools/tune_weights.py", "mae", "--tsv", tsv,
                 "--engine", str(binary)])
        if p.returncode != 0:
            raise RuntimeError(f"mae failed on {tsv}: {p.stderr[-300:]}")
        m = parse_mae(p.stdout)
        for k, v in m.items():
            row[f"{tag}_{k}"] = v
    for tag, tsv in (("dev", DEV), ("held", HELD)):
        p = run(["python3", "tools/static_mae.py", "--engine", str(binary),
                 "--tsv", tsv, "--jobs", "6"])
        if p.returncode != 0:
            raise RuntimeError(f"static_mae failed on {tsv}: {p.stderr[-300:]}")
        s = parse_static(p.stdout)
        row[f"{tag}_spearman"] = s["spearman"]
        row[f"{tag}_sign"] = s["sign"]
        row[f"{tag}_full_static"] = s["mae"]  # 1-decimal cross-check column
    return row


def apply_variant(genes):
    cmd = ["python3", "tools/tune_weights.py", "apply"]
    for k, v in genes.items():
        cmd += ["--set", f"{k}={v}"]
    p = run(cmd)
    if p.returncode != 0:
        raise RuntimeError(f"apply failed: {p.stderr[-300:]}")


def main():
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    # Reference row measured with the same tools in the same session.
    print("measuring REF (reference binary) ...", flush=True)
    row = {"variant": "REF", "genes": json.dumps({})}
    row.update(measure(REF))
    rows.append(row)
    print(f"  REF dev_full={row['dev_full']:.4f} spearman={row['dev_spearman']:.3f}", flush=True)

    for name, genes in VARIANTS:
        print(f"variant {name}: applying {json.dumps(genes, sort_keys=True)}", flush=True)
        apply_variant(genes)
        binary = BIN_DIR / f"{name}_moruesec"
        shutil.copy(ROOT / "target" / "release" / "moruesec", binary)
        row = {"variant": name, "genes": json.dumps(genes, sort_keys=True)}
        row.update(measure(binary))
        rows.append(row)
        print(f"  {name}: dev_full={row['dev_full']:.4f} "
              f"dev_dec={row['dev_decisive']:.4f} spearman={row['dev_spearman']:.3f} "
              f"held_full={row['held_full']:.4f}", flush=True)

    # Restore base genes and rebuild; verify the suite is green again.
    print("restoring base genes ...", flush=True)
    apply_variant(BASE)
    p = run(["cargo", "test", "--release"])
    ok = p.returncode == 0 and "0 failed" in p.stdout
    print(f"post-ablation cargo test --release green: {ok}", flush=True)

    with open(OUT, "w") as f:
        f.write("\t".join(COLUMNS) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")) for c in COLUMNS) + "\n")
    print(f"wrote {OUT}", flush=True)

    # stdout summary table
    hdr = ["variant", "dev_full", "dev_eq", "dev_end", "dev_dec", "dev_rho",
           "held_full", "held_dec", "held_rho", "sub_full"]
    print("\t".join(hdr))
    for r in rows:
        print("\t".join([
            r["variant"], f"{r['dev_full']:.4f}", f"{r['dev_equal']:.4f}",
            f"{r['dev_endgame']:.4f}", f"{r['dev_decisive']:.4f}",
            f"{r['dev_spearman']:.3f}", f"{r['held_full']:.4f}",
            f"{r['held_decisive']:.4f}", f"{r['held_spearman']:.3f}",
            f"{r['sub_full']:.4f}",
        ]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
