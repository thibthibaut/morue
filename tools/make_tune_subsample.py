#!/usr/bin/env python3
"""Generate the FIXED E6-b tuning subsample and the local held-out slice.

Pre-registered protocol (E6-b brief): tune on 3000 positions drawn from
the dev sample with seed 42, fixed BEFORE tuning; never tune on the
local held-out slice (2000 positions, seed 43, drawn from the
complement so the two slices are disjoint by construction).

Usage (from the repo root):
  ~/.local/bin/uv run --with python-chess tools/make_tune_subsample.py \
      --src /tmp/sample_dev.tsv

Outputs (paths relative to the repo root, overridable):
  tools/tune_subsample.tsv      3000 lines, fen\tcp, seed 42
  tools/tune_heldout_local.tsv  2000 lines, fen\tcp, seed 43, disjoint

Sampling is `random.Random(seed).sample(range(n), k)` over line indices,
sorted back into file order, so the run is exactly reproducible from the
source TSV. Both output files are printed with their sha256 so the log
can pin them.
"""

import argparse
import hashlib
import random


def load_rows(path):
    rows = []
    with open(path) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2:
                rows.append((parts[0], parts[1]))
    return rows


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", default="/tmp/sample_dev.tsv")
    ap.add_argument("--out-tune", default="tools/tune_subsample.tsv")
    ap.add_argument("--out-heldout", default="tools/tune_heldout_local.tsv")
    ap.add_argument("--tune-n", type=int, default=3000)
    ap.add_argument("--heldout-n", type=int, default=2000)
    ap.add_argument("--tune-seed", type=int, default=42)
    ap.add_argument("--heldout-seed", type=int, default=43)
    args = ap.parse_args()

    rows = load_rows(args.src)
    n = len(rows)
    print(f"source: {args.src}  rows={n}")

    tune_idx = sorted(random.Random(args.tune_seed).sample(range(n), args.tune_n))
    tune_set = set(tune_idx)
    rest = [i for i in range(n) if i not in tune_set]
    heldout_idx = sorted(random.Random(args.heldout_seed).sample(rest, args.heldout_n))
    assert not (set(heldout_idx) & tune_set), "slices must be disjoint"

    for path, idx in ((args.out_tune, tune_idx), (args.out_heldout, heldout_idx)):
        with open(path, "w") as f:
            for i in idx:
                f.write(f"{rows[i][0]}\t{rows[i][1]}\n")
        print(f"wrote {path}: n={len(idx)} sha256={sha256_file(path)}")

    # Pin the exact index lists too, so a re-run can be diffed index-by-index.
    print("tune idx sha256:    " + hashlib.sha256(
        ",".join(map(str, tune_idx)).encode()).hexdigest())
    print("heldout idx sha256: " + hashlib.sha256(
        ",".join(map(str, heldout_idx)).encode()).hexdigest())


if __name__ == "__main__":
    main()
