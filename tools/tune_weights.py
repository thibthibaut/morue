#!/usr/bin/env python3
"""E6-b: Texel-style joint weight tuner for morue's static eval.

Coordinate-descent local search over the integer weights of EXISTING
eval terms (gene list pre-registered in BASELINE_E6.md / the E6-b
brief): material N/B/R/Q (pawn fixed at 100), BISHOP_PAIR_BONUS,
KING_TAPER_CAP, and the global PST_SCALE percent added in E6-b.

Mechanism (pre-registered): to score a candidate weight vector, patch
the gene constants in src/eval.rs, `cargo build --release`, run the
engine's `--eval` batch mode over the FIXED dev subsample
(tools/tune_subsample.tsv, 3000 positions, seed 42), and compute the
static MAE against the lichess cloud-eval cp labels (White-perspective,
same convention as the canonical static_mae_dev panel metric; validated
locally to reproduce the canonical 138.6 / 107.3 / 158.4 baselines
exactly).

Patching is marker+name based and verified: every gene is one
`const NAME: i32 = <literal>;` line between the `=== TUNABLE GENES ===`
markers in src/eval.rs; the tuner regex-matches BY CONSTANT NAME (never
by value), requires exactly one match inside the markers (re-checked
after every replacement), re-parses the patched file to confirm the
intended values, and always patches from the pristine original content
so repeated patching cannot drift. The original content is restored
(and rebuilt) on every exit path; a backup copy is also written to a
temp file whose path is printed at start.

Subcommands (paths resolve against the repo root):
  genes                         print the gene values currently in eval.rs
  mae --tsv FILE [--engine BIN] batch-eval a fen\tcp TSV with the current
                                binary; print full + bucket MAEs
  tune [--tsv SUBSAMPLE]        the pre-registered coordinate descent:
                                2 passes x steps [16,8,4,2,1] x 7 genes x
                                2 directions; logs every candidate to
                                tools/tune_log.tsv and the result to
                                tools/tune_result.json
  apply --set NAME=VALUE [...]  patch eval.rs with an explicit vector,
                                rebuild, leave it applied (the e6-b diff)

Only the Python stdlib is used. Invoke with the project convention:
  ~/.local/bin/uv run --with python-chess tools/tune_weights.py tune
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_RS = ROOT / "src" / "eval.rs"
ENGINE = ROOT / "target" / "release" / "moruesec"
LOG_TSV = ROOT / "tools" / "tune_log.tsv"
RESULT_JSON = ROOT / "tools" / "tune_result.json"

GENE_MARKER_START = "// === TUNABLE GENES"
GENE_MARKER_END = "// === END TUNABLE GENES"

# Pre-registered gene list, in descent order. Bounds are safety rails
# against degenerate vectors (negative material; a zero taper cap would
# divide by zero in tapered_king_value; a non-positive PST scale would
# flip table signs), not expectations: the step schedule can move any
# gene by at most sum(steps) * passes = 62 units from its start.
# (name, min, max, unit)
GENES = [
    ("KNIGHT_VALUE", 100, 1500, "cp"),
    ("BISHOP_VALUE", 100, 1500, "cp"),
    ("ROOK_VALUE", 100, 1500, "cp"),
    ("QUEEN_VALUE", 100, 1500, "cp"),
    ("BISHOP_PAIR_BONUS", 0, 200, "cp"),
    ("KING_TAPER_CAP", 200, 6400, "cp"),
    ("PST_SCALE", 50, 150, "percent"),
]
GENE_NAMES = [g[0] for g in GENES]
GENE_BOUNDS = {g[0]: (g[1], g[2]) for g in GENES}

DEFAULT_STEPS = [16, 8, 4, 2, 1]
DEFAULT_PASSES = 2

LOG_HEADER = ("seq\twall_s\tkind\tpass\tstep\tgene\tdir\tvector\tmae"
              "\tdelta_vs_best\taccepted\tbuild_s\teval_s\tcache_hit\tnote")


# ---------------------------------------------------------------------------
# eval.rs patching
# ---------------------------------------------------------------------------

def gene_regex(name):
    # One `const NAME: i32 = <literal>;` line; the literal may carry
    # underscores (repo convention / clippy unreadable_literal).
    return re.compile(rf"(const {name}: i32 = )(-?[0-9][0-9_]*)(;)")


def fmt_literal(value):
    """Format an integer the way the repo writes literals: underscores
    every three digits from the right for |v| >= 1000 (2_400, 20_000)."""
    sign = "-" if value < 0 else ""
    digits = str(abs(value))
    if len(digits) <= 3:
        return sign + digits
    groups = []
    while digits:
        groups.append(digits[-3:])
        digits = digits[:-3]
    return sign + "_".join(reversed(groups))


def check_markers(content):
    start = content.find(GENE_MARKER_START)
    end = content.find(GENE_MARKER_END)
    if start < 0 or end < 0 or end <= start:
        raise RuntimeError("TUNABLE GENES markers missing or misordered in eval.rs")
    return start, end


def parse_genes(content):
    """Read the current gene vector from eval.rs content."""
    vector = {}
    for name in GENE_NAMES:
        matches = gene_regex(name).findall(content)
        if len(matches) != 1:
            raise RuntimeError(
                f"gene {name}: expected exactly 1 `const {name}: i32 = ...;` "
                f"line in eval.rs, found {len(matches)}")
        vector[name] = int(matches[0][1].replace("_", ""))
    return vector


def patch_eval_rs(content, vector):
    """Return eval.rs content with every gene literal replaced by the
    vector's value. Patches by constant name, verifies exactly one match
    per gene inside the markers (markers re-located after each edit,
    since literal lengths change), and re-parses to confirm."""
    out = content
    for name in GENE_NAMES:
        value = vector[name]
        lo, hi = GENE_BOUNDS[name]
        if not (lo <= value <= hi):
            raise RuntimeError(f"gene {name}={value} outside safety bounds [{lo}, {hi}]")
        start, end = check_markers(out)
        matches = list(gene_regex(name).finditer(out))
        if len(matches) != 1:
            raise RuntimeError(f"gene {name}: expected 1 match, found {len(matches)}")
        m = matches[0]
        if not (start < m.start() < end):
            raise RuntimeError(f"gene {name}: match outside the TUNABLE GENES markers")
        out = out[:m.start(2)] + fmt_literal(value) + out[m.end(2):]
    # Re-parse the patched content: the values on disk must equal the
    # intended vector exactly (catches any regex/formatting mistake).
    reparsed = parse_genes(out)
    if reparsed != {k: vector[k] for k in GENE_NAMES}:
        raise RuntimeError(f"patch verification failed: {reparsed} != {vector}")
    return out


# ---------------------------------------------------------------------------
# Engine interaction
# ---------------------------------------------------------------------------

def load_tsv(path):
    rows = []
    with open(path) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2:
                rows.append((parts[0], int(parts[1])))
    if not rows:
        raise RuntimeError(f"no fen\\tcp rows in {path}")
    return rows


def batch_eval(engine, fens):
    """One `engine --eval` process over all FENs; one cp score per line."""
    proc = subprocess.run(
        [str(engine), "--eval"],
        input=("\n".join(fens) + "\n").encode(),
        capture_output=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"engine exited {proc.returncode}: {proc.stderr.decode()[:400]}")
    scores = proc.stdout.decode().split()
    if len(scores) != len(fens):
        raise RuntimeError(f"expected {len(fens)} scores, got {len(scores)}")
    if "ERROR" in scores:
        raise RuntimeError(f"engine reported ERROR for {scores.count('ERROR')} FENs")
    return [int(s) for s in scores]


def piece_count(fen):
    return sum(1 for c in fen.split()[0] if c.isalpha())


def mae_full(scores, labels):
    return sum(abs(s - l) for s, l in zip(scores, labels)) / len(scores)


def mae_buckets(fens, scores, labels):
    """Canonical panel buckets (METRICS.md / E1 table): equal |label|<100,
    endgame <10 pieces, decisive |label|>=300. Returns {name: (mae, n)}."""
    out = {}
    for name, pred in (
        ("equal", lambda l, fen: abs(l) < 100),
        ("endgame", lambda l, fen: piece_count(fen) < 10),
        ("decisive", lambda l, fen: abs(l) >= 300),
    ):
        sel = [(s, l) for fen, s, l in zip(fens, scores, labels) if pred(l, fen)]
        if sel:
            out[name] = (sum(abs(s - l) for s, l in sel) / len(sel), len(sel))
    return out


def build_release():
    t0 = time.time()
    proc = subprocess.run(
        ["cargo", "build", "--release"], cwd=ROOT, capture_output=True, timeout=600)
    dt = time.time() - t0
    if proc.returncode != 0:
        raise RuntimeError("cargo build --release failed:\n" + proc.stderr.decode()[-800:])
    return dt


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

def cmd_genes(_args):
    vector = parse_genes(EVAL_RS.read_text())
    for name in GENE_NAMES:
        print(f"{name} = {vector[name]}")
    return 0


def cmd_mae(args):
    rows = load_tsv(args.tsv)
    fens = [fen for fen, _ in rows]
    labels = [label for _, label in rows]
    engine = Path(args.engine) if args.engine else ENGINE
    scores = batch_eval(engine, fens)
    print(f"tsv={args.tsv} n={len(rows)} engine={engine}")
    print(f"FULL     MAE {mae_full(scores, labels):.4f}")
    for name, (m, k) in mae_buckets(fens, scores, labels).items():
        print(f"{name:8s} MAE {m:.4f}  n={k}")
    return 0


class Tuner:
    def __init__(self, args):
        self.args = args
        self.t0 = time.time()
        self.original_content = EVAL_RS.read_text()
        check_markers(self.original_content)
        self.start_vector = parse_genes(self.original_content)
        rows = load_tsv(args.tsv)
        self.fens = [fen for fen, _ in rows]
        self.labels = [label for _, label in rows]
        self.cache = {}
        self.seq = 0
        self.best_vector = dict(self.start_vector)
        self.best_mae = None
        # Safety backup outside the repo, in case the process is killed.
        fd, self.backup_path = tempfile.mkstemp(prefix="morue-e6b-eval-rs-", suffix=".rs")
        with open(fd, "w") as f:
            f.write(self.original_content)
        print(f"backup of original eval.rs: {self.backup_path}", flush=True)
        self.log_handle = open(LOG_TSV, "w")
        self.log_handle.write(LOG_HEADER + "\n")

    def log(self, kind, pass_, step, gene, direction, vector, mae, accepted,
            build_s=0.0, eval_s=0.0, cache_hit=False, note=""):
        self.seq += 1
        delta = ""
        if mae is not None and self.best_mae is not None:
            delta = f"{mae - self.best_mae:+.4f}"
        row = [
            str(self.seq), f"{time.time() - self.t0:.1f}", kind, str(pass_),
            str(step), gene, direction, json.dumps(vector, sort_keys=True),
            "" if mae is None else f"{mae:.4f}", delta,
            "1" if accepted else "0",
            f"{build_s:.2f}" if build_s else "", f"{eval_s:.2f}" if eval_s else "",
            "1" if cache_hit else "0", note,
        ]
        self.log_handle.write("\t".join(row) + "\n")
        self.log_handle.flush()

    def evaluate(self, vector, pass_, step, gene, direction, note=""):
        """Patch -> build -> batch-eval -> MAE. Memoized per vector.
        Logs one CAND row; returns the MAE (inf on build/eval failure)."""
        key = tuple(vector[name] for name in GENE_NAMES)
        if key in self.cache:
            mae = self.cache[key]
            self.log("CAND", pass_, step, gene, direction, vector, mae, False,
                     cache_hit=True, note=(note + " cache-hit").strip())
            return mae
        content = patch_eval_rs(self.original_content, vector)
        if content != EVAL_RS.read_text():
            EVAL_RS.write_text(content)
        try:
            build_s = build_release()
        except RuntimeError as e:
            self.log("CAND", pass_, step, gene, direction, vector, None, False,
                     note="BUILD-FAIL " + str(e)[:120])
            print(f"  BUILD FAIL {gene} {direction} step{step}: {e}", flush=True)
            return float("inf")
        t0 = time.time()
        try:
            scores = batch_eval(ENGINE, self.fens)
        except RuntimeError as e:
            self.log("CAND", pass_, step, gene, direction, vector, None, False,
                     build_s=build_s, note="EVAL-FAIL " + str(e)[:120])
            print(f"  EVAL FAIL: {e}", flush=True)
            return float("inf")
        eval_s = time.time() - t0
        mae = mae_full(scores, self.labels)
        self.cache[key] = mae
        self.log("CAND", pass_, step, gene, direction, vector, mae, False,
                 build_s=build_s, eval_s=eval_s, note=note)
        return mae

    def restore(self):
        """Put the original eval.rs back and rebuild, so the worktree is
        never left holding a mid-tuning candidate."""
        if EVAL_RS.read_text() != self.original_content:
            EVAL_RS.write_text(self.original_content)
            try:
                build_release()
            except RuntimeError as e:
                print(f"WARNING: restore build failed: {e}", flush=True)

    def run(self):
        steps = self.args.steps
        passes = self.args.passes
        print(f"start vector: {json.dumps(self.start_vector, sort_keys=True)}", flush=True)
        print(f"subsample: {self.args.tsv} n={len(self.labels)} "
              f"steps={steps} passes={passes}", flush=True)

        base = self.evaluate(self.start_vector, 0, 0, "BASELINE", "", "baseline")
        self.best_mae = base
        self.log("BASE", 0, 0, "BASELINE", "", self.start_vector, base, True,
                 note="start vector accepted by definition")
        print(f"baseline subsample MAE: {base:.4f}", flush=True)

        current = dict(self.start_vector)
        for p in range(1, passes + 1):
            for step in steps:
                for name in GENE_NAMES:
                    lo, hi = GENE_BOUNDS[name]
                    cands = []
                    for d in (+1, -1):
                        value = max(lo, min(hi, current[name] + d * step))
                        if value == current[name]:
                            self.log("CAND", p, step, name, f"{d:+d}", current, None,
                                     False, note="skip (at bound)")
                            continue
                        vec = dict(current)
                        vec[name] = value
                        m = self.evaluate(vec, p, step, name, f"{d:+d}")
                        cands.append((m, d, vec))
                    if not cands:
                        continue
                    m, d, vec = min(cands, key=lambda t: t[0])
                    if m < self.best_mae - 1e-12:
                        current = vec
                        self.best_mae = m
                        self.best_vector = dict(vec)
                        self.log("DECIDE", p, step, name, f"{d:+d}", vec, m, True,
                                 note="ACCEPT")
                        print(f"  pass{p} step{step:>2} {name} {d:+d}{step} -> "
                              f"{vec[name]:>6}  MAE {m:.4f}  ACCEPT", flush=True)
                    else:
                        self.log("DECIDE", p, step, name, f"{d:+d}", vec, m, False,
                                 note="reject")
                        print(f"  pass{p} step{step:>2} {name}: best cand {m:.4f} "
                              f"vs {self.best_mae:.4f}  reject", flush=True)

        # Optional verification slices (never tuned on): patch the best
        # vector, build once, batch-eval each TSV.
        verify = {}
        if self.args.verify_tsv:
            EVAL_RS.write_text(patch_eval_rs(self.original_content, self.best_vector))
            build_release()
            for tsv in self.args.verify_tsv:
                rows = load_tsv(tsv)
                fens = [fen for fen, _ in rows]
                labels = [label for _, label in rows]
                scores = batch_eval(ENGINE, fens)
                buckets = mae_buckets(fens, scores, labels)
                verify[tsv] = {
                    "n": len(rows),
                    "mae": mae_full(scores, labels),
                    "buckets": {k: {"mae": v[0], "n": v[1]} for k, v in buckets.items()},
                }
                print(f"verify {tsv}: n={len(rows)} MAE {verify[tsv]['mae']:.4f} "
                      + json.dumps({k: round(v[0], 3) for k, v in buckets.items()}),
                      flush=True)

        result = {
            "experiment": "E6-b Texel-style joint weight tuner",
            "tsv": str(self.args.tsv),
            "n_tune": len(self.labels),
            "steps": steps,
            "passes": passes,
            "start_vector": self.start_vector,
            "start_mae": base,
            "best_vector": self.best_vector,
            "best_mae": self.best_mae,
            "candidates_evaluated": len(self.cache),
            "verify": verify,
            "backup_path": self.backup_path,
            "wall_s": time.time() - self.t0,
        }
        RESULT_JSON.write_text(json.dumps(result, indent=2) + "\n")
        print(f"\nbest vector: {json.dumps(self.best_vector, sort_keys=True)}", flush=True)
        print(f"best subsample MAE: {self.best_mae:.4f} "
              f"(start {base:.4f}, {100.0 * (self.best_mae - base) / base:+.2f}%)",
              flush=True)
        print(f"wrote {RESULT_JSON} and {LOG_TSV}", flush=True)
        return 0


def cmd_tune(args):
    tuner = Tuner(args)
    try:
        return tuner.run()
    finally:
        tuner.log_handle.close()
        tuner.restore()
        print("restored original eval.rs (rebuilt)", flush=True)


def cmd_apply(args):
    content = EVAL_RS.read_text()
    vector = parse_genes(content)
    for pair in args.set:
        name, _, value = pair.partition("=")
        if name not in GENE_BOUNDS:
            raise SystemExit(f"unknown gene {name!r}; genes: {GENE_NAMES}")
        vector[name] = int(value)
    EVAL_RS.write_text(patch_eval_rs(content, vector))
    build_s = build_release()
    print(f"applied {json.dumps(vector, sort_keys=True)} (build {build_s:.1f}s)")
    for tsv in args.check_tsv:
        rows = load_tsv(tsv)
        fens = [fen for fen, _ in rows]
        labels = [label for _, label in rows]
        scores = batch_eval(ENGINE, fens)
        buckets = mae_buckets(fens, scores, labels)
        print(f"{tsv}: n={len(rows)} FULL MAE {mae_full(scores, labels):.4f} "
              + " ".join(f"{k}={v[0]:.3f}(n={v[1]})" for k, v in buckets.items()))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("genes", help="print current gene values in eval.rs")

    p = sub.add_parser("mae", help="batch-eval a fen\\tcp TSV with the current binary")
    p.add_argument("--tsv", required=True)
    p.add_argument("--engine", default=None)

    p = sub.add_parser("tune", help="pre-registered coordinate descent")
    p.add_argument("--tsv", default=str(ROOT / "tools" / "tune_subsample.tsv"))
    p.add_argument("--steps", default=",".join(map(str, DEFAULT_STEPS)),
                   help="comma-separated step sizes (default 16,8,4,2,1)")
    p.add_argument("--passes", type=int, default=DEFAULT_PASSES)
    p.add_argument("--verify-tsv", action="append", default=[],
                   help="extra TSV to score with the best vector after tuning "
                        "(never tuned on); repeatable")

    p = sub.add_parser("apply", help="patch eval.rs with an explicit vector and rebuild")
    p.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    p.add_argument("--check-tsv", action="append", default=[])

    args = ap.parse_args()
    if args.cmd == "tune":
        args.steps = [int(s) for s in args.steps.split(",") if s]
        return cmd_tune(args)
    if args.cmd == "genes":
        return cmd_genes(args)
    if args.cmd == "mae":
        return cmd_mae(args)
    if args.cmd == "apply":
        return cmd_apply(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
