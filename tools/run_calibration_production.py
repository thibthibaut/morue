#!/usr/bin/env python3
"""Fail-closed production wrapper for the paired-SE calibration (morue HL paper).

Runs the exact pre-registered calibration pipeline end to end and emits a
wrapper provenance JSON ONLY on complete success.  Any failure emits no
calibration JSON and no provenance JSON (exit 2, clean stderr message, no
traceback).

Pipeline (sequential, fail-closed at every step):
  1. Input gate.  Production mode (default) allows NO overrides: the public
     dev TSV must be the master-approved path with the master-approved
     SHA-256 and row count (constants below).  Sealed/holdout paths are
     refused in every mode for the dev TSV AND for --out-calibration-json,
     --out-provenance-json and --work-root.  Synthetic mode must be
     requested explicitly (--synthetic) and only accepts temp-directory
     fixtures.  git/cargo/rustc are resolved on PATH (shutil.which; the
     production invocation must set PATH to include ~/.cargo/bin) and are
     recorded as absolute resolved path + binary file SHA-256 + the PATH
     used; resolution failure aborts (fail closed).
  2. For each exact ref (label -> commit): verify the commit, create a FRESH
     disposable detached worktree, verify HEAD and a clean source tree, record
     the tracked-source SHA, then run `cargo generate-lockfile --offline`
     (the pinned refs carry no tracked Cargo.lock and ignore it via .gitignore;
     no tracked-source changes are allowed — the generated Cargo.lock may be
     ignored (empty status) or untracked (`?? Cargo.lock`)).
     ALL generated lockfiles are preflighted byte-identical BEFORE any build;
     on mismatch the run aborts before building.  Then build sequentially
     with `cargo build --release --locked -j1` into fresh clean target dirs.
     rustc/cargo versions, tracked-source SHA, generated-lockfile SHA
     (recorded separately), build-command SHA, build-log SHA and the
     resulting binary SHA-256 are recorded.
  3. Invoke tools/paired_se_calibrate.py with DEFAULTS ONLY (no margin/SD0/
     legacy/target overrides), --jobs 1 or 2, require exit 0, hash the output
     JSON, and cross-check the output bindings (dev SHA/count, commits,
     binary SHA-256s, scorer SHA, default constants) against this run.
  4. Emit the calibration JSON and the wrapper provenance JSON (binding
     label -> commit -> binary SHA -> calibration JSON SHA -> tool/build/
     input hashes) as ONE transaction: both are staged as temp files and
     atomically renamed (os.replace); on any failure every file this run
     created is removed, so complete success alone leaves the bound pair.
     Existing outputs are refused (never overwritten).

Synthetic mode (--synthetic) exists for tests only: temp fixtures plus fake
git/cargo/rustc/core-tool binaries via flags.  The test suite never touches
real cargo, real engines, real data, or sealed files.

Usage (production; only after master review grants the CPU token):
  python3 tools/run_calibration_production.py --jobs 1
Usage (synthetic tests):
  python3 tools/run_calibration_production.py --synthetic --dev-tsv /tmp/x.tsv ...
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid
from datetime import datetime, timezone
from pathlib import Path

TOOL_NAME = "run_calibration_production"
TOOL_VERSION = "1.0.0"
SCHEMA_VERSION = 1
RECORD_TYPE = "calibration-production-wrapper-provenance"

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import paired_se_calibrate as core  # noqa: E402  (constants only; main() is guarded)

CORE_TOOL_PATH = Path(core.__file__).resolve()
EXPECTED_CORE_SCHEMA = core.SCHEMA_VERSION
EXPECTED_CORE_RECORD_TYPE = core.RECORD_TYPE

# ---- Master-approved production input gate (fixed constants; NO overrides). ----
APPROVED_DEV_TSV = "~/data/sample_dev.tsv"
APPROVED_DEV_SHA256 = "beeb97c70cfb9da93073ed682572edd2855889b7bd12089f3c6b9e3af2108fc6"
APPROVED_DEV_COUNT = 46553
SEALED_PATH_TOKENS = ("sealed", "holdout", "heldout")
KNOWN_SEALED_PATHS = (
    "~/data/sample_heldout.tsv",
    "~/data/fresh_holdout_232k.tsv",
    "~/data/fresh_holdout_232k.tsv.sha256",
    "~/data/fresh_holdout_232k.tsv.meta.json",
)

# Exact pre-registered refs (label -> source commit).  "main" is the reference
# engine; the other four are the exact candidates.  Fixed in production mode.
DEFAULT_REFS = [
    ("main", "4546630650250e623580f37bdec180ea28e5d9f0"),
    ("e2c", "343f87ebde6788e593223e70b0df5280122b244e"),
    ("e6b2", "ef6efc91d086c74340bffab02767f74f225480f4"),
    ("T2", "df106eed935491bcf228f34ca52c57816257827a"),
    ("combo", "71b313754bc4ce521f82a354843a5450a76e93e2"),
]
REFERENCE_LABEL = "main"
COMMIT_RE = re.compile(r"^[0-9a-fA-F]{40}$")

BUILD_ARGS = ["build", "--release", "--locked", "-j1"]  # + --target-dir <fresh dir>
GENLOCK_ARGS = ["generate-lockfile", "--offline"]
SOURCE_SHA_DEFINITION = (
    "tracked-source sha256 over the concatenation, sorted by relative path, of "
    "lines '<relpath> <file-sha256>\\n' for every file under the CLEAN worktree "
    "BEFORE lockfile generation, excluding '.git' and any directory whose name "
    "starts with 'target' (the generated Cargo.lock is hashed separately as "
    "generated_lockfile_sha256)"
)
BUILD_COMMAND_SHA_DEFINITION = "sha256 of json.dumps(argv) with default separators"


class WrapperError(RuntimeError):
    """Fatal wrapper error; message is safe (paths, counts, labels only)."""


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def run_argv(argv, cwd=None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([str(a) for a in argv], cwd=cwd, capture_output=True, text=True)
    except OSError as exc:
        raise WrapperError(f"failed to execute {argv[0]}: {exc}")


def resolve(p) -> str:
    return os.path.realpath(os.path.expanduser(str(p)))


def check_sealed_path(resolved: str) -> None:
    low = resolved.lower()
    if any(tok in low for tok in SEALED_PATH_TOKENS):
        raise WrapperError(f"sealed/holdout path refused: {resolved}")
    for known in KNOWN_SEALED_PATHS:
        if resolved == resolve(known):
            raise WrapperError(f"sealed/holdout path refused: {resolved}")


def count_data_rows(path) -> int:
    n = 0
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.strip():
                n += 1
    return n


# ---------------------------------------------------------------------------
# Input gate
# ---------------------------------------------------------------------------


def gate_input(args) -> dict:
    synthetic = bool(args.synthetic)
    mode = "synthetic" if synthetic else "production"
    if not synthetic:
        refused = []
        for flag, value in (
            ("--dev-tsv", args.dev_tsv),
            ("--expect-dev-sha256", args.expect_dev_sha256),
            ("--expect-dev-count", args.expect_dev_count),
            ("--repo", args.repo),
            ("--git-bin", args.git_bin),
            ("--cargo-bin", args.cargo_bin),
            ("--rustc-bin", args.rustc_bin),
            ("--core-tool", args.core_tool),
            ("--work-root", args.work_root),
        ):
            if value is not None:
                refused.append(flag)
        if args.ref:
            refused.append("--ref")
        if refused:
            raise WrapperError("production overrides refused: " + ", ".join(refused))
        dev_path = resolve(APPROVED_DEV_TSV)
        expected_sha, expected_count = APPROVED_DEV_SHA256, APPROVED_DEV_COUNT
    else:
        if args.dev_tsv is None:
            raise WrapperError("synthetic mode requires --dev-tsv pointing at a temp fixture")
        dev_path = resolve(args.dev_tsv)
        expected_sha = args.expect_dev_sha256.lower() if args.expect_dev_sha256 else None
        expected_count = args.expect_dev_count
    check_sealed_path(dev_path)
    if synthetic:
        tmp = resolve(tempfile.gettempdir())
        if not (dev_path == tmp or dev_path.startswith(tmp + os.sep)):
            raise WrapperError(f"synthetic mode requires temp fixtures under {tmp}: {dev_path}")
    if not os.path.isfile(dev_path):
        raise WrapperError(f"dev TSV not found: {dev_path}")
    actual_sha = sha256_file(dev_path)
    actual_count = count_data_rows(dev_path)
    if expected_sha is not None and actual_sha != expected_sha:
        raise WrapperError(f"dev TSV SHA-256 mismatch: expected {expected_sha}, got {actual_sha}")
    if expected_count is not None and actual_count != expected_count:
        raise WrapperError(f"dev TSV row-count mismatch: expected {expected_count}, got {actual_count}")
    return {
        "mode": mode,
        "dev_path": dev_path,
        "dev_sha256": actual_sha,
        "dev_rows": actual_count,
        "expected_sha256": expected_sha,
        "expected_count": expected_count,
        "approved_dev_tsv": resolve(APPROVED_DEV_TSV),
        "approved_dev_sha256": APPROVED_DEV_SHA256,
        "approved_dev_count": APPROVED_DEV_COUNT,
        "sealed_path_tokens": list(SEALED_PATH_TOKENS),
        "gate_result": "passed",
    }


def parse_refs(args) -> list[tuple[str, str]]:
    if args.synthetic and args.ref:
        refs = []
        seen = set()
        for spec in args.ref:
            if "=" not in spec:
                raise WrapperError(f"--ref must be LABEL=COMMIT, got {spec!r}")
            label, commit = spec.split("=", 1)
            label, commit = label.strip(), commit.strip().lower()
            if not label or label in seen:
                raise WrapperError(f"bad or duplicate --ref label {label!r}")
            if not COMMIT_RE.match(commit):
                raise WrapperError(f"invalid commit for ref {label!r} (expected 40 hex chars)")
            seen.add(label)
            refs.append((label, commit))
    else:
        refs = list(DEFAULT_REFS)
    labels = [l for l, _ in refs]
    if labels.count(REFERENCE_LABEL) != 1:
        raise WrapperError(f"refs must include exactly one reference label {REFERENCE_LABEL!r}")
    if len(refs) < 2:
        raise WrapperError("at least one candidate ref is required")
    ordered = [(REFERENCE_LABEL, dict(refs)[REFERENCE_LABEL])]
    ordered += [(l, c) for l, c in refs if l != REFERENCE_LABEL]
    return ordered


# ---------------------------------------------------------------------------
# git / build helpers
# ---------------------------------------------------------------------------


def git_argv(git_bin, repo, *args):
    return [git_bin, "-C", str(repo), *args]


def verify_commit(git_bin, repo, label, commit) -> None:
    proc = run_argv(git_argv(git_bin, repo, "rev-parse", "--verify", f"{commit}^{{commit}}"))
    if proc.returncode != 0:
        raise WrapperError(f"commit {commit} for ref {label!r} not found in repo {repo}")
    got = proc.stdout.strip().lower()
    if got != commit:
        raise WrapperError(f"commit verification mismatch for {label!r}: expected {commit}, got {got}")


def add_worktree(git_bin, repo, path, label, commit) -> None:
    if os.path.exists(path):
        raise WrapperError(f"worktree path already exists (not fresh): {path}")
    proc = run_argv(git_argv(git_bin, repo, "worktree", "add", "--detach", str(path), commit))
    if proc.returncode != 0:
        raise WrapperError(f"git worktree add failed for {label!r} (rc={proc.returncode})")


def verify_worktree(git_bin, path, label, commit) -> None:
    proc = run_argv(git_argv(git_bin, path, "rev-parse", "HEAD"))
    got = proc.stdout.strip().lower()
    if proc.returncode != 0 or got != commit:
        raise WrapperError(f"worktree HEAD mismatch for {label!r}: expected {commit}, got {got!r}")
    proc = run_argv(git_argv(git_bin, path, "status", "--porcelain"))
    if proc.returncode != 0:
        raise WrapperError(f"git status failed for {label!r} (rc={proc.returncode})")
    if proc.stdout.strip():
        raise WrapperError(f"worktree source not clean for {label!r}")


def source_tree_sha(root: Path) -> str:
    entries = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != ".git" and not d.startswith("target"))
        for fn in sorted(filenames):
            full = Path(dirpath) / fn
            rel = full.relative_to(root).as_posix()
            if rel == ".git" or rel.startswith(".git/"):
                continue
            entries.append((rel, sha256_file(full)))
    entries.sort()
    return sha256_text("".join(f"{rel} {digest}\n" for rel, digest in entries))


def read_bin_name(worktree: Path) -> str:
    cargo_toml = worktree / "Cargo.toml"
    if not cargo_toml.is_file():
        raise WrapperError(f"Cargo.toml missing in worktree: {worktree}")
    with open(cargo_toml, "rb") as f:
        data = tomllib.load(f)
    bins = data.get("bin")
    if isinstance(bins, list) and bins and isinstance(bins[0], dict) and bins[0].get("name"):
        return str(bins[0]["name"])
    pkg = data.get("package")
    if isinstance(pkg, dict) and pkg.get("name"):
        return str(pkg["name"])
    raise WrapperError(f"cannot determine binary name from {cargo_toml}")


def build_ref(worktree: Path, target_dir: Path, cargo_bin, label, log_path: Path):
    if os.path.exists(target_dir):
        raise WrapperError(f"target dir not fresh: {target_dir}")
    argv = [cargo_bin, *BUILD_ARGS, "--target-dir", str(target_dir)]
    proc = run_argv(argv, cwd=worktree)
    log_text = (
        f"$ {' '.join(str(a) for a in argv)}\n"
        f"[cwd] {worktree}\n"
        f"[returncode] {proc.returncode}\n"
        f"[stdout]\n{proc.stdout}\n"
        f"[stderr]\n{proc.stderr}\n"
    )
    log_path.write_text(log_text, encoding="utf-8")
    if proc.returncode != 0:
        raise WrapperError(f"cargo build failed for {label!r} (rc={proc.returncode}); see {log_path}")
    return argv


def generate_lockfile(worktree: Path, cargo_bin, label, log_path: Path):
    """Run `cargo generate-lockfile --offline` in the disposable worktree.

    The pinned refs carry no tracked Cargo.lock and ignore it via .gitignore;
    generation adds only the generated Cargo.lock, which real git reports as
    ignored (empty status) or untracked (`?? Cargo.lock`).  No tracked-source
    changes are allowed (verified separately).
    """
    argv = [cargo_bin, *GENLOCK_ARGS]
    proc = run_argv(argv, cwd=worktree)
    log_text = (
        f"$ {' '.join(str(a) for a in argv)}\n"
        f"[cwd] {worktree}\n"
        f"[returncode] {proc.returncode}\n"
        f"[stdout]\n{proc.stdout}\n"
        f"[stderr]\n{proc.stderr}\n"
    )
    log_path.write_text(log_text, encoding="utf-8")
    if proc.returncode != 0:
        raise WrapperError(
            f"cargo generate-lockfile failed for {label!r} (rc={proc.returncode}); see {log_path}"
        )
    lock = worktree / "Cargo.lock"
    if not lock.is_file():
        raise WrapperError(f"generated lockfile missing for {label!r}: {lock}")
    return argv, lock


def verify_post_generation_status(git_bin, worktree: Path, label) -> None:
    """After generation, status must show no tracked-source changes.

    Allowed: empty status (generated Cargo.lock ignored via .gitignore — the
    normal case for the pinned refs) or only `?? Cargo.lock` (untracked).
    Any other line — tracked modification or unexpected file — aborts.
    """
    proc = run_argv(git_argv(git_bin, worktree, "status", "--porcelain"))
    if proc.returncode != 0:
        raise WrapperError(f"git status failed for {label!r} (rc={proc.returncode})")
    bad = [l for l in proc.stdout.splitlines() if l.strip() and l.strip() != "?? Cargo.lock"]
    if bad:
        raise WrapperError(
            f"tracked source modified or unexpected status after lockfile generation "
            f"for {label!r} ({len(bad)} unexpected lines; allowed: empty status or "
            f"'?? Cargo.lock' only)"
        )


def find_binary(target_dir: Path, bin_name: str, label) -> Path:
    cand = target_dir / "release" / bin_name
    if not cand.is_file():
        raise WrapperError(f"built binary not found for {label!r}: {cand}")
    if not os.access(cand, os.X_OK):
        raise WrapperError(f"built binary not executable for {label!r}: {cand}")
    return cand


RUSTUP_PROXY_NOTE = (
    "file_sha256 is of the resolved executable file; when it is a rustup proxy "
    "hardlink it identifies the proxy, not the selected toolchain — see "
    "actual_toolchain_path / actual_toolchain_file_sha256 and the recorded "
    "cargo_version / rustc_version strings"
)


def resolve_executable(requested, default_name: str):
    """Resolve an executable to an absolute path; fail closed if impossible.

    Production refuses --*-bin overrides, so `requested` is None and the
    default name is resolved on the run's PATH (pookie sets PATH to include
    ~/.cargo/bin).  Synthetic mode may pass an explicit path.
    """
    cand = requested or default_name
    if os.path.isabs(cand) or os.sep in cand:
        path = os.path.realpath(os.path.expanduser(cand))
        if not os.path.isfile(path):
            raise WrapperError(f"executable not found: {path}")
        return path, cand
    found = shutil.which(cand)
    if not found:
        raise WrapperError(
            f"cannot resolve executable {cand!r} on PATH (fail closed); the production "
            f"invocation must set PATH to include the toolchain bin dir (pookie: ~/.cargo/bin)"
        )
    return os.path.realpath(found), cand


def toolchain_entry(requested, default_name: str) -> dict:
    """Provenance for one toolchain executable, with honest rustup-proxy recording."""
    path, req = resolve_executable(requested, default_name)
    entry = {
        "requested": req,
        "resolved_path": path,
        "file_sha256": sha256_file(path),
        "rustup_proxy": None,
        "rustup_proxy_note": RUSTUP_PROXY_NOTE,
        "actual_toolchain_path": None,
        "actual_toolchain_file_sha256": None,
    }
    rustup = shutil.which("rustup")
    if rustup:
        rustup = os.path.realpath(rustup)
        try:
            is_proxy = os.path.samefile(path, rustup)
        except OSError:
            is_proxy = False
        entry["rustup_proxy"] = is_proxy
        if is_proxy:
            # Best-effort honest resolution of the actual toolchain binary.
            proc = run_argv([rustup, "which", os.path.basename(path)])
            if proc.returncode == 0 and proc.stdout.strip():
                actual = proc.stdout.strip()
                entry["actual_toolchain_path"] = actual
                if os.path.isfile(actual):
                    entry["actual_toolchain_file_sha256"] = sha256_file(actual)
                else:
                    entry["actual_toolchain_note"] = (
                        "rustup which resolved a path not present on this machine; "
                        "file SHA not recorded"
                    )
            else:
                entry["actual_toolchain_note"] = (
                    f"rustup which failed (rc={proc.returncode}); actual toolchain "
                    f"path not recorded"
                )
    else:
        entry["rustup_proxy_note"] = RUSTUP_PROXY_NOTE + " (rustup not found on PATH; proxy check skipped)"
    return entry


def tool_version(bin_path) -> str:
    proc = run_argv([bin_path, "--version"])
    if proc.returncode != 0:
        raise WrapperError(f"version query failed for {bin_path} (rc={proc.returncode})")
    return proc.stdout.strip()


# ---------------------------------------------------------------------------
# Core tool invocation + output binding cross-check
# ---------------------------------------------------------------------------


def invoke_core_tool(core_tool: Path, dev_path: str, jobs: int, ref_bins):
    argv = [sys.executable, str(core_tool), "--tsv", str(dev_path)]
    main_label, main_commit, main_bin = ref_bins[0]
    argv += [
        "--reference-engine", str(main_bin),
        "--reference-commit", main_commit,
        "--reference-label", main_label,
    ]
    for label, commit, binpath in ref_bins[1:]:
        argv += ["--candidate", f"{label}={binpath}", "--candidate-commit", f"{label}={commit}"]
    argv += ["--jobs", str(jobs)]
    proc = run_argv(argv)
    if proc.returncode != 0:
        raise WrapperError(f"core tool failed (rc={proc.returncode}): {proc.stderr.strip()[:300]}")
    return argv, proc.stdout


def verify_calibration_output(doc, gate: dict, ref_bins, core_tool: Path, jobs: int) -> None:
    """Cross-check the core tool's output bindings against this run (anti-tamper)."""
    if not isinstance(doc, dict):
        raise WrapperError("calibration output is not a JSON object")
    if doc.get("record_type") != EXPECTED_CORE_RECORD_TYPE or doc.get("schema_version") != EXPECTED_CORE_SCHEMA:
        raise WrapperError("calibration output binding mismatch: record_type/schema_version")
    inputs = doc.get("inputs") or {}
    if inputs.get("tsv_sha256") != gate["dev_sha256"]:
        raise WrapperError("calibration output binding mismatch: tsv_sha256")
    if inputs.get("tsv_rows") != gate["dev_rows"]:
        raise WrapperError("calibration output binding mismatch: tsv_rows")
    if inputs.get("target_total_n") != core.DEFAULT_TARGET_N:
        raise WrapperError("calibration output binding mismatch: target_total_n (defaults only)")
    if inputs.get("jobs") != jobs:
        raise WrapperError("calibration output binding mismatch: jobs")
    if inputs.get("batch_size") != core.DEFAULT_BATCH_SIZE:
        raise WrapperError("calibration output binding mismatch: batch_size (defaults only)")
    main_label, main_commit, main_bin = ref_bins[0]
    ref = inputs.get("reference") or {}
    if ref.get("label") != main_label or ref.get("source_commit") != main_commit:
        raise WrapperError("calibration output binding mismatch: reference label/commit")
    if ref.get("binary_sha256") != sha256_file(main_bin):
        raise WrapperError("calibration output binding mismatch: reference binary_sha256")
    cands = {c.get("label"): c for c in inputs.get("candidates", []) if isinstance(c, dict)}
    if len(cands) != len(ref_bins) - 1:
        raise WrapperError("calibration output binding mismatch: candidate count")
    for label, commit, binpath in ref_bins[1:]:
        c = cands.get(label)
        if c is None:
            raise WrapperError(f"calibration output binding mismatch: missing candidate {label!r}")
        if c.get("source_commit") != commit or c.get("binary_sha256") != sha256_file(binpath):
            raise WrapperError(f"calibration output binding mismatch: candidate {label!r}")
    tool = doc.get("tool") or {}
    if tool.get("scorer_sha256") != sha256_file(core_tool):
        raise WrapperError("calibration output binding mismatch: scorer_sha256")
    dr = doc.get("decision_rule") or {}
    if dr.get("margin") != core.DEFAULT_MARGIN:
        raise WrapperError("calibration output binding mismatch: margin (defaults only)")
    if dr.get("sd0_source") != "computed":
        raise WrapperError("calibration output binding mismatch: sd0_source (defaults only)")
    buckets = (dr.get("mae") or {}).get("buckets") or {}
    for b, entry in buckets.items():
        if not isinstance(entry, dict) or entry.get("legacy_reference_se") != core.DEFAULT_LEGACY_REFERENCE_SE.get(b):
            raise WrapperError(f"calibration output binding mismatch: legacy reference for bucket {b}")


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------


def write_output_pair(out_cal: Path, cal_bytes: bytes, out_prov: Path, prov_bytes: bytes) -> None:
    """Transactional two-output commit.

    No-overwrite is enforced before staging; each rename is atomic
    (os.replace).  Both outputs are staged as temp files first; if anything
    fails, every file this call created (temps and any already-renamed
    output) is removed, so complete success alone leaves the bound pair on
    disk — a calibration JSON can never be left without its provenance.

    The CALIB_WRAPPER_TEST_FAIL_SECOND_WRITE / CALIB_WRAPPER_TEST_FAIL_SECOND_RENAME
    env hooks exist only for the synthetic test suite (failure injection).
    """
    out_cal = Path(out_cal)
    out_prov = Path(out_prov)
    for p in (out_cal, out_prov):
        if p.exists():
            raise WrapperError(f"output exists, refusing to overwrite: {p}")
    out_cal.parent.mkdir(parents=True, exist_ok=True)
    out_prov.parent.mkdir(parents=True, exist_ok=True)
    temps = []
    renamed = []
    try:
        for i, (dest, data) in enumerate(((out_cal, cal_bytes), (out_prov, prov_bytes))):
            if i == 1 and os.environ.get("CALIB_WRAPPER_TEST_FAIL_SECOND_WRITE") == "1":
                raise WrapperError("injected second-write failure (test hook)")
            fd, tmp = tempfile.mkstemp(dir=str(dest.parent), prefix=dest.name + ".", suffix=".tmp")
            temps.append((Path(tmp), dest))
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
        for i, (tmp, dest) in enumerate(temps):
            os.replace(tmp, dest)
            renamed.append(dest)
            if i == 0 and os.environ.get("CALIB_WRAPPER_TEST_FAIL_SECOND_RENAME") == "1":
                raise WrapperError("injected second-rename failure (test hook)")
    except BaseException:
        for tmp, _ in temps:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        for dest in renamed:
            try:
                os.unlink(dest)
            except OSError:
                pass
        raise


def work_root_path(args) -> Path:
    """Candidate work-root path (NOT created yet, so sealed checks run first)."""
    if args.work_root is not None:
        return Path(os.path.expanduser(args.work_root))
    if args.synthetic:
        return Path(tempfile.gettempdir()) / f"calib-synth-{uuid.uuid4().hex[:12]}"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path(os.path.expanduser(f"~/ws/calibration-production/{stamp}-{os.getpid()}"))


def create_work_root(path: Path) -> Path:
    if path.exists():
        raise WrapperError(f"work root exists (not fresh): {path}")
    path.mkdir(parents=True)
    return path


# ---------------------------------------------------------------------------
# CLI + main
# ---------------------------------------------------------------------------


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="run_calibration_production.py",
        description="Fail-closed production wrapper for the paired-SE calibration (aggregate JSON only).",
    )
    p.add_argument("--synthetic", action="store_true",
                   help="explicit synthetic mode: temp fixtures + fake bins only (tests)")
    p.add_argument("--dev-tsv", default=None, help="synthetic only: dev TSV under the temp dir")
    p.add_argument("--expect-dev-sha256", default=None, help="synthetic only: expected dev SHA-256")
    p.add_argument("--expect-dev-count", type=int, default=None, help="synthetic only: expected dev row count")
    p.add_argument("--repo", default=None, help="synthetic only: git repo path")
    p.add_argument("--ref", action="append", default=[], metavar="LABEL=COMMIT",
                   help="synthetic only: ref override (repeatable); production uses the fixed refs")
    p.add_argument("--git-bin", default=None, help="synthetic only: git binary (default: git)")
    p.add_argument("--cargo-bin", default=None, help="synthetic only: cargo binary (default: cargo)")
    p.add_argument("--rustc-bin", default=None, help="synthetic only: rustc binary (default: rustc)")
    p.add_argument("--core-tool", default=None, help="synthetic only: core tool path (default: paired_se_calibrate.py)")
    p.add_argument("--work-root", default=None, help="synthetic only: fresh work root dir")
    p.add_argument("--jobs", type=int, default=1, choices=[1, 2], help="core tool jobs (1 or 2; default 1)")
    p.add_argument("--out-calibration-json", default=None, help="output path for the calibration JSON")
    p.add_argument("--out-provenance-json", default=None, help="output path for the wrapper provenance JSON")
    return p.parse_args(argv)


def build_provenance(args, gate, refs_records, ref_bins, toolchain, repo, work_root,
                     core_tool, core_argv, cal_sha, out_cal, out_prov, lock_preflight) -> dict:
    by_label = {rec["label"]: rec for rec in refs_records}
    bindings = [
        {
            "label": label,
            "commit": commit,
            "binary_sha256": sha256_file(binpath),
            "calibration_json_sha256": cal_sha,
            "tracked_source_sha256": by_label[label]["tracked_source_sha256"],
            "generated_lockfile_sha256": by_label[label]["generated_lockfile_sha256"],
        }
        for label, commit, binpath in ref_bins
    ]
    return {
        "record_type": RECORD_TYPE,
        "schema_version": SCHEMA_VERSION,
        "status": "complete-success",
        "tool": {
            "name": TOOL_NAME,
            "version": TOOL_VERSION,
            "wrapper_sha256": sha256_file(Path(__file__).resolve()),
        },
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": gate["mode"],
        "input_gate": gate,
        "repo": str(repo),
        "work_root": str(work_root),
        "jobs": args.jobs,
        "toolchain": toolchain,
        "refs": refs_records,
        "lockfile_preflight": lock_preflight,
        "source_sha256_definition": SOURCE_SHA_DEFINITION,
        "build_command_sha256_definition": BUILD_COMMAND_SHA_DEFINITION,
        "core_tool": {
            "path": str(core_tool),
            "scorer_sha256": sha256_file(core_tool),
            "invocation_argv": [str(a) for a in core_argv],
            "invocation_sha256": sha256_text(json.dumps([str(a) for a in core_argv])),
            "exit_code": 0,
            "calibration_json_sha256": cal_sha,
            "calibration_json_path": str(out_cal),
            "defaults_only": True,
        },
        "bindings": bindings,
        "outputs": {
            "calibration_json": str(out_cal),
            "provenance_json": str(out_prov),
        },
    }


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        gate = gate_input(args)
        refs = parse_refs(args)
        core_tool = Path(args.core_tool).resolve() if args.core_tool else CORE_TOOL_PATH
        if not core_tool.is_file():
            raise WrapperError(f"core tool not found: {core_tool}")
        repo = Path(args.repo).resolve() if args.repo else REPO_ROOT

        # Resolve git/cargo/rustc on PATH (fail closed) and record absolute
        # path + file SHA-256 + the PATH used.  Production refuses --*-bin
        # overrides, so resolution uses the default names on the run's PATH
        # (the pookie invocation sets PATH to include ~/.cargo/bin).
        git_entry = toolchain_entry(args.git_bin, "git")
        cargo_entry = toolchain_entry(args.cargo_bin, "cargo")
        rustc_entry = toolchain_entry(args.rustc_bin, "rustc")
        git_bin = git_entry["resolved_path"]
        cargo_bin = cargo_entry["resolved_path"]
        rustc_bin = rustc_entry["resolved_path"]

        work_root = work_root_path(args)
        out_cal = Path(args.out_calibration_json) if args.out_calibration_json else work_root / "calibration.json"
        out_prov = Path(args.out_provenance_json) if args.out_provenance_json else work_root / "wrapper_provenance.json"

        # Sealed/holdout refusal applies to the dev TSV (gate) AND to every
        # output/work path, in ALL modes, before anything is created.
        for p in (out_cal, out_prov, work_root):
            check_sealed_path(resolve(p))
        for p in (out_cal, out_prov):
            if p.exists():
                raise WrapperError(f"output exists, refusing to overwrite: {p}")

        for label, commit in refs:  # verify all commits before creating anything
            verify_commit(git_bin, repo, label, commit)

        work_root = create_work_root(work_root)

        toolchain = {
            "path_used": os.environ.get("PATH", ""),
            "path_note": "production invocation must set PATH to include ~/.cargo/bin so cargo/rustc/git resolve; the PATH used is recorded here",
            "git": git_entry,
            "cargo": cargo_entry,
            "rustc": rustc_entry,
            "cargo_version": tool_version(cargo_bin),
            "rustc_version": tool_version(rustc_bin),
        }
        toolchain["cargo_version_sha256"] = sha256_text(toolchain["cargo_version"])
        toolchain["rustc_version_sha256"] = sha256_text(toolchain["rustc_version"])

        # Phase A: preflight EVERY ref — fresh disposable worktree, HEAD/clean
        # verification, tracked-source SHA, then `cargo generate-lockfile
        # --offline`.  No builds happen in this phase.
        preflight = []
        for label, commit in refs:
            wt = work_root / f"wt-{label}"
            add_worktree(git_bin, repo, wt, label, commit)
            verify_worktree(git_bin, wt, label, commit)
            tracked_src_sha = source_tree_sha(wt)  # BEFORE generation: tracked source only
            gen_log = work_root / f"genlock-{label}.log"
            gen_argv, lock_path = generate_lockfile(wt, cargo_bin, label, gen_log)
            verify_post_generation_status(git_bin, wt, label)
            preflight.append({
                "label": label,
                "commit": commit,
                "worktree": wt,
                "tracked_source_sha256": tracked_src_sha,
                "generate_lockfile_command": [str(a) for a in gen_argv],
                "generate_lockfile_command_sha256": sha256_text(
                    json.dumps([str(a) for a in gen_argv])
                ),
                "generate_lockfile_log_path": str(gen_log),
                "generate_lockfile_log_sha256": sha256_file(gen_log),
                "generated_lockfile_path": str(lock_path),
                "generated_lockfile_sha256": sha256_file(lock_path),
                "_lock_bytes": lock_path.read_bytes(),
            })

        # Phase B: all generated lockfiles must be byte-identical — abort BEFORE
        # any build on mismatch (preflight policy).
        first_bytes = preflight[0]["_lock_bytes"]
        for rec in preflight[1:]:
            if rec["_lock_bytes"] != first_bytes:
                raise WrapperError(
                    "generated lockfiles are not byte-identical across refs; "
                    "aborting before any build"
                )
        shared_lock_sha = sha256_bytes(first_bytes)

        # Phase C: sequential builds into fresh clean target dirs, fixed order.
        refs_records = []
        ref_bins = []
        for rec in preflight:
            label, commit, wt = rec["label"], rec["commit"], rec["worktree"]
            bin_name = read_bin_name(wt)
            target = work_root / f"target-{label}"
            log_path = work_root / f"build-{label}.log"
            build_argv = build_ref(wt, target, cargo_bin, label, log_path)
            binary = find_binary(target, bin_name, label)
            bin_sha = sha256_file(binary)
            rec.pop("_lock_bytes")
            rec["worktree"] = str(wt)
            rec.update({
                "head_verified": True,
                "clean_source_verified": True,
                "post_generation_status_verified": True,
                "bin_name": bin_name,
                "build_command": [str(a) for a in build_argv],
                "build_command_sha256": sha256_text(json.dumps([str(a) for a in build_argv])),
                "build_log_path": str(log_path),
                "build_log_sha256": sha256_file(log_path),
                "build_returncode": 0,
                "target_dir": str(target),
                "binary_path": str(binary),
                "binary_sha256": bin_sha,
            })
            refs_records.append(rec)
            ref_bins.append((label, commit, binary))

        core_argv, core_stdout = invoke_core_tool(core_tool, gate["dev_path"], args.jobs, ref_bins)
        cal_bytes = core_stdout.encode("utf-8")
        cal_sha = sha256_bytes(cal_bytes)
        try:
            doc = json.loads(core_stdout)
        except json.JSONDecodeError:
            raise WrapperError("core tool output is not valid JSON")
        verify_calibration_output(doc, gate, ref_bins, core_tool, args.jobs)

        lock_preflight = {
            "policy": "cargo generate-lockfile --offline in each fresh disposable worktree after HEAD/clean-source verification; no tracked-source changes allowed (generated Cargo.lock may be ignored — empty status — or untracked `?? Cargo.lock`); all generated lockfiles are preflighted byte-identical BEFORE any build",
            "required_byte_identical": True,
            "all_byte_identical": True,
            "abort_before_build_on_mismatch": True,
            "ref_count": len(refs),
            "shared_generated_lockfile_sha256": shared_lock_sha,
        }
        prov = build_provenance(args, gate, refs_records, ref_bins, toolchain, repo, work_root,
                                core_tool, core_argv, cal_sha, out_cal, out_prov, lock_preflight)
        prov_bytes = (json.dumps(prov, indent=2) + "\n").encode("utf-8")
        write_output_pair(out_cal, cal_bytes, out_prov, prov_bytes)
        return 0
    except WrapperError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    except Exception as exc:  # clean rc 2 without traceback
        sys.stderr.write(f"error: unexpected {type(exc).__name__}: {exc}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
