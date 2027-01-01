#!/usr/bin/env python3
"""Synthetic fake-UCI tests for the E7b G1 suite tooling (PR #24 review).

These tests use a FAKE UCI engine (a tiny Python script generated into a
temporary directory) — no real engine, no build, no screen. They verify:
- g1_run_d6.py startup handshake, token-based info/bestmove parsing, and
  that any missing/malformed result or process error exits NONZERO;
- round-3 fail-closed guards: info string/stale board, depth 0, terminal
  bestmove 0000, and success-only completion sentinel behavior;
- make_g1_public_suite.py normalization/reversal round-trip, pair-wise
  python-chess validation, and the no-legal-move terminal filter (skipped
  if python-chess is unavailable).

Run:  python3 experiments/e7b/test_g1_tooling.py -v
      ~/.local/bin/uv run --with python-chess==1.999 \\
          python3 experiments/e7b/test_g1_tooling.py -v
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
    go_count = 0
    for line in sys.stdin:
        line = line.strip()
        if line == "uci":
            if mode == "nohandshake":
                continue  # never answer -> handshake timeout/EOF path
            print("id name fake"); print("uciok"); sys.stdout.flush()
        elif line == "isready":
            print("readyok"); sys.stdout.flush()
        elif line.startswith("position"):
            if mode == "infostring":
                # stale-board fail-open demo: reject the FEN, keep the OLD
                # board, and print info string (morue behavior on reject)
                print("info string position: rejected fen (keeping old board)")
                sys.stdout.flush()
                continue
            fen = line
        elif line.startswith("go"):
            go_count += 1
            if mode == "crash":
                os._exit(1)
            if mode == "crash2" and go_count >= 2:
                os._exit(1)  # crash on the SECOND search -> partial log
            if mode == "slow":
                time.sleep(30)
            if mode == "eof":
                os._exit(0)  # close stdout without bestmove
            if mode == "terminal":
                # Reach the bestmove 0000 guard with an otherwise valid
                # depth>=1 info line; depth-0 rejection is tested separately.
                print("info depth 6 score cp 0 nodes 1")
                print("bestmove 0000"); sys.stdout.flush(); continue
            if mode == "depth0":
                print("info depth 0 score cp 0 nodes 0")
                print("bestmove e2e4"); sys.stdout.flush(); continue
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
    """Run the driver as a subprocess against the fake engine.

    Returns (proc, log_text, suite_sha256) — the suite sha is computed
    inside the temp dir before cleanup so sentinel assertions can check it.
    """
    import hashlib
    with tempfile.TemporaryDirectory() as td:
        suite = os.path.join(td, 'suite.fens')
        out = os.path.join(td, 'out.tsv')
        suite_bytes = ('\n'.join(suite_lines) + '\n').encode()
        with open(suite, 'wb') as fh:
            fh.write(suite_bytes)
        suite_sha = hashlib.sha256(suite_bytes).hexdigest()
        env = dict(os.environ, FAKE_UCI_MODE=mode)
        cmd = [sys.executable, DRIVER, '--engine', engine, '--suite', suite,
               '--out', out, '--timeout', '2'] + list(extra_args)
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env,
                              timeout=timeout)
        if os.path.exists(out):
            with open(out) as fh:
                log = fh.read()
        else:
            log = None
        return proc, log, suite_sha


class DriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.engine = write_fake_engine(cls._td.name)
        import hashlib
        with open(cls.engine, 'rb') as fh:
            cls.engine_sha = hashlib.sha256(fh.read()).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def test_ok_cp_rows(self):
        proc, log, _ = run_driver(self.engine, [FEN_A, FEN_B], mode='ok')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = [l for l in log.splitlines() if l and not l.startswith('fen\t')
                and not l.startswith('#')]
        self.assertEqual(len(rows), 2)
        for row in rows:
            parts = row.split('\t')
            self.assertEqual(parts[1], '6')          # depth
            self.assertEqual(parts[2], 'cp')          # score kind
            self.assertEqual(parts[3], '42')          # score
            self.assertEqual(parts[4], '100')         # nodes
            self.assertEqual(parts[5], 'e2e4')        # bestmove

    def test_mate_row(self):
        proc, log, _ = run_driver(self.engine, [FEN_A], mode='mate')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        row = [l for l in log.splitlines() if l and not l.startswith('fen\t')
               and not l.startswith('#')][0]
        parts = row.split('\t')
        self.assertEqual(parts[2], 'mate')
        self.assertEqual(parts[3], '3')

    def test_success_sentinel_present_and_correct(self):
        # master ruling: success-only completion sentinel with row count +
        # suite SHA + engine SHA + depth, so partial TSVs cannot be compared
        proc, log, suite_sha = run_driver(self.engine, [FEN_A, FEN_B], mode='ok')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = log.splitlines()
        sentinels = [l for l in lines if l.startswith('# G1-D6-COMPLETE')]
        self.assertEqual(len(sentinels), 1, log)
        sent = sentinels[0]
        self.assertIn('rows=2', sent)
        self.assertIn(f'suite_sha256={suite_sha}', sent)
        self.assertIn(f'engine_sha256={self.engine_sha}', sent)
        self.assertIn('depth=6', sent)
        self.assertEqual(lines[-1], sent)  # sentinel is the final line

    def test_missing_info_exits_nonzero(self):
        proc, log, _ = run_driver(self.engine, [FEN_A], mode='noinfo')
        self.assertNotEqual(proc.returncode, 0)
        data_rows = [l for l in (log or '').splitlines()
                     if l and not l.startswith('fen\t') and not l.startswith('#')]
        self.assertEqual(data_rows, [])  # no silent row written
        self.assertNotIn('G1-D6-COMPLETE', log or '')

    def test_malformed_info_depth_exits_nonzero(self):
        proc, _, _ = run_driver(self.engine, [FEN_A], mode='badinfo')
        self.assertNotEqual(proc.returncode, 0)

    def test_missing_nodes_exits_nonzero(self):
        proc, _, _ = run_driver(self.engine, [FEN_A], mode='nonodes')
        self.assertNotEqual(proc.returncode, 0)

    def test_malformed_bestmove_exits_nonzero(self):
        proc, _, _ = run_driver(self.engine, [FEN_A], mode='badbestmove')
        self.assertNotEqual(proc.returncode, 0)

    def test_engine_crash_exits_nonzero(self):
        proc, _, _ = run_driver(self.engine, [FEN_A], mode='crash')
        self.assertNotEqual(proc.returncode, 0)

    def test_engine_eof_exits_nonzero(self):
        proc, _, _ = run_driver(self.engine, [FEN_A], mode='eof')
        self.assertNotEqual(proc.returncode, 0)

    def test_timeout_exits_nonzero(self):
        proc, _, _ = run_driver(self.engine, [FEN_A], mode='slow', timeout=30)
        self.assertNotEqual(proc.returncode, 0)

    def test_startup_crash_exits_nonzero(self):
        proc, _, _ = run_driver(self.engine, [FEN_A], mode='crash_on_start')
        self.assertNotEqual(proc.returncode, 0)

    def test_malformed_suite_line_exits_nonzero(self):
        proc, _, _ = run_driver(self.engine, ['not a fen at all'], mode='ok')
        self.assertEqual(proc.returncode, 2)

    def test_bad_engine_path_exits_nonzero(self):
        proc, _, _ = run_driver('/nonexistent/engine', [FEN_A], mode='ok')
        self.assertNotEqual(proc.returncode, 0)

    def test_info_string_is_fatal_stale_board_guard(self):
        # master ruling regression test: morue prints `info string` when it
        # rejects a FEN and leaves the OLD board; the driver must fail
        # closed instead of searching the stale board and writing a row.
        proc, log, _ = run_driver(self.engine, [FEN_A, FEN_B], mode='infostring')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('info string', proc.stderr)
        data_rows = [l for l in (log or '').splitlines()
                     if l and not l.startswith('fen\t') and not l.startswith('#')]
        self.assertEqual(data_rows, [])          # no row for the stale board
        self.assertNotIn('G1-D6-COMPLETE', log or '')

    def test_terminal_bestmove_0000_is_fatal(self):
        # master ruling: terminal nodes are undefined for the d6 cp/nps
        # gate; terminal pairs are excluded from the suite, and any that
        # slips through must fail the driver even with a valid depth>=1
        # info line before bestmove 0000.
        proc, log, _ = run_driver(self.engine, [FEN_A], mode='terminal')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('terminal', proc.stderr.lower())
        self.assertIn('0000', proc.stderr)
        self.assertNotIn('G1-D6-COMPLETE', log or '')

    def test_depth_zero_info_is_fatal(self):
        # Strict depth>=1 driver semantics remain in force independently
        # of the terminal-bestmove guard.
        proc, log, _ = run_driver(self.engine, [FEN_A], mode='depth0')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('depth 0', proc.stderr)
        self.assertNotIn('G1-D6-COMPLETE', log or '')

    def test_crash_mid_run_leaves_no_success_sentinel(self):
        # master ruling: a crash must leave NO success marker, so a partial
        # TSV cannot be compared as complete
        proc, log, _ = run_driver(self.engine, [FEN_A, FEN_B], mode='crash2')
        self.assertNotEqual(proc.returncode, 0)
        data_rows = [l for l in (log or '').splitlines()
                     if l and not l.startswith('fen\t') and not l.startswith('#')]
        self.assertEqual(len(data_rows), 1)       # only the first search completed
        self.assertNotIn('G1-D6-COMPLETE', log or '')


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

    def _run_generator(self, tree_files, extra_args=(), terminal_out=False):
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
            term = os.path.join(td, 'terminal.fens')
            cmd = [sys.executable, GENERATOR, '--tree', tree, '--out', out,
                   '--rejected-out', rej] + list(extra_args)
            if terminal_out:
                cmd += ['--terminal-out', term]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            report = json.loads(proc.stdout) if proc.returncode == 0 else None

            def read_lines(path):
                if not os.path.exists(path):
                    return []
                with open(path) as fh:
                    return fh.read().splitlines()

            lines = read_lines(out)
            rejected = read_lines(rej)
            term_lines = read_lines(term)
            return proc, report, lines, rejected, term_lines

    def test_unvalidated_keeps_illegal_pair(self):
        # documents the rejected 484-row draft behavior: without
        # --validate-pairs, illegal positions are emitted (base + reverse)
        k = self.mod.norm_key(ILLEGAL_FEN)
        pair = [self.mod.canon(k), self.mod.canon(self.mod.reverse_key(k))]
        doc = '`' + '` `'.join(pair) + '`\n'
        proc, report, lines, _rej, _term = self._run_generator({'doc.md': doc})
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
        proc, report, lines, rejected, _term = self._run_generator(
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

    def test_exclude_terminal_definition(self):
        # master ruling + reviewer definition trap: filter ONLY no-legal-move
        # positions (checkmate/stalemate); NEVER is_game_over(), which would
        # also drop insufficient-material positions (KBvK has legal moves).
        try:
            import chess
        except ImportError:
            self.skipTest('python-chess not available')
        MATE_FEN = "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"   # checkmate, no legal moves
        KBVK_FEN = "4k3/8/8/8/8/8/8/2B1K3 w - - 0 1"  # KBvK: insufficient
        # material but HAS legal moves -> must be PRESERVED
        km = self.mod.norm_key(MATE_FEN)
        kk = self.mod.norm_key(KBVK_FEN)
        mate_pair = [self.mod.canon(km), self.mod.canon(self.mod.reverse_key(km))]
        kbvk_pair = [self.mod.canon(kk), self.mod.canon(self.mod.reverse_key(kk))]
        doc = '`' + '` `'.join(mate_pair + kbvk_pair) + '`\n'
        proc, report, lines, rejected, term_lines = self._run_generator(
            {'doc.md': doc},
            extra_args=('--validate-pairs', '--exclude-terminal'),
            terminal_out=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        t = report['terminal']
        self.assertEqual(t['pairs_dropped_terminal'], 1)   # the mate pair
        self.assertEqual(t['rows_dropped_terminal'], 2)
        self.assertEqual(sorted(term_lines), sorted(mate_pair))
        self.assertEqual(len(lines), 2)                     # KBvK pair KEPT
        self.assertEqual(sorted(lines), sorted(kbvk_pair))
        # definition trap check: is_game_over() would have dropped KBvK too
        self.assertTrue(chess.Board(KBVK_FEN).is_game_over())
        self.assertTrue(any(chess.Board(KBVK_FEN).legal_moves))
        self.assertFalse(any(chess.Board(MATE_FEN).legal_moves))
        self.assertIn('not any(board.legal_moves)', t['definition'])

    def test_validate_pairs_requires_chess(self):
        # without python-chess importable in a bare interpreter the flag
        # must fail loudly (tested only when chess is absent)
        try:
            import chess  # noqa: F401
            self.skipTest('python-chess is available in this environment')
        except ImportError:
            pass
        doc = f'`{LEGAL_FEN}`\n'
        proc, report, lines, _rej, _term = self._run_generator(
            {'doc.md': doc}, extra_args=('--validate-pairs',))
        self.assertNotEqual(proc.returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
