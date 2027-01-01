"""Synthetic-only stdlib tests for tools/run_calibration_production.py.

All git/cargo/rustc/core-tool binaries are FAKE scripts generated in a temp
directory, and the "built engines" are fake `--eval` scripts produced by the
fake cargo.  No real cargo, no real engines, no real data, and no sealed
files are touched by these tests.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import paired_se_calibrate as core  # noqa: E402
import run_calibration_production as wrapper  # noqa: E402

WRAPPER_PATH = ROOT / "tools" / "run_calibration_production.py"
CORE_PATH = ROOT / "tools" / "paired_se_calibrate.py"


# ---------------------------------------------------------------------------
# Fake binaries (scripts).  Env vars switch failure modes.
# ---------------------------------------------------------------------------

FAKE_GIT_SRC = r'''#!/usr/bin/env python3
import os, pathlib, sys

def main():
    args = sys.argv[1:]
    repo = None
    if args[:1] == ["-C"]:
        repo = args[1]
        args = args[2:]
    env = os.environ
    if args[:2] == ["rev-parse", "--verify"]:
        commit = args[2].split("^{")[0]
        if env.get("FAKE_GIT_BAD_COMMIT") == "1":
            sys.exit(1)
        print("0" * 40 if env.get("FAKE_GIT_WRONG_VERIFY") == "1" else commit)
        return
    if args[:2] == ["rev-parse", "HEAD"]:
        print((pathlib.Path(repo) / ".fake-head").read_text().strip())
        return
    if args[:1] == ["status"]:
        lock = pathlib.Path(repo) / "Cargo.lock"
        if env.get("FAKE_GIT_DIRTY") == "1":
            print(" M src/main.rs")
        elif env.get("FAKE_GIT_POSTGEN_EDIT") == "1" and lock.exists():
            print(" M src/main.rs")
        # FAKE_GIT_IGNORE_LOCK=1 emulates .gitignore ignoring Cargo.lock:
        # real git then reports an EMPTY status after generation.
        if lock.exists() and env.get("FAKE_GIT_IGNORE_LOCK") != "1":
            print("?? Cargo.lock")
        if env.get("FAKE_GIT_EXTRA_UNTRACKED") == "1" and lock.exists():
            print("?? extra.txt")
        return
    if args[:2] == ["worktree", "add"]:
        path = pathlib.Path(args[3])
        commit = args[4]
        if path.exists():
            sys.exit(128)
        (path / "src").mkdir(parents=True)
        # NOTE: no Cargo.lock — the pinned refs carry no tracked lockfile.
        (path / "Cargo.toml").write_text('[package]\nname = "fakeengine"\nversion = "0.1.0"\n')
        (path / "src" / "main.rs").write_text("// fake source " + commit + "\n")
        head = "f" * 40 if env.get("FAKE_GIT_WRONG_HEAD") == "1" else commit
        (path / ".fake-head").write_text(head + "\n")
        return
    sys.exit(2)

main()
'''

FAKE_CARGO_SRC = r"""#!/usr/bin/env python3
import hashlib, os, pathlib, re, sys, time

def main():
    args = sys.argv[1:]
    log = os.environ.get("FAKE_CARGO_LOG")
    def logline(msg):
        if log:
            with open(log, "a") as f:
                f.write(msg + "\n")
    if args[:1] == ["--version"]:
        print("cargo 1.85.0-fake (fake-cargo 2027-01-02)")
        return
    if args[:2] == ["generate-lockfile", "--offline"]:
        cwd = pathlib.Path.cwd()
        if os.environ.get("FAKE_CARGO_GENLOCK_FAIL") == "1":
            print("error: fake generate-lockfile failure", file=sys.stderr)
            sys.exit(1)
        if os.environ.get("FAKE_CARGO_LOCK_VARIANT") == "1":
            content = "# fake generated lockfile for " + cwd.name + "\n"
        else:
            content = "# fake generated lockfile\nversion = 3\n"
        (cwd / "Cargo.lock").write_text(content)
        print("fake lockfile generated for " + cwd.name)
        return
    if args[:1] == ["build"]:
        cwd = pathlib.Path.cwd()
        label = cwd.name
        logline("start " + label + " " + repr(time.time()))
        if os.environ.get("FAKE_CARGO_FAIL") == "1":
            print("error: fake build failure", file=sys.stderr)
            logline("end " + label + " " + repr(time.time()))
            sys.exit(1)
        if not (cwd / "Cargo.lock").exists() and os.environ.get("FAKE_CARGO_ALLOW_NOLOCK") != "1":
            # emulate `cargo build --locked`: refuse without a lockfile
            print("error: --locked requires Cargo.lock", file=sys.stderr)
            logline("end " + label + " " + repr(time.time()))
            sys.exit(1)
        target = pathlib.Path(args[args.index("--target-dir") + 1]) if "--target-dir" in args else cwd / "target"
        toml = (cwd / "Cargo.toml").read_text()
        name = re.search(r'name\s*=\s*"([^"]+)"', toml).group(1)
        if os.environ.get("FAKE_CARGO_NOBIN") != "1":
            bindir = target / "release"
            bindir.mkdir(parents=True, exist_ok=True)
            offset = int(hashlib.sha256(cwd.name.encode()).hexdigest()[:8], 16) % 500
            if os.environ.get("FAKE_CARGO_ENGINE_FAIL") == "1":
                src = "#!/usr/bin/env python3\nimport sys\nsys.exit(1)\n"
            else:
                src = (
                    "#!/usr/bin/env python3\n"
                    "import hashlib, sys\n"
                    "OFFSET = " + str(offset) + "\n"
                    "if '--eval' not in sys.argv:\n"
                    "    sys.exit(4)\n"
                    "for line in sys.stdin:\n"
                    "    fen = line.strip()\n"
                    "    if not fen:\n"
                    "        continue\n"
                    "    h = int(hashlib.sha256(fen.encode()).hexdigest()[:8], 16)\n"
                    "    print(h % 2001 - 1000 + OFFSET)\n"
                )
            binary = bindir / name
            binary.write_text(src)
            binary.chmod(0o755)
        print("fake build ok for " + label)
        logline("end " + label + " " + repr(time.time()))
        return
    sys.exit(2)

main()
"""

FAKE_RUSTC_SRC = '#!/usr/bin/env python3\nprint("rustc 1.85.0-fake (fake-rustc 2027-01-02)")\n'

FAKE_RUSTUP_SRC = r'''#!/usr/bin/env python3
import os, sys

def main():
    name = os.path.basename(sys.argv[0])
    args = sys.argv[1:]
    if name == "rustup":
        if args[:1] == ["which"]:
            print(os.environ.get("FAKE_RUSTUP_WHICH_RESULT", ""))
            return
        if args[:1] == ["--version"]:
            print("rustup 1.0.0-fake")
            return
        sys.exit(2)
    # invoked through a proxy hardlink named cargo/rustc: delegate to the real fake
    target = os.environ.get("FAKE_CARGO_REAL")
    if not target:
        sys.exit(2)
    os.execv(target, [target] + args)

main()
'''

FAKE_CORE_SRC = r'''#!/usr/bin/env python3
import json, os, subprocess, sys

mode = os.environ.get("FAKE_CORE_MODE", "tamper")
if mode == "rc1":
    sys.exit(1)
if mode == "badjson":
    print("this is not json")
    sys.exit(0)
real = os.environ["FAKE_REAL_CORE_TOOL"]
proc = subprocess.run([sys.executable, real] + sys.argv[1:], capture_output=True, text=True)
if proc.returncode != 0:
    sys.stderr.write(proc.stderr)
    sys.exit(proc.returncode)
doc = json.loads(proc.stdout)
doc["inputs"]["reference"]["binary_sha256"] = "0" * 64
print(json.dumps(doc))
'''


def write_bin(path: Path, src: str) -> str:
    path.write_text(src, encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def sha256_of(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_fen(piece_count: int, piece_char: str) -> str:
    ranks = []
    remaining = piece_count
    for _ in range(8):
        if remaining <= 0:
            ranks.append("8")
            continue
        k = min(8, remaining)
        rank = piece_char * k
        if 8 - k:
            rank += str(8 - k)
        ranks.append(rank)
        remaining -= k
    if remaining > 0:
        raise ValueError("too many pieces")
    return "/".join(ranks) + " w - - 0 1"


FIXTURE = [
    (32, "r", 0),
    (24, "n", 150),
    (9, "N", -600),
    (19, "q", 450),
    (5, "B", 30),
    (12, "K", -120),
]


def independent_source_sha(root: Path) -> str:
    """Independent re-implementation of the wrapper's tracked-source hash.

    The wrapper hashes the CLEAN worktree BEFORE lockfile generation; this
    re-computation runs after the run, so the generated Cargo.lock is excluded
    to reproduce the same file set.
    """
    entries = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git" and not d.startswith("target")]
        for fn in filenames:
            full = Path(dirpath) / fn
            rel = full.relative_to(root).as_posix()
            if rel.startswith(".git") or rel == "Cargo.lock":
                continue
            entries.append((rel, sha256_of(full)))
    entries.sort()
    return hashlib.sha256("".join(f"{r} {h}\n" for r, h in entries).encode()).hexdigest()


class WrapperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        self.dir = d
        self.bindir = d / "bin"
        self.bindir.mkdir()
        self.git_bin = write_bin(self.bindir / "git", FAKE_GIT_SRC)
        self.cargo_bin = write_bin(self.bindir / "cargo", FAKE_CARGO_SRC)
        self.rustc_bin = write_bin(self.bindir / "rustc", FAKE_RUSTC_SRC)
        self.fake_rustup = write_bin(self.bindir / "rustup", FAKE_RUSTUP_SRC)
        self.fake_cargo_real = write_bin(self.bindir / "cargo_real", FAKE_CARGO_SRC)
        self.fake_core = write_bin(d / "fake_core", FAKE_CORE_SRC)
        self.repo = d / "repo"
        self.repo.mkdir()
        self.dev = d / "dev.tsv"
        with open(self.dev, "w", encoding="utf-8") as f:
            for pc, ch, label in FIXTURE:
                f.write(f"{make_fen(pc, ch)}\t{label}\n")
        self.dev_sha = sha256_of(self.dev)
        self.dev_count = len(FIXTURE)
        self.work_root = d / "work"
        self.out_dir = d / "out"
        self.out_cal = self.out_dir / "calibration.json"
        self.out_prov = self.out_dir / "provenance.json"
        self.cargo_log = d / "cargo.log"
        self.refs = [("main", "1" * 40), ("candA", "2" * 40), ("candB", "3" * 40)]

    def base_args(self, include_bins=True):
        args = [
            "--synthetic",
            "--dev-tsv", str(self.dev),
            "--expect-dev-sha256", self.dev_sha,
            "--expect-dev-count", str(self.dev_count),
            "--repo", str(self.repo),
            "--work-root", str(self.work_root),
            "--out-calibration-json", str(self.out_cal),
            "--out-provenance-json", str(self.out_prov),
        ]
        if include_bins:
            args += ["--git-bin", self.git_bin, "--cargo-bin", self.cargo_bin,
                     "--rustc-bin", self.rustc_bin]
        for label, commit in self.refs:
            args += ["--ref", f"{label}={commit}"]
        return args

    def run_wrapper(self, extra=(), env=None, args=None):
        full_env = dict(os.environ)
        if env:
            full_env.update(env)
        argv = list(self.base_args()) if args is None else list(args)
        argv += list(extra)
        return subprocess.run(
            [sys.executable, str(WRAPPER_PATH), *argv],
            capture_output=True, text=True, env=full_env,
        )

    def assert_abort(self, proc, fragment):
        self.assertEqual(proc.returncode, 2,
                         msg=f"stdout={proc.stdout[:200]!r} stderr={proc.stderr[:400]!r}")
        self.assertEqual(proc.stdout.strip(), "")
        self.assertIn("error:", proc.stderr)
        self.assertIn(fragment, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.out_cal.exists(), "no calibration JSON may be emitted on failure")
        self.assertFalse(self.out_prov.exists(), "no provenance JSON may be emitted on failure")

    # -- pinned constants ----------------------------------------------------

    def test_default_refs_and_gate_constants_pinned(self):
        self.assertEqual(wrapper.DEFAULT_REFS, [
            ("main", "4546630650250e623580f37bdec180ea28e5d9f0"),
            ("e2c", "343f87ebde6788e593223e70b0df5280122b244e"),
            ("e6b2", "ef6efc91d086c74340bffab02767f74f225480f4"),
            ("T2", "df106eed935491bcf228f34ca52c57816257827a"),
            ("combo", "71b313754bc4ce521f82a354843a5450a76e93e2"),
        ])
        self.assertEqual(
            wrapper.APPROVED_DEV_SHA256,
            "beeb97c70cfb9da93073ed682572edd2855889b7bd12089f3c6b9e3af2108fc6",
        )
        self.assertEqual(wrapper.APPROVED_DEV_COUNT, 46553)

    def test_sealed_path_unit(self):
        for bad in ("/data/sample_heldout.tsv", "/tmp/Sealed_Fixture.tsv", "/x/holdout/y.tsv"):
            with self.subTest(bad=bad):
                with self.assertRaises(wrapper.WrapperError):
                    wrapper.check_sealed_path(bad)
        wrapper.check_sealed_path("/tmp/dev.tsv")  # no raise

    # -- success binding ------------------------------------------------------

    def test_success_binding(self):
        proc = self.run_wrapper(env={"FAKE_CARGO_LOG": str(self.cargo_log)})
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(proc.stderr, "")
        cal = json.loads(self.out_cal.read_text())
        prov = json.loads(self.out_prov.read_text())
        self.assertEqual(sorted(p.name for p in self.out_dir.iterdir()),
                         ["calibration.json", "provenance.json"])  # no .tmp leftovers

        self.assertEqual(prov["record_type"], wrapper.RECORD_TYPE)
        self.assertEqual(prov["status"], "complete-success")
        self.assertEqual(prov["mode"], "synthetic")
        self.assertEqual(prov["tool"]["wrapper_sha256"], sha256_of(WRAPPER_PATH))
        gate = prov["input_gate"]
        self.assertEqual(gate["dev_sha256"], self.dev_sha)
        self.assertEqual(gate["dev_rows"], self.dev_count)
        self.assertEqual(gate["gate_result"], "passed")

        # refs: order, verification flags, and every recorded SHA.
        self.assertEqual([r["label"] for r in prov["refs"]], ["main", "candA", "candB"])
        for rec, (label, commit) in zip(prov["refs"], self.refs):
            self.assertEqual(rec["commit"], commit, msg=label)
            self.assertTrue(rec["head_verified"], msg=label)
            self.assertTrue(rec["clean_source_verified"], msg=label)
            self.assertTrue(rec["post_generation_status_verified"], msg=label)
            self.assertEqual(rec["binary_sha256"], sha256_of(rec["binary_path"]), msg=label)
            # generated lockfile recorded SEPARATELY from tracked-source SHA
            lock_path = Path(rec["worktree"]) / "Cargo.lock"
            self.assertTrue(lock_path.is_file(), msg=label)  # generated; absent from tracked source
            self.assertEqual(rec["generated_lockfile_sha256"], sha256_of(lock_path), msg=label)
            self.assertEqual(rec["tracked_source_sha256"],
                             independent_source_sha(Path(rec["worktree"])), msg=label)
            self.assertNotEqual(rec["tracked_source_sha256"], rec["generated_lockfile_sha256"],
                                msg=label)
            self.assertEqual(rec["generate_lockfile_command"][1:],
                             ["generate-lockfile", "--offline"], msg=label)
            self.assertEqual(rec["generate_lockfile_command_sha256"],
                             hashlib.sha256(json.dumps(rec["generate_lockfile_command"]).encode()).hexdigest(),
                             msg=label)
            self.assertEqual(rec["generate_lockfile_log_sha256"],
                             sha256_of(rec["generate_lockfile_log_path"]), msg=label)
            self.assertEqual(rec["build_log_sha256"], sha256_of(rec["build_log_path"]), msg=label)
            self.assertEqual(rec["build_command_sha256"],
                             hashlib.sha256(json.dumps(rec["build_command"]).encode()).hexdigest(),
                             msg=label)
            self.assertEqual(rec["build_command"][1:5], ["build", "--release", "--locked", "-j1"])
            self.assertEqual(rec["build_command"][0], os.path.realpath(self.cargo_bin))
            self.assertIn("--target-dir", rec["build_command"])
            self.assertEqual(rec["build_returncode"], 0)

        # lockfile preflight: all generated lockfiles byte-identical, recorded once.
        lp = prov["lockfile_preflight"]
        self.assertTrue(lp["required_byte_identical"])
        self.assertTrue(lp["all_byte_identical"])
        self.assertTrue(lp["abort_before_build_on_mismatch"])
        self.assertEqual(lp["ref_count"], 3)
        self.assertEqual(lp["shared_generated_lockfile_sha256"],
                         prov["refs"][0]["generated_lockfile_sha256"])
        for rec in prov["refs"]:
            self.assertEqual(rec["generated_lockfile_sha256"],
                             lp["shared_generated_lockfile_sha256"], msg=rec["label"])

        # bindings: label -> commit -> binary SHA -> calibration JSON SHA (+ source/lock SHAs).
        cal_sha = sha256_of(self.out_cal)
        self.assertEqual(len(prov["bindings"]), 3)
        for b, (label, commit) in zip(prov["bindings"], self.refs):
            self.assertEqual(b["label"], label)
            self.assertEqual(b["commit"], commit)
            self.assertEqual(b["calibration_json_sha256"], cal_sha)
            rec = next(r for r in prov["refs"] if r["label"] == label)
            self.assertEqual(b["binary_sha256"], rec["binary_sha256"])
            self.assertEqual(b["tracked_source_sha256"], rec["tracked_source_sha256"])
            self.assertEqual(b["generated_lockfile_sha256"], rec["generated_lockfile_sha256"])

        # core tool record: defaults only, hashed, exit 0.
        ct = prov["core_tool"]
        self.assertEqual(ct["scorer_sha256"], sha256_of(CORE_PATH))
        self.assertEqual(ct["exit_code"], 0)
        self.assertEqual(ct["calibration_json_sha256"], cal_sha)
        self.assertTrue(ct["defaults_only"])
        argv = ct["invocation_argv"]
        for forbidden in ("--margin", "--sd0-mae", "--sd0-sign", "--legacy-reference",
                          "--target-n", "--batch-size", "--engine-timeout"):
            self.assertNotIn(forbidden, argv, msg=forbidden)
        self.assertIn("--jobs", argv)
        self.assertEqual(ct["invocation_sha256"],
                         hashlib.sha256(json.dumps(argv).encode()).hexdigest())

        # calibration output bindings.
        self.assertEqual(cal["inputs"]["tsv_sha256"], self.dev_sha)
        self.assertEqual(cal["inputs"]["tsv_rows"], self.dev_count)
        self.assertEqual(cal["inputs"]["reference"]["source_commit"], "1" * 40)
        self.assertEqual([c["label"] for c in cal["inputs"]["candidates"]], ["candA", "candB"])
        self.assertEqual(cal["inputs"]["candidates"][0]["source_commit"], "2" * 40)
        self.assertEqual(cal["decision_rule"]["margin"], 1.25)
        self.assertEqual(cal["decision_rule"]["sd0_source"], "computed")
        for b, entry in cal["decision_rule"]["mae"]["buckets"].items():
            self.assertEqual(entry["legacy_reference_se"], core.DEFAULT_LEGACY_REFERENCE_SE[b])
        self.assertEqual(cal["tool"]["scorer_sha256"], sha256_of(CORE_PATH))

        # toolchain provenance: resolved absolute paths + file SHAs + PATH used.
        tc = prov["toolchain"]
        self.assertIn("fake", tc["cargo_version"])
        self.assertIn("fake", tc["rustc_version"])
        self.assertEqual(tc["cargo_version_sha256"],
                         hashlib.sha256(tc["cargo_version"].encode()).hexdigest())
        self.assertEqual(tc["path_used"], os.environ.get("PATH", ""))
        self.assertIn("~/.cargo/bin", tc["path_note"])
        for name in ("git", "cargo", "rustc"):
            e = tc[name]
            self.assertTrue(os.path.isabs(e["resolved_path"]), msg=name)
            self.assertEqual(e["file_sha256"], sha256_of(e["resolved_path"]), msg=name)
            self.assertIn(e["rustup_proxy"], (True, False, None), msg=name)
            self.assertIn("proxy", e["rustup_proxy_note"], msg=name)

        # builds were sequential and in ref order (non-overlapping intervals).
        events = {}
        for line in self.cargo_log.read_text().splitlines():
            kind, label, ts = line.split(" ")
            events.setdefault(label, {})[kind] = float(ts)
        prev_end = 0.0
        for label in ("wt-main", "wt-candA", "wt-candB"):
            ev = events[label]
            self.assertGreaterEqual(ev["start"], prev_end, msg=label)
            prev_end = ev["end"]

    # -- failure matrix --------------------------------------------------------

    def test_wrong_head_verify(self):
        proc = self.run_wrapper(env={"FAKE_GIT_WRONG_VERIFY": "1"})
        self.assert_abort(proc, "commit verification mismatch")
        self.assertFalse(self.work_root.exists(), "gate/verify must fail before creating anything")

    def test_commit_not_found(self):
        proc = self.run_wrapper(env={"FAKE_GIT_BAD_COMMIT": "1"})
        self.assert_abort(proc, "not found in repo")

    def test_wrong_head_worktree(self):
        proc = self.run_wrapper(env={"FAKE_GIT_WRONG_HEAD": "1"})
        self.assert_abort(proc, "HEAD mismatch")

    def test_dirty_source(self):
        proc = self.run_wrapper(env={"FAKE_GIT_DIRTY": "1"})
        self.assert_abort(proc, "not clean")

    def test_build_failure(self):
        proc = self.run_wrapper(env={"FAKE_CARGO_FAIL": "1"})
        self.assert_abort(proc, "cargo build failed")

    def test_missing_binary(self):
        proc = self.run_wrapper(env={"FAKE_CARGO_NOBIN": "1"})
        self.assert_abort(proc, "built binary not found")

    def test_wrong_dev_sha(self):
        args = self.base_args()
        i = args.index("--expect-dev-sha256")
        args[i + 1] = "0" * 64
        proc = self.run_wrapper(args=args)
        self.assert_abort(proc, "SHA-256 mismatch")
        self.assertFalse(self.work_root.exists(), "input gate must fail before any build")

    def test_wrong_dev_count(self):
        args = self.base_args()
        i = args.index("--expect-dev-count")
        args[i + 1] = "999"
        proc = self.run_wrapper(args=args)
        self.assert_abort(proc, "row-count mismatch")
        self.assertFalse(self.work_root.exists())

    def test_sealed_path_refused(self):
        sealed = self.dir / "sample_heldout.tsv"
        sealed.write_bytes(self.dev.read_bytes())
        args = self.base_args()
        i = args.index("--dev-tsv")
        args[i + 1] = str(sealed)
        args[args.index("--expect-dev-sha256") + 1] = sha256_of(sealed)
        proc = self.run_wrapper(args=args)
        self.assert_abort(proc, "sealed/holdout path refused")
        self.assertFalse(self.work_root.exists())

    def test_production_overrides_refused(self):
        # No --synthetic: any override flag must be refused before any file access.
        for extra in (
            ["--ref", f"main={'1' * 40}"],
            ["--dev-tsv", str(self.dev)],
            ["--git-bin", self.git_bin],
            ["--repo", str(self.repo)],
            ["--work-root", str(self.work_root)],
            ["--expect-dev-sha256", self.dev_sha],
        ):
            with self.subTest(extra=extra):
                proc = self.run_wrapper(args=extra)
                self.assert_abort(proc, "production overrides refused")
                self.assertFalse(self.work_root.exists())

    def test_synthetic_requires_temp_fixtures(self):
        args = ["--synthetic", "--dev-tsv", "/usr/bin/false"]
        proc = self.run_wrapper(args=args)
        self.assert_abort(proc, "temp fixtures")

    def test_synthetic_requires_dev_tsv(self):
        proc = self.run_wrapper(args=["--synthetic"])
        self.assert_abort(proc, "requires --dev-tsv")

    def test_engine_failure(self):
        proc = self.run_wrapper(env={"FAKE_CARGO_ENGINE_FAIL": "1"})
        self.assert_abort(proc, "core tool failed")

    def test_tampered_output(self):
        base_env = {"FAKE_REAL_CORE_TOOL": str(CORE_PATH)}
        for mode, fragment in (("tamper", "binding mismatch"),
                               ("badjson", "not valid JSON"),
                               ("rc1", "core tool failed")):
            with self.subTest(mode=mode):
                self.work_root = self.dir / f"work-{mode}"  # fresh root per run
                proc = self.run_wrapper(extra=["--core-tool", self.fake_core],
                                        env={**base_env, "FAKE_CORE_MODE": mode})
                self.assert_abort(proc, fragment)

    def test_output_exists_refused(self):
        self.out_dir.mkdir()
        self.out_cal.write_bytes(b"old-content")
        proc = self.run_wrapper()
        self.assertEqual(proc.returncode, 2, msg=proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")
        self.assertIn("refusing to overwrite", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(self.out_cal.read_bytes(), b"old-content")  # untouched
        self.assertFalse(self.out_prov.exists())
        self.assertFalse(self.work_root.exists(), "refusal must happen before any build")

    def test_absent_tracked_lockfile_success(self):
        # The pinned refs carry NO tracked Cargo.lock (repo .gitignore); the
        # wrapper must generate one per disposable worktree and still succeed.
        # The fake cargo emulates `cargo build --locked` by refusing to build
        # without a Cargo.lock, so success proves generation happened first.
        proc = self.run_wrapper()
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        prov = json.loads(self.out_prov.read_text())
        self.assertTrue(prov["lockfile_preflight"]["all_byte_identical"])
        for rec in prov["refs"]:
            wt = Path(rec["worktree"])
            self.assertTrue((wt / "Cargo.lock").is_file(), msg=rec["label"])  # generated
            self.assertEqual(rec["generated_lockfile_sha256"], sha256_of(wt / "Cargo.lock"))
            self.assertEqual(rec["build_returncode"], 0)
            self.assertTrue(rec["post_generation_status_verified"])

    def test_generation_failure(self):
        proc = self.run_wrapper(env={"FAKE_CARGO_GENLOCK_FAIL": "1"})
        self.assert_abort(proc, "generate-lockfile failed")
        # preflight abort: no build logs and no target dirs may exist
        self.assertEqual(list(self.work_root.glob("build-*.log")), [])
        self.assertEqual(list(self.work_root.glob("target-*")), [])

    def test_nonidentical_lockfiles_abort_before_build(self):
        proc = self.run_wrapper(env={"FAKE_CARGO_LOCK_VARIANT": "1"})
        self.assert_abort(proc, "not byte-identical")
        # all lockfiles were generated (preflight) but NO build may have started
        self.assertEqual(len(list(self.work_root.glob("genlock-*.log"))), 3)
        self.assertEqual(list(self.work_root.glob("build-*.log")), [])
        self.assertEqual(list(self.work_root.glob("target-*")), [])

    def _status_of(self, worktree, env=None):
        full_env = dict(os.environ)
        if env:
            full_env.update(env)
        proc = subprocess.run([self.git_bin, "-C", str(worktree), "status", "--porcelain"],
                              capture_output=True, text=True, env=full_env)
        return proc.stdout

    def test_empty_ignored_status_success(self):
        # The real refs ignore Cargo.lock via .gitignore (line 8), so real
        # `git status --porcelain` after generation is normally EMPTY.  The
        # wrapper must accept empty status while staying fail-closed.
        proc = self.run_wrapper(env={"FAKE_GIT_IGNORE_LOCK": "1"})
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        prov = json.loads(self.out_prov.read_text())
        for rec in prov["refs"]:
            self.assertTrue(rec["post_generation_status_verified"], msg=rec["label"])
            # the fake git really reported an EMPTY (ignored) status post-generation
            self.assertEqual(
                self._status_of(Path(rec["worktree"]), env={"FAKE_GIT_IGNORE_LOCK": "1"}), ""
            )
        self.assertTrue(prov["lockfile_preflight"]["all_byte_identical"])

    def test_untracked_lockfile_status_success(self):
        # Default fake git reports the generated lockfile as untracked
        # (`?? Cargo.lock`); the wrapper must accept that status too.
        proc = self.run_wrapper()
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        prov = json.loads(self.out_prov.read_text())
        for rec in prov["refs"]:
            self.assertTrue(rec["post_generation_status_verified"], msg=rec["label"])
            self.assertEqual(self._status_of(Path(rec["worktree"])), "?? Cargo.lock\n")

    def test_unexpected_status_line_rejected(self):
        # Fail-closed: any status line other than empty / `?? Cargo.lock`
        # (here an unexpected untracked file) must abort before any build.
        proc = self.run_wrapper(env={"FAKE_GIT_EXTRA_UNTRACKED": "1"})
        self.assert_abort(proc, "after lockfile generation")
        self.assertEqual(list(self.work_root.glob("build-*.log")), [])

    def test_tracked_source_modified_during_generation(self):
        proc = self.run_wrapper(env={"FAKE_GIT_POSTGEN_EDIT": "1"})
        self.assert_abort(proc, "tracked source modified")
        self.assertEqual(list(self.work_root.glob("build-*.log")), [])

    def test_sealed_output_and_work_paths_refused(self):
        # Sealed-path refusal applies to output/work paths in ALL modes, not
        # just the dev TSV: sealed-named paths must abort rc2 with no outputs
        # and must not be created.
        cases = [
            ("--out-calibration-json", self.dir / "holdout_cal.json"),
            ("--out-provenance-json", self.dir / "sealed_prov.json"),
            ("--work-root", self.dir / "holdout_work"),
        ]
        for flag, path in cases:
            with self.subTest(flag=flag):
                args = self.base_args()
                args[args.index(flag) + 1] = str(path)
                proc = self.run_wrapper(args=args)
                self.assertEqual(proc.returncode, 2, msg=proc.stderr)
                self.assertEqual(proc.stdout.strip(), "")
                self.assertIn("sealed/holdout path refused", proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertFalse(self.out_cal.exists())
                self.assertFalse(self.out_prov.exists())
                self.assertFalse(path.exists(), "sealed-named path must not be created")
                self.assertFalse(self.work_root.exists())

    def test_toolchain_resolution_via_path(self):
        # Without --*-bin flags the wrapper resolves git/cargo/rustc on PATH
        # (shutil.which) and records absolute path + file SHA + the PATH used.
        env = {"PATH": str(self.bindir) + os.pathsep + os.environ.get("PATH", "")}
        proc = self.run_wrapper(args=self.base_args(include_bins=False), env=env)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        prov = json.loads(self.out_prov.read_text())
        tc = prov["toolchain"]
        self.assertTrue(tc["path_used"].startswith(str(self.bindir)))
        for name, fake in (("git", self.git_bin), ("cargo", self.cargo_bin), ("rustc", self.rustc_bin)):
            e = tc[name]
            self.assertEqual(e["resolved_path"], os.path.realpath(fake), msg=name)
            self.assertEqual(e["file_sha256"], sha256_of(fake), msg=name)

    def test_toolchain_resolution_fails_closed(self):
        proc = self.run_wrapper(args=self.base_args(include_bins=False), env={"PATH": ""})
        self.assert_abort(proc, "cannot resolve")
        self.assertFalse(self.work_root.exists())

    def test_rustup_proxy_honest_recording(self):
        # cargo resolves to a hardlink of the fake rustup proxy: the wrapper
        # must record the proxy honestly and best-effort resolve the actual
        # toolchain binary via `rustup which`.
        proxy = self.bindir / "cargo"
        proxy.unlink()
        os.link(self.fake_rustup, proxy)  # rustup proxies are hardlinks
        env = {
            "PATH": str(self.bindir) + os.pathsep + os.environ.get("PATH", ""),
            "FAKE_CARGO_REAL": self.fake_cargo_real,
            "FAKE_RUSTUP_WHICH_RESULT": str(proxy),
        }
        proc = self.run_wrapper(args=self.base_args(include_bins=False), env=env)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        prov = json.loads(self.out_prov.read_text())
        e = prov["toolchain"]["cargo"]
        self.assertTrue(e["rustup_proxy"])
        self.assertEqual(e["resolved_path"], os.path.realpath(proxy))
        self.assertEqual(e["file_sha256"], sha256_of(proxy))
        self.assertEqual(e["actual_toolchain_path"], str(proxy))
        self.assertEqual(e["actual_toolchain_file_sha256"], sha256_of(proxy))
        self.assertIn("proxy", e["rustup_proxy_note"])
        # git/rustc are regular files, not proxies
        self.assertFalse(prov["toolchain"]["git"]["rustup_proxy"])
        self.assertFalse(prov["toolchain"]["rustc"]["rustup_proxy"])

    def test_second_rename_failure_rolls_back(self):
        # Injected failure of the SECOND atomic rename: the already-renamed
        # calibration JSON must be rolled back so no unbound output remains.
        proc = self.run_wrapper(env={"CALIB_WRAPPER_TEST_FAIL_SECOND_RENAME": "1"})
        self.assertEqual(proc.returncode, 2, msg=proc.stderr)
        self.assertIn("injected", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.out_cal.exists(), "rolled back: no calibration JSON without binding")
        self.assertFalse(self.out_prov.exists())
        leftovers = list(self.out_dir.glob("*.tmp")) if self.out_dir.exists() else []
        self.assertEqual(leftovers, [])

    def test_second_write_failure_rolls_back(self):
        proc = self.run_wrapper(env={"CALIB_WRAPPER_TEST_FAIL_SECOND_WRITE": "1"})
        self.assertEqual(proc.returncode, 2, msg=proc.stderr)
        self.assertIn("injected", proc.stderr)
        self.assertFalse(self.out_cal.exists())
        self.assertFalse(self.out_prov.exists())
        leftovers = list(self.out_dir.glob("*.tmp")) if self.out_dir.exists() else []
        self.assertEqual(leftovers, [])

    def test_work_root_not_fresh(self):
        self.work_root.mkdir()
        proc = self.run_wrapper()
        self.assert_abort(proc, "work root exists")


if __name__ == "__main__":
    unittest.main()
