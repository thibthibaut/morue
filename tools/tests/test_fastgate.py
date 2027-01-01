#!/usr/bin/env python3
"""Synthetic tests for tools/fastgate.sh; no real engines or network."""
import hashlib, os, re, shlex, shutil, signal, subprocess, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FASTGATE = ROOT / "tools/fastgate.sh"
UV = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
TOKEN = "SYNTHETIC-TEST-NOT-A-GATE"

FAKE = r'''import os, sys, time

def arg(flag, default):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default

mode = os.environ.get("FAKE_MODE", "ok")
if mode == "child_fail":
    sys.stderr.write("synthetic child crash\n")
    raise SystemExit(3)
if mode == "slow":
    time.sleep(30)
fens = [x for x in open(arg("--start-fens", "")).read().splitlines() if x.strip()]
gpf, depth = int(arg("--games-per-fen", "2")), arg("--depth", "0")
n = len(fens) * gpf
results = ["win", "draw", "loss", "win", "draw", "loss"]
# games: [number, color, result, fen, detail, plies]; detail/plies fill the
# parenthetical and ply count of match.py's game-line format. Colors follow
# match.py's plan (colors reversed per pair within each start FEN).
games = []
for i in range(n):
    color = "white" if (i % gpf) % 2 == 0 else "black"
    games.append([i + 1, color, results[i % len(results)], i // gpf + 1, "synthetic", 10])
if mode == "partial": games[-1][2] = "error"
if mode == "denominator": games[-1][2] = "loss"
if mode == "coverage": games[-1][3] = 1
if mode == "color": games[-1][1] = "white" if games[-1][1] == "black" else "black"
if mode in ("engine_fault", "engine_fault_masked"):
    # match.py shows a non-self-play engine fault as a forfeit "loss" whose
    # parenthetical starts with "engine fault: " (read-only contract inspection).
    games[0][2] = "loss"
    games[0][4] = "engine fault: ValueError at ply 3: synthetic boom"
if mode == "multiline_exc":
    # An exception message containing a newline splits one game line in two.
    games[0][2] = "loss"
    games[0][4] = "engine fault: ValueError at ply 3: synthetic\nboom"
if mode == "contract":
    # SYNTHETIC contract fixture: line formats copied from read-only inspection
    # of tools/match.py. NOT captured from a real engine or match.py run.
    table = [
        ("white", "win", "checkmate", 23, 1),
        ("black", "loss", "checkmate", 31, 1),
        ("white", "draw", "ply cap", 250, 2),
        ("black", "win", "resignation", 47, 2),
        ("white", "loss", "tablebase", 12, 3),
        ("black", "loss", "seventyfive_moves", 101, 3),
    ]
    games = [[i + 1, c, r, fen, detail, plies]
             for i, (c, r, detail, plies, fen) in enumerate(table)]
shown = list(games)
if mode == "missing_game": shown = shown[:-1]
if mode == "extra_game": shown.append(shown[-1])
for i, color, result, fen, detail, plies in shown:
    print(f"game {i}/{n}: engine as {color}: {result} ({detail}), {plies} plies (start fen {fen})")
counts = {k: sum(g[2] == k for g in games) for k in ("win", "draw", "loss", "error")}
by = {c: {k: sum(g[1] == c and g[2] == k for g in games) for k in counts} for c in ("white", "black")}
label = f"depth {depth}" if mode != "movetime" else "movetime 100ms"
print(f"\nengine vs engine over {n} games ({label}): {counts['win']}W {counts['draw']}D {counts['loss']}L {counts['error']}E")
played = n - counts["error"] - (1 if mode == "denominator" else 0)
pts = counts["win"] + 0.5 * counts["draw"] + (1 if mode == "numerator" else 0)
pct = 100 * pts / played + (5.0 if mode == "percentage" else 0.0)
score = f"score: {pts}/{played} = {pct:.1f}%  (as white: {by['white']}, as black: {by['black']})"
if mode != "missing_score":
    print(score)
    if mode == "extra_score": print(score)
if mode == "unknown": print("unexpected output")
if mode in ("fault", "engine_fault"): sys.stderr.write("ENGINE ERRORS DETECTED: 1\n")
if mode == "stderr_noise": sys.stderr.write("synthetic warning\n")
raise SystemExit(1 if mode in ("fault", "engine_fault") else 0)
'''

UPTIME_LINUX = r'''#!/bin/bash
printf ' 12:00:01 up 1 day,  2:03,  1 user,  load average: %s, 0.50, 0.50\n' "${FAKE_LOAD1:-0.5}"
'''

FAKE_GIT_CLEAN = r'''#!/bin/bash
while test $# -gt 0; do case "$1" in -C) shift 2;; *) break;; esac; done
case "${1:-}" in
  rev-parse) printf '0123456789abcdef0123456789abcdef01234567\n'; exit 0;;
  status) exit 0;;
  *) exit 0;;
esac
'''

FAKE_GIT_FAIL = r'''#!/bin/bash
printf 'fake git failure\n' >&2
exit 1
'''

FAKE_GIT_STATUS_FAIL = r'''#!/bin/bash
while test $# -gt 0; do case "$1" in -C) shift 2;; *) break;; esac; done
case "${1:-}" in
  rev-parse) printf '0123456789abcdef0123456789abcdef01234567\n'; exit 0;;
  status) printf 'fake git status failure\n' >&2; exit 1;;
  *) exit 0;;
esac
'''

FAKE_GIT_DIRTY = r'''#!/bin/bash
while test $# -gt 0; do case "$1" in -C) shift 2;; *) break;; esac; done
case "${1:-}" in
  rev-parse) printf '0123456789abcdef0123456789abcdef01234567\n'; exit 0;;
  status) printf ' M tools/match.py\n'; exit 0;;
  *) exit 0;;
esac
'''

class FastgateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fastgate-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "bin").mkdir(); (self.tmp / "evidence").mkdir()
        self.a = self.tmp / "a"; self.b = self.tmp / "b"
        self.a.write_text("fake A"); self.b.write_text("fake B")
        self.fens = self.tmp / "fens"; self.fens.write_text("fen one\nfen two\nfen three\n")
        self.fake = self.tmp / "fake_match.py"; self.fake.write_text(FAKE)
        uptime = self.tmp / "bin/uptime"
        uptime.write_text("#!/bin/bash\nprintf ' 12:00 up 1 day, load averages: %s 0.5 0.5\\n' \"${FAKE_LOAD1:-0.5}\"\n")
        ps = self.tmp / "bin/ps"
        ps.write_text("#!/bin/bash\nprintf 'PID COMM ARGS\\n'\nif test \"${FAKE_COMPETING:-0}\" = 1; then printf '123 cargo cargo build\\n'; fi\n")
        uptime.chmod(0o755); ps.chmod(0o755)
        # Stub git like uptime/ps: the gate's provenance/clean-tree checks run
        # against a controlled default (clean), so the suite is hermetic and
        # passes regardless of the real worktree state. Git-failure tests
        # overwrite this stub with their own variants.
        self.write_bin("git", FAKE_GIT_CLEAN)

    def command(self, mode="ok", args=None, env_extra=None, token=True):
        env = os.environ.copy()
        env.update({
            "PATH": str(self.tmp / "bin") + os.pathsep + env["PATH"],
            "TMPDIR": str(self.tmp / "evidence"),
            "FASTGATE_LOCK": str(self.tmp / "lock"),
            "FASTGATE_PYTHON": f"{UV} run --no-project python",
            "PY_RUNNER": f"{UV} run --no-project python {self.fake}",
            "FAKE_MODE": mode,
        })
        if token: env["FASTGATE_TOKEN"] = TOKEN
        else: env.pop("FASTGATE_TOKEN", None)
        if env_extra:
            for k, v in env_extra.items():
                if v is None: env.pop(k, None)
                else: env[k] = v
        cmd = ["bash", str(FASTGATE)] + (args or [str(self.a), str(self.b), "5", str(self.fens)])
        return cmd, env

    def run_gate(self, mode="ok", args=None, env_extra=None, token=True):
        cmd, env = self.command(mode, args, env_extra, token)
        proc = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=20)
        match = re.search(r"FASTGATE evidence dir: (.*)", proc.stdout)
        evidence = Path(match.group(1)) if match else None
        return proc, evidence, env

    def assertRejected(self, mode, args=None, env=None, token=True):
        proc, evidence, _ = self.run_gate(mode, args, env, token)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("FASTGATE total:", proc.stdout)
        self.assertIsNotNone(evidence)
        self.assertTrue((evidence / "report.txt").exists())
        self.assertTrue((evidence / "exit.status").exists())
        return proc, evidence

    def write_bin(self, name, content):
        p = self.tmp / "bin" / name
        p.write_text(content)
        p.chmod(0o755)
        return p

    def test_success_and_provenance(self):
        proc, evidence, _ = self.run_gate()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"FASTGATE total: 3(?:\.0)?/6 = 50\.0%")
        self.assertIn("games=6/6, faults=0, denominator exact", proc.stdout)
        report = (evidence / "report.txt").read_text()
        for text in ("token=REDACTED", "source_head=", "expected_games=6",
                     "host_before_load1=0.5", "host_after_load1=0.5", "child_status=0",
                     "validator_status=0", "status=PASS", "match_argv="):
            self.assertIn(text, report)
        m = re.search(r"token_sha256=([0-9a-f]{64})", report)
        self.assertIsNotNone(m, report)
        self.assertEqual(m.group(1), hashlib.sha256(TOKEN.encode()).hexdigest())
        # The raw token must not leak into any evidence file or gate output.
        for p in sorted(evidence.iterdir()):
            if p.is_file():
                self.assertNotIn(TOKEN, p.read_text(), str(p))
        self.assertNotIn(TOKEN, proc.stdout)
        self.assertNotIn(TOKEN, proc.stderr)
        self.assertEqual((evidence / "match.status").read_text().strip(), "0")
        self.assertEqual((evidence / "exit.status").read_text().strip(), "0")
        self.assertFalse((self.tmp / "lock").exists())

    def test_child_failure_preserves_evidence_without_aggregate(self):
        proc, evidence = self.assertRejected("child_fail")
        self.assertEqual((evidence / "match.status").read_text().strip(), "3")
        self.assertIn("synthetic child crash", (evidence / "match.stderr").read_text())
        self.assertIn("child_status=3", (evidence / "report.txt").read_text())

    def test_error_games_and_partial_denominators_are_rejected(self):
        for mode in ("partial", "denominator"):
            with self.subTest(mode=mode):
                proc, evidence = self.assertRejected(mode)
                self.assertIn("validation:", (evidence / "validate.err").read_text())

    def test_record_count_and_mode_validation(self):
        for mode in ("missing_score", "extra_score", "missing_game", "extra_game", "movetime", "unknown"):
            with self.subTest(mode=mode): self.assertRejected(mode)

    def test_coverage_color_and_score_validation(self):
        for mode in ("coverage", "color", "numerator"):
            with self.subTest(mode=mode): self.assertRejected(mode)

    def test_faults_and_stderr_are_rejected(self):
        for mode in ("fault", "stderr_noise"):
            with self.subTest(mode=mode): self.assertRejected(mode)

    def test_arguments_token_and_lock(self):
        base = [str(self.a), str(self.b), "5", str(self.fens)]
        for args, token in ((base[:2] + ["0"] + base[3:], True),
                            (base[:2] + ["00"] + base[3:], True),
                            (base + ["2"], True), (base + ["1", "1"], True),
                            (base, False)):
            with self.subTest(args=args, token=token): self.assertRejected("ok", args, token=token)
        (self.tmp / "lock").mkdir()
        self.assertRejected("ok")
        self.assertTrue((self.tmp / "lock").exists(), "someone else's lock must not be removed")

    def test_host_gates(self):
        self.assertRejected("ok", env={"FAKE_LOAD1": "2.0"})
        self.assertRejected("ok", env={"FAKE_COMPETING": "1"})
        self.assertRejected("ok", env={"FAKE_LOAD1": "garbage"})

    def test_interruption_preserves_evidence(self):
        cmd, env = self.command("slow")
        proc = subprocess.Popen(cmd, env=env, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, start_new_session=True)
        try:
            first = proc.stdout.readline()
            match = re.search(r"FASTGATE evidence dir: (.*)", first)
            self.assertIsNotNone(match, first)
            evidence = Path(match.group(1))
            deadline = time.monotonic() + 5
            while not (evidence / "match.stdout").exists():
                self.assertLess(time.monotonic(), deadline, "child did not start")
                time.sleep(0.02)
            os.killpg(proc.pid, signal.SIGTERM)
            proc.communicate(timeout=10)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue((evidence / "report.txt").exists())
        self.assertTrue((evidence / "exit.status").exists())
        self.assertFalse((self.tmp / "lock").exists())

    def test_even_gpf_above_two_accepted(self):
        base = [str(self.a), str(self.b), "5", str(self.fens)]
        for gpf, games in (("4", 12), ("6", 18)):
            with self.subTest(gpf=gpf):
                proc, evidence, _ = self.run_gate("ok", args=base + ["1", gpf])
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn(f"games={games}/{games}, faults=0", proc.stdout)
                report = (evidence / "report.txt").read_text()
                self.assertIn(f"expected_games={games}", report)
                self.assertIn("status=PASS", report)

    def test_blank_fen_rows(self):
        mixed = self.tmp / "fens_mixed"
        mixed.write_text("fen one\n\nfen two\n   \nfen three\n")
        proc, evidence, _ = self.run_gate("ok", args=[str(self.a), str(self.b), "5", str(mixed)])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        report = (evidence / "report.txt").read_text()
        self.assertIn("expected_games=6", report)
        self.assertIn("expected_fens=3", report)
        blank = self.tmp / "fens_blank"
        blank.write_text("\n  \n\n")
        proc, evidence = self.assertRejected("ok", args=[str(self.a), str(self.b), "5", str(blank)])
        self.assertIn("no nonempty rows", (evidence / "report.txt").read_text())
        empty = self.tmp / "fens_empty"
        empty.write_text("")
        self.assertRejected("ok", args=[str(self.a), str(self.b), "5", str(empty)])

    def test_max_plies_parser(self):
        base = [str(self.a), str(self.b), "5", str(self.fens)]
        for bad in ("abc", "0", "-3", " 250", "2.5"):
            with self.subTest(max_plies=bad):
                proc, evidence = self.assertRejected("ok", args=base, env={"MAX_PLIES": bad})
                self.assertIn("MAX_PLIES must be a positive integer",
                              (evidence / "report.txt").read_text())
        proc, evidence, _ = self.run_gate("ok", args=base, env_extra={"MAX_PLIES": "300"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("--max-plies 300", (evidence / "report.txt").read_text())

    def test_percentage_mismatch_rejected(self):
        proc, evidence = self.assertRejected("percentage")
        self.assertIn("score percentage mismatch", (evidence / "validate.err").read_text())

    def test_engine_fault_fixtures(self):
        # Realistic match.py behavior: forfeit loss line + stderr notice + exit 1.
        proc, evidence = self.assertRejected("engine_fault")
        self.assertEqual((evidence / "match.status").read_text().strip(), "1")
        self.assertIn("ENGINE ERRORS DETECTED: 1", (evidence / "match.stderr").read_text())
        self.assertIn("child_status=1", (evidence / "report.txt").read_text())
        # Masked variant (clean stderr, exit 0): only the validator's
        # parenthetical check can catch it — defense in depth.
        proc, evidence = self.assertRejected("engine_fault_masked")
        self.assertIn("engine-fault game at 1", (evidence / "validate.err").read_text())

    def test_multiline_exception_fixture(self):
        proc, evidence = self.assertRejected("multiline_exc")
        err = (evidence / "validate.err").read_text()
        self.assertTrue("unknown output line" in err or "unparseable game line" in err, err)

    def test_synthetic_contract_fixture(self):
        """Line formats copied from read-only tools/match.py inspection.

        NOT a real-output capture: no engine and no match.py was executed."""
        proc, evidence, _ = self.run_gate("contract")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("FASTGATE total: 2.5/6 = 41.7%", proc.stdout)
        self.assertIn("games=6/6, faults=0", proc.stdout)
        self.assertIn("status=PASS", (evidence / "report.txt").read_text())

    def test_git_failure_is_explicit_and_fail_closed(self):
        self.write_bin("git", FAKE_GIT_FAIL)
        proc, evidence = self.assertRejected("ok")
        report = (evidence / "report.txt").read_text()
        self.assertIn("git rev-parse HEAD failed", report)
        self.assertNotIn("status=PASS", report)

    def test_git_status_failure_is_explicit(self):
        self.write_bin("git", FAKE_GIT_STATUS_FAIL)
        proc, evidence = self.assertRejected("ok")
        report = (evidence / "report.txt").read_text()
        self.assertIn("git status failed", report)
        self.assertNotIn("status=PASS", report)

    def test_dirty_worktree_rejected(self):
        self.write_bin("git", FAKE_GIT_DIRTY)
        proc, evidence = self.assertRejected("ok")
        report = (evidence / "report.txt").read_text()
        self.assertIn("source worktree must be clean", report)
        self.assertIn(" M tools/match.py", report)
        self.assertNotIn("status=PASS", report)

    def test_linux_uptime_format(self):
        self.write_bin("uptime", UPTIME_LINUX)
        proc, evidence, _ = self.run_gate("ok", env_extra={"FAKE_LOAD1": "0.5"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("host_before_load1=0.5", (evidence / "report.txt").read_text())
        self.assertRejected("ok", env={"FAKE_LOAD1": "2.0"})

    def test_uv_discovered_on_path(self):
        # Fake uv on PATH: strips --with (no dependency resolution/network) and
        # delegates to the real uv, proving fastgate's PATH-first discovery.
        self.write_bin("uv", f'''#!/bin/bash
set -e
out=()
while test $# -gt 0; do
  case "$1" in
    --with) shift 2 ;;
    run) out+=("run" "--no-project"); shift ;;
    *) out+=("$1"); shift ;;
  esac
done
exec {shlex.quote(UV)} "${{out[@]}}"
''')
        cmd, env = self.command("ok", env_extra={"FASTGATE_PYTHON": None})
        proc = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        match = re.search(r"FASTGATE evidence dir: (.*)", proc.stdout)
        self.assertIsNotNone(match, proc.stdout)
        evidence = Path(match.group(1))
        self.assertIn("status=PASS", (evidence / "report.txt").read_text())

    def test_missing_validator_interpreter_fails_closed(self):
        cmd, env = self.command("ok", env_extra={
            "FASTGATE_PYTHON": f"{self.tmp}/no-such-uv run --no-project python"})
        proc = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=20)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("FASTGATE total:", proc.stdout)
        match = re.search(r"FASTGATE evidence dir: (.*)", proc.stdout)
        self.assertIsNotNone(match, proc.stdout)
        evidence = Path(match.group(1))
        report = (evidence / "report.txt").read_text()
        self.assertIn("validator_status=127", report)
        self.assertIn("output validation failed", report)
        self.assertNotIn("status=PASS", report)


if __name__ == "__main__":
    unittest.main()
