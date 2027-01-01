#!/usr/bin/env python3
"""Synthetic fake-UCI tests for the E7b G1 suite tooling (PR #24 review round 2).

These tests use a FAKE UCI engine (a tiny Python script generated into a
temporary directory) — no real engine, no build, no screen. They verify:
- g1_run_d6.py startup handshake, token-based info/bestmove parsing, and
  that any missing/malformed result or process error exits NONZERO;
- make_g1_public_suite.py normalization/reversal round-trip and the
  pair-wise python-chess validation filter (skipped if python-chess is
  unavailable; run via `uv run --with python-chess` to include them).

Run:  python3 experiments/e7b/test_g1_tooling.py -v
      (or: uv run --with python-chess python3 experiments/e7b/test_g1_tooling.py -v)
All temporaries are cleaned up via tempfile.TemporaryDirectory; fake engine
processes are always terminated by the driver's close()/kill path.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVER = os.path.join(HERE, 'g1_run_d6.py')
GENERATOR = os.path.join(HERE, 'make_g1_public_suite.py')

FAKE_ENGINE = textwrap.dedent('''\
    #!/usr/bin/env python3
    import os, sys, time
    mode = os.environ.get("FAKE_UCI_MODE", "ok")
    if mode == "crash_on_start":
        os._exit(1)
    fen = ""
    for line in sys.stdin:
        line = line.strip()
        if line == "uci":
            if mode == "nohandshake":
                continue  # never answer -> handshake timeout/EOF path
            print("id name fake"); print("uciok"); sys.stdout.flush()
        elif line == "isready":
            print("readyok"); sys.stdout.flush()
        elif line.startswith("position"):
            fen = line
        elif line.startswith("go"):
            if mode == "crash":
                os._exit(1)
            if mode == "slow":
                time.sleep(30)
            if mode == "eof":
                os._exit(0)  # close stdout without bestmove
            if mode == "noinfo":
                print("bestmove e2e4"); sys.stdout.flush(); continue
            if mode == "badinfo":
                print("info depth x score cp 5 nodes 10")
            elif mode == "nonodes":
                print("info depth 6 score cp 5")
            elif mode == "mate":
                print("info depth 6 score mate 3 nodes 50")
            else:
                print("info depth 6 score cp 42 nodes 100")
            if mode == "badbestmove":
                print("bestmove zz")
            else:
                print("bestmove e2e4")
            sys.stdout.flush()
        elif line == "quit":
            sys.exit(0)
    ''')

# well-formed 6-field FENs used as suite lines (shape-valid; the fake engine
# does not care about legality)
FEN_A = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
FEN_B = "4k3/8/8/8/8/8/8/4K3 b - - 0 1"
LEGAL_FEN = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
LEGAL_FEN_REV = "4k3/8/8/8/8/8/8/4K3 b - - 0 1"
ILLEGAL_FEN = "8/8/8/8/8/8/4K3/4k3 w - - 0 1"          # adjacent kings
ILLEGAL_FEN_REV = "8/8/8/8/8/8/4k3/4K3 b - - 0 1"      # adjacent kings


def write_fake_engine(dirpath):
    path = os.path.join(dirpath, 'fake_uci.py')
    with open(path, 'w') as fh:
        fh.write(FAKE_ENGINE)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def run_driver(engine, suite_lines, extra_args=(), mode='ok', timeout=60):
    """Run the driver as a subprocess against the fake engine."""
    with tempfile.TemporaryDirectory() as td:
        suite = os.path.join(td, 'suite.fens')
        out = os.path.join(td, 'out.tsv')
        with open(suite, 'w') as fh:
            fh.write('\n'.join(suite_lines) + '\n')
        env = dict(os.environ, FAKE_UCI_MODE=mode)
        cmd = [sys.executable, DRIVER, '--engine', engine, '--suite', suite,
               '--out', out, '--timeout', '2'] + list(extra_args)
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env,
                              timeout=timeout)
        log = open(out).read() if os.path.exists(out) else None
        return proc, log


class DriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.engine = write_fake_engine(cls._td.name)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def test_ok_cp_rows(self):
        proc, log = run_driver(self.engine, [FEN_A, FEN_B], mode='ok')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = [l for l in log.splitlines() if l and not l.startswith('fen\t')]
        self.assertEqual(len(rows), 2)
        for row in rows:
            parts = row.split('\t')
            self.assertEqual(parts[1], '6')          # depth
            self.assertEqual(parts[2], 'cp')          # score kind
            self.assertEqual(parts[3], '42')          # score
            self.assertEqual(parts[4], '100')         # nodes
            self.assertEqual(parts[5], 'e2e4')        # bestmove

    def test_mate_row(self):
        proc, log = run_driver(self.engine, [FEN_A], mode='mate')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        row = [l for l in log.splitlines() if l and not l.startswith('fen\t')][0]
        parts = row.split('\t')
        self.assertEqual(parts[2], 'mate')
        self.assertEqual(parts[3], '3')

    def test_missing_info_exits_nonzero(self):
        proc, log = run_driver(self.engine, [FEN_A], mode='noinfo')
        self.assertNotEqual(proc.returncode, 0)
        data_rows = [l for l in (log or '').splitlines()
                     if l and not l.startswith('fen\t')]
        self.assertEqual(data_rows, [])  # no silent row written

    def test_malformed_info_depth_exits_nonzero(self):
        proc, _ = run_driver(self.engine, [FEN_A], mode='badinfo')
        self.assertNotEqual(proc.returncode, 0)

    def test_missing_nodes_exits_nonzero(self):
        proc, _ = run_driver(self.engine, [FEN_A], mode='nonodes')
        self.assertNotEqual(proc.returncode, 0)

    def test_malformed_bestmove_exits_nonzero(self):
        proc, _ = run_driver(self.engine, [FEN_A], mode='badbestmove')
        self.assertNotEqual(proc.returncode, 0)

    def test_engine_crash_exits_nonzero(self):
        proc, _ = run_driver(self.engine, [FEN_A], mode='crash')
        self.assertNotEqual(proc.returncode, 0)

    def test_engine_eof_exits_nonzero(self):
        proc, _ = run_driver(self.engine, [FEN_A], mode='eof')
        self.assertNotEqual(proc.returncode, 0)

    def test_timeout_exits_nonzero(self):
        proc, _ = run_driver(self.engine, [FEN_A], mode='slow', timeout=30)
        self.assertNotEqual(proc.returncode, 0)

    def test_startup_crash_exits_nonzero(self):
        proc, _ = run_driver(self.engine, [FEN_A], mode='crash_on_start')
        self.assertNotEqual(proc.returncode, 0)

    def test_malformed_suite_line_exits_nonzero(self):
        proc, _ = run_driver(self.engine, ['not a fen at all'], mode='ok')
        self.assertEqual(proc.returncode, 2)

    def test_bad_engine_path_exits_nonzero(self):
        proc, _ = run_driver('/nonexistent/engine', [FEN_A], mode='ok')
        self.assertNotEqual(proc.returncode, 0)


class ParseUnitTests(unittest.TestCase):
    """Direct unit tests of the driver's token-based parsers."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location('g1_run_d6', DRIVER)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_parse_info_cp(self):
        d, kind, score, nodes = self.mod.parse_info(
            'info depth 6 score cp 35 nodes 12345')
        self.assertEqual((d, kind, score, nodes), (6, 'cp', 35, 12345))

    def test_parse_info_mate(self):
        d, kind, score, nodes = self.mod.parse_info(
            'info depth 4 score mate -3 nodes 500')
        self.assertEqual((d, kind, score, nodes), (4, 'mate', -3, 500))

    def test_parse_info_extra_tokens(self):
        d, kind, score, nodes = self.mod.parse_info(
            'info depth 6 seldepth 9 score cp -20 nodes 77 nps 1234')
        self.assertEqual((d, kind, score, nodes), (6, 'cp', -20, 77))

    def test_parse_info_missing_depth(self):
        with self.assertRaises(self.mod.EngineError):
            self.mod.parse_info('info score cp 5 nodes 10')

    def test_parse_info_missing_nodes(self):
        with self.assertRaises(self.mod.EngineError):
            self.mod.parse_info('info depth 6 score cp 5')

    def test_parse_info_bad_integer(self):
        with self.assertRaises(self.mod.EngineError):
            self.mod.parse_info('info depth x score cp 5 nodes 10')

    def test_parse_info_bad_kind(self):
        with self.assertRaises(self.mod.EngineError):
            self.mod.parse_info('info depth 6 score bananas 5 nodes 10')

    def test_parse_info_zero_depth(self):
        with self.assertRaises(self.mod.EngineError):
            self.mod.parse_info('info depth 0 score cp 5 nodes 10')

    def test_parse_bestmove_ok(self):
        self.assertEqual(self.mod.parse_bestmove('bestmove e2e4'), 'e2e4')
        self.assertEqual(self.mod.parse_bestmove('bestmove e7e8q'), 'e7e8q')
        self.assertEqual(self.mod.parse_bestmove('bestmove 0000'), '0000')

    def test_parse_bestmove_malformed(self):
        for bad in ('bestmove', 'bestmove zz', 'bestmove e2e4 extra',
                    'info bestmove e2e4', 'bestmove e9e4'):
            with self.assertRaises(self.mod.EngineError, msg=bad):
                self.mod.parse_bestmove(bad)


class GeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location('make_g1', GENERATOR)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_reverse_roundtrip(self):
        keys = [
            ('4k3/8/8/8/8/8/8/4K3', 'w', '-', '-'),
            ('r3k2r/8/8/8/8/8/8/R3K2R', 'w', 'KQkq', '-'),
            ('4k3/8/8/8/8/8/4P3/4K3', 'b', 'Kq', 'e3'),
            ('4k3/8/8/8/8/8/4p3/4K3', 'w', '-', 'd6'),
        ]
        for k in keys:
            self.assertEqual(self.mod.reverse_key(self.mod.reverse_key(k)), k)

    def test_norm_key_canonicalizes_castling_and_drops_counters(self):
        k1 = self.mod.norm_key('4k3/8/8/8/8/8/8/4K3 w qk - 3 17')
        k2 = self.mod.norm_key('4k3/8/8/8/8/8/8/4K3 w kq - 0 1')
        self.assertEqual(k1, k2)
        self.assertEqual(k1[2], 'kq')

    def _run_generator(self, tree_files, extra_args=()):
        with tempfile.TemporaryDirectory() as td:
            tree = os.path.join(td, 'tree')
            os.makedirs(tree)
            for rel, content in tree_files.items():
                path = os.path.join(tree, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'w') as fh:
                    fh.write(content)
            out = os.path.join(td, 'suite.fens')
            rej = os.path.join(td, 'rejected.fens')
            cmd = [sys.executable, GENERATOR, '--tree', tree, '--out', out,
                   '--rejected-out', rej] + list(extra_args)
            proc = subprocess.run(cmd, capture_output=True, text=True)
            report = json.loads(proc.stdout) if proc.returncode == 0 else None
            lines = open(out).read().splitlines() if os.path.exists(out) else []
            rejected = (open(rej).read().splitlines()
                        if os.path.exists(rej) else [])
            return proc, report, lines, rejected

    def test_unvalidated_keeps_illegal_pair(self):
        # documents the rejected 484-row draft behavior: without
        # --validate-pairs, illegal positions are emitted (base + reverse)
        k = self.mod.norm_key(ILLEGAL_FEN)
        pair = [self.mod.canon(k), self.mod.canon(self.mod.reverse_key(k))]
        doc = '`' + '` `'.join(pair) + '`\n'
        proc, report, lines, _ = self._run_generator({'doc.md': doc})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(lines), 2)
        self.assertEqual(sorted(lines), sorted(pair))

    def test_validate_pairs_filters_illegal_pair(self):
        try:
            import chess  # noqa: F401
        except ImportError:
            self.skipTest('python-chess not available')
        kl = self.mod.norm_key(LEGAL_FEN)
        ki = self.mod.norm_key(ILLEGAL_FEN)
        legal_pair = [self.mod.canon(kl), self.mod.canon(self.mod.reverse_key(kl))]
        illegal_pair = [self.mod.canon(ki), self.mod.canon(self.mod.reverse_key(ki))]
        doc = '`' + '` `'.join(legal_pair + illegal_pair) + '`\n'
        proc, report, lines, rejected = self._run_generator(
            {'doc.md': doc}, extra_args=('--validate-pairs',))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(lines), 2, lines)          # only the legal pair
        self.assertEqual(sorted(lines), sorted(legal_pair))
        self.assertEqual(len(rejected), 2)               # the illegal pair
        self.assertEqual(sorted(rejected), sorted(illegal_pair))
        v = report['validation']
        self.assertEqual(v['pairs_total'], 2)
        self.assertEqual(v['pairs_kept'], 1)
        self.assertEqual(v['pairs_dropped'], 1)
        self.assertEqual(v['rows_dropped'], 2)
        self.assertTrue(v['python_chess_version'])

    def test_validate_pairs_requires_chess(self):
        # without python-chess importable in a bare interpreter the flag
        # must fail loudly (tested only when chess is absent)
        try:
            import chess  # noqa: F401
            self.skipTest('python-chess is available in this environment')
        except ImportError:
            pass
        doc = f'`{LEGAL_FEN}`\n'
        proc, report, lines, _ = self._run_generator(
            {'doc.md': doc}, extra_args=('--validate-pairs',))
        self.assertNotEqual(proc.returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
