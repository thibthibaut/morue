#!/usr/bin/env python3
"""Synthetic tests for tools/fastgate.sh; no real engines or network."""
import os, re, shutil, signal, subprocess, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FASTGATE = ROOT / "tools/fastgate.sh"
UV = shutil.which("uv") or str(Path.home() / ".local/bin/uv")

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
games = []
for i in range(n):
    games.append([i + 1, "white" if i % 2 == 0 else "black", results[i % len(results)], i // gpf + 1])
if mode == "partial": games[-1][2] = "error"
if mode == "denominator": games[-1][2] = "loss"
if mode == "coverage": games[-1][3] = 1
if mode == "color": games[-1][1] = "white" if games[-1][1] == "black" else "black"
shown = list(games)
if mode == "missing_game": shown = shown[:-1]
if mode == "extra_game": shown.append(shown[-1])
for i, color, result, fen in shown:
    print(f"game {i}/{n}: engine as {color}: {result} (synthetic), 10 plies (start fen {fen})")
counts = {k: sum(g[2] == k for g in games) for k in ("win", "draw", "loss", "error")}
by = {c: {k: sum(g[1] == c and g[2] == k for g in games) for k in counts} for c in ("white", "black")}
label = f"depth {depth}" if mode != "movetime" else "movetime 100ms"
print(f"\nengine vs engine over {n} games ({label}): {counts['win']}W {counts['draw']}D {counts['loss']}L {counts['error']}E")
played = n - counts["error"] - (1 if mode == "denominator" else 0)
pts = counts["win"] + 0.5 * counts["draw"] + (1 if mode == "numerator" else 0)
score = f"score: {pts}/{played} = {100 * pts / played:.1f}%  (as white: {by['white']}, as black: {by['black']})"
if mode != "missing_score":
    print(score)
    if mode == "extra_score": print(score)
if mode == "unknown": print("unexpected output")
if mode == "fault": sys.stderr.write("ENGINE ERRORS DETECTED: 1\n")
if mode == "stderr_noise": sys.stderr.write("synthetic warning\n")
raise SystemExit(1 if mode == "fault" else 0)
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
        if token: env["FASTGATE_TOKEN"] = "SYNTHETIC-TEST-NOT-A-GATE"
        else: env.pop("FASTGATE_TOKEN", None)
        if env_extra: env.update(env_extra)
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

    def test_success_and_provenance(self):
        proc, evidence, _ = self.run_gate()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"FASTGATE total: 3(?:\.0)?/6 = 50\.0%")
        self.assertIn("games=6/6, faults=0, denominator exact", proc.stdout)
        report = (evidence / "report.txt").read_text()
        for text in ("SYNTHETIC-TEST-NOT-A-GATE", "source_head=", "expected_games=6",
                     "host_before_load1=0.5", "host_after_load1=0.5", "child_status=0",
                     "validator_status=0", "status=PASS", "match_argv="):
            self.assertIn(text, report)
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


if __name__ == "__main__":
    unittest.main()
