#!/usr/bin/env python3
"""Synthetic tests for tools/make_panel_exclusions.py.

Run from the repository root:

    uv run --no-project python tests/test_make_panel_exclusions.py

or with the stdlib unittest runner:

    uv run --no-project python -m unittest discover -s tests -v

All fixtures are synthetic (temporary directories); no real worktree, no
sealed data, and no engine execution is involved.
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))

import make_panel_exclusions as mpe  # noqa: E402

STARTPOS6 = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
STARTPOS4 = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"
KPK6 = "4k3/8/4K3/8/4P3/8/8/8 w - - 0 1"
KPK4 = "4k3/8/4K3/8/4P3/8/8/8 w - -"
EMPTYK6 = "8/8/8/8/8/8/8/8 w - - 0 1"
EMPTYK4 = "8/8/8/8/8/8/8/8 w - -"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestValidationPrimitives(unittest.TestCase):
    """Strict FEN board syntax validation."""

    def test_valid_boards(self):
        self.assertTrue(mpe.valid_board("8/8/8/8/8/8/8/8"))
        self.assertTrue(mpe.valid_board(STARTPOS4.split(" ")[0]))
        self.assertTrue(mpe.valid_board("r3k2r/8/8/8/8/8/8/R3K2R"))
        self.assertTrue(mpe.valid_board("7k/8/8/8/8/8/8/KNN5"))

    def test_invalid_boards(self):
        # wrong rank count
        self.assertFalse(mpe.valid_board("8/8/8/8/8/8/8"))
        self.assertFalse(mpe.valid_board("8/8/8/8/8/8/8/8/8"))
        # rank sums != 8
        self.assertFalse(mpe.valid_board("PPPPPPPPP/8/8/8/8/8/8/8"))  # 9 squares
        self.assertFalse(mpe.valid_board("PPP/8/8/8/8/8/8/8"))        # 3 squares
        # invalid digits / chars
        self.assertFalse(mpe.valid_board("9/8/8/8/8/8/8/8"))
        self.assertFalse(mpe.valid_board("0/8/8/8/8/8/8/8"))
        self.assertFalse(mpe.valid_board("x7/8/8/8/8/8/8/8"))
        self.assertFalse(mpe.valid_board("8/8/8/8/8/8/8/"))
        # empty rank
        self.assertFalse(mpe.valid_board("8//8/8/8/8/8/8"))

    def test_field_validators(self):
        self.assertTrue(mpe.valid_side("w"))
        self.assertTrue(mpe.valid_side("b"))
        self.assertFalse(mpe.valid_side("x"))
        self.assertFalse(mpe.valid_side("W"))
        self.assertTrue(mpe.valid_castling("-"))
        self.assertTrue(mpe.valid_castling("KQkq"))
        self.assertFalse(mpe.valid_castling("X"))
        self.assertFalse(mpe.valid_castling("KK"))   # duplicate right
        self.assertFalse(mpe.valid_castling("K-"))
        self.assertTrue(mpe.valid_ep("-"))
        self.assertTrue(mpe.valid_ep("e3"))
        self.assertTrue(mpe.valid_ep("a6"))
        self.assertFalse(mpe.valid_ep("zz"))
        self.assertFalse(mpe.valid_ep("e9"))
        self.assertFalse(mpe.valid_ep("i3"))
        self.assertTrue(mpe.valid_counters("0", "1"))
        self.assertFalse(mpe.valid_counters("x", "1"))
        self.assertFalse(mpe.valid_counters("0", "1x"))

    def test_canonical_castling(self):
        self.assertEqual(mpe.canonical_castling("-"), "-")
        self.assertEqual(mpe.canonical_castling("KQkq"), "KQkq")
        self.assertEqual(mpe.canonical_castling("qK"), "Kq")
        self.assertEqual(mpe.canonical_castling("qk"), "kq")


class TestCrlfStripping(unittest.TestCase):
    """CRLF/CR line endings are stripped before extraction and output."""

    def test_normalize_newlines(self):
        self.assertEqual(mpe.normalize_newlines("a\r\nb\rc\n"), "a\nb\nc\n")
        self.assertEqual(mpe.normalize_newlines("no change\n"), "no change\n")

    def test_crlf_source_file_harvests_identically(self):
        with tempfile.TemporaryDirectory() as tmp:
            wt = os.path.join(tmp, "wt")
            lf = os.path.join(wt, "src", "main.rs")
            crlf = os.path.join(wt, "src", "other.rs")
            os.makedirs(os.path.dirname(lf))
            body = 'let fen = "%s";\n' % KPK6
            with open(lf, "wb") as fh:
                fh.write(body.encode("utf-8"))
            with open(crlf, "wb") as fh:
                fh.write(body.replace("\n", "\r\n").encode("utf-8"))
            lf_fens = set()
            crlf_fens = set()
            for path, acc in ((lf, lf_fens), (crlf, crlf_fens)):
                with open(path, "rb") as fh:
                    text = mpe.normalize_newlines(fh.read().decode("utf-8"))
                for ex in mpe.iter_extracted_strings(text):
                    acc.update(f for f, _ in mpe.candidate_fens(ex.value).fens)
            self.assertEqual(lf_fens, {KPK4})
            self.assertEqual(crlf_fens, {KPK4})

    def test_multiline_string_across_crlf_boundary(self):
        # a quoted string spanning a CRLF line break normalizes cleanly
        text = 'let fen = "8/8/8/8/8/8/8/8 w -\r\n- 0 1";\r\n'
        text = mpe.normalize_newlines(text)
        fens = []
        for ex in mpe.iter_extracted_strings(text):
            fens.extend(f for f, _ in mpe.candidate_fens(ex.value).fens)
        self.assertIn(EMPTYK4, fens)

    def test_crlf_v1_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            v1 = os.path.join(tmp, "v1.fen")
            with open(v1, "wb") as fh:
                fh.write((KPK4 + "\r\n" + STARTPOS4 + "\r\n").encode("utf-8"))
            data = mpe.load_v1(v1)
            self.assertEqual(data.unique, sorted({KPK4, STARTPOS4}))
            self.assertEqual(data.lines, 2)


class TestFourFieldNormalization(unittest.TestCase):
    """Candidates normalize to exactly four fields."""

    def fen_of(self, value):
        return [f for f, _ in mpe.candidate_fens(value).fens]

    def test_six_field_drops_counters(self):
        self.assertEqual(self.fen_of(STARTPOS6), [STARTPOS4])
        self.assertEqual(self.fen_of(KPK6), [KPK4])

    def test_four_field_kept(self):
        self.assertEqual(self.fen_of(STARTPOS4), [STARTPOS4])

    def test_two_field_padded(self):
        self.assertEqual(self.fen_of("k7/8/8/8/8/8/8/K7 w"), ["k7/8/8/8/8/8/8/K7 w - -"])
        self.assertEqual(self.fen_of("k7/8/8/8/8/8/8/K7 b"), ["k7/8/8/8/8/8/8/K7 b - -"])

    def test_whitespace_collapsed(self):
        self.assertEqual(self.fen_of("  %s   w   KQkq  -  0   1 " % STARTPOS4.split(" ")[0]),
                         [STARTPOS4])
        self.assertEqual(self.fen_of("k7/8/8/8/8/8/8/K7\tw"), ["k7/8/8/8/8/8/8/K7 w - -"])

    def test_castling_canonicalized(self):
        # both the canonical and the original non-canonical form are emitted
        board = STARTPOS4.split(" ")[0]
        self.assertEqual(sorted(self.fen_of("%s w qK - 0 1" % board)),
                         sorted(["%s w Kq -" % board, "%s w qK -" % board]))

    def test_turn_placeholder_expands_both_sides(self):
        value = '4k3/8/8/3N4/4P3/8/8/4K3 {turn} - - 0 1'
        self.assertEqual(sorted(self.fen_of(value)), [
            "4k3/8/8/3N4/4P3/8/8/4K3 b - -",
            "4k3/8/8/3N4/4P3/8/8/4K3 w - -",
        ])

    def test_window_fallback_harvests_embedded_fen(self):
        value = "position fen 4k3/8/8/8/8/8/4r3/R3K3 b - - 0 1 moves e2e1"
        result = mpe.candidate_fens(value)
        self.assertEqual([f for f, _ in result.fens],
                         ["4k3/8/8/8/8/8/4r3/R3K3 b - -"])
        self.assertEqual(result.fens[0][1], "window-6")

    def test_window_fallback_accepts_fen_with_trailing_words(self):
        # a valid FEN followed by extra words still yields the FEN (window rule)
        value = STARTPOS6 + " extra words here"
        result = mpe.candidate_fens(value)
        self.assertEqual([f for f, _ in result.fens], [STARTPOS4])
        self.assertEqual(result.fens[0][1], "window-6")

    def test_every_output_has_four_fields(self):
        for value in (STARTPOS6, STARTPOS4, "k7/8/8/8/8/8/8/K7 w", EMPTYK6):
            for fen, _route in mpe.candidate_fens(value).fens:
                self.assertEqual(len(fen.split(" ")), 4, fen)


class TestStrictRejection(unittest.TestCase):
    """Non-FEN strings and invalid FENs are strictly rejected."""

    # No board-shaped token (loose class is piece letters + digits 1-8, exactly
    # 8 ranks): skipped at the pre-filter (rejection is None).
    NON_FEN_LIKE = [
        "hello world",
        "position fen garbage",
        "~/ws/morue-e3{a,b,c}",
        "https://example.com/a/b/c",
        "8/8/8/8/8/8/8 w - - 0 1",            # 7 ranks: not board-shaped
        "8/8/8/8/8/8/8/8/8 w - - 0 1",        # 9 ranks: not board-shaped
        "9/8/8/8/8/8/8/8 w - - 0 1",          # digit 9 outside loose class
        "0/8/8/8/8/8/8/8 w - - 0 1",          # digit 0 outside loose class
        "x7/8/8/8/8/8/8/8 w - - 0 1",         # 'x' outside loose class
    ]

    # Board-shaped token present but the candidate is invalid.
    REJECTED = [
        "PPPPPPPPP/8/8/8/8/8/8/8 w - - 0 1",  # rank sum 9
        "PPP/8/8/8/8/8/8/8 w - - 0 1",        # rank sum 3
        "8/8/8/8/8/8/8/8 x - - 0 1",          # bad side
        "8/8/8/8/8/8/8/8 w X - 0 1",          # bad castling
        "8/8/8/8/8/8/8/8 w KK - 0 1",         # duplicate castling right
        "8/8/8/8/8/8/8/8 w - zz 0 1",         # bad en passant
        "8/8/8/8/8/8/8/8 w - e9 0 1",         # bad en passant rank
        "8/8/8/8/8/8/8/8",                    # board only, no side
        "k7/8/8/8/8/8/8/K7 x",                # two-field, bad side
        "k7/8/8/8/8/8/8/K7 w -",              # three fields unsupported
    ]

    def test_non_fen_like_strings_yield_nothing(self):
        for value in self.NON_FEN_LIKE:
            with self.subTest(value=value):
                result = mpe.candidate_fens(value)
                self.assertEqual(result.fens, [])
                self.assertIsNone(result.rejection)  # skipped at pre-filter
                tokens = mpe.collapse_whitespace(value).split(" ")
                self.assertFalse(mpe.is_fen_like(tokens))

    def test_rejected_strings_yield_no_fens(self):
        for value in self.REJECTED:
            with self.subTest(value=value):
                result = mpe.candidate_fens(value)
                self.assertEqual(result.fens, [])

    def test_rejection_categories_are_classified(self):
        cats = {mpe.candidate_fens(v).rejection for v in self.REJECTED}
        self.assertNotIn(None, cats)
        self.assertIn("invalid_board", cats)
        self.assertIn("invalid_side", cats)
        self.assertIn("invalid_castling", cats)
        self.assertIn("invalid_ep", cats)
        self.assertIn("board_only_no_side", cats)

    def test_non_fen_like_strings_skipped_by_prefilter(self):
        # no board-shaped token -> not even a candidate
        for value in ("hello world", "a/b/c", "1/2/3/4"):
            tokens = mpe.collapse_whitespace(value).split(" ")
            self.assertFalse(mpe.is_fen_like(tokens))


class TestExtractorKindIndependence(unittest.TestCase):
    """One string kind's span must never swallow another kind's span."""

    def test_prose_apostrophes_do_not_swallow_backtick_fen(self):
        text = (
            "term**: KNNvK evaluates **28** (reviewer's\n"
            "note) and (`7k/8/8/8/8/8/8/KNN5 w - - 0 1`) must hold; don't stop.\n"
        )
        kinds = {}
        for ex in mpe.iter_extracted_strings(text):
            kinds.setdefault(ex.kind, []).append(ex.value)
        backticks = kinds.get("backtick", [])
        self.assertIn("7k/8/8/8/8/8/8/KNN5 w - - 0 1", backticks)

    def test_single_quoted_fen_extracted(self):
        text = "counterexample FENs 'k7/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w' (fires)"
        values = [ex.value for ex in mpe.iter_extracted_strings(text)
                 if ex.kind == "squote"]
        self.assertIn("k7/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w", values)

    def test_fenced_block_yielded_as_fence(self):
        text = "before\n```\n%s\n```\nafter `inline` done\n" % KPK6
        spans = [(ex.kind, ex.value) for ex in mpe.iter_extracted_strings(text)]
        fences = [v for k, v in spans if k == "fence"]
        self.assertEqual(len(fences), 1)
        self.assertIn(KPK6, fences[0])
        # the fenced FEN is still harvestable through the fence string
        fens = []
        for kind, value in spans:
            fens.extend(f for f, _ in mpe.candidate_fens(value).fens)
        self.assertIn(KPK4, fens)

    def test_rust_raw_string(self):
        text = 'let re = r#"^%s$"#;' % STARTPOS4.split(" ")[0]
        values = [ex.value for ex in mpe.iter_extracted_strings(text)
                  if ex.kind == "raw"]
        self.assertEqual(values, ["^%s$" % STARTPOS4.split(" ")[0]])

    def test_escaped_quote_inside_dquote(self):
        text = 'let s = "say \\"hi\\" %s";' % KPK6
        values = [ex.value for ex in mpe.iter_extracted_strings(text)
                  if ex.kind == "dquote"]
        self.assertEqual(len(values), 1)
        self.assertIn(KPK6, values[0])

    def test_line_numbers_reported(self):
        text = "line one\n\nlet fen = \"%s\";\n" % KPK6
        lines = [ex.line for ex in mpe.iter_extracted_strings(text)
                 if ex.kind == "dquote"]
        self.assertEqual(lines, [3])


class TestV1SupersetRegression(unittest.TestCase):
    """Explicit v1-subset regression tests: every v1 key survives verbatim."""

    def _build(self, tmp, v1_bytes, files=None):
        v1 = os.path.join(tmp, "v1.fen")
        with open(v1, "wb") as fh:
            fh.write(v1_bytes)
        wt = os.path.join(tmp, "wt")
        os.makedirs(wt, exist_ok=True)
        for rel, content in (files or {}).items():
            path = os.path.join(wt, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(content.encode("utf-8"))
        out = os.path.join(tmp, "out.fen")
        manifest = os.path.join(tmp, "manifest.json")
        summary = mpe.build(v1_path=v1, worktrees=[wt], out_path=out,
                            manifest_path=manifest)
        with open(out, "rb") as fh:
            out_bytes = fh.read()
        with open(manifest, "rb") as fh:
            man = json.load(fh)
        return summary, out_bytes, man

    def test_v1_keys_preserved_verbatim_with_irregular_whitespace(self):
        # v1 lines with double spaces, a tab, and leading/trailing spaces must
        # survive byte-verbatim; none may be substituted by a collapsed form.
        board = STARTPOS4.split(" ")[0]
        tricky = [
            KPK4,                                   # normal line (no risk)
            "%s  w KQkq -" % board,                 # double space before side
            EMPTYK4.replace(" w", "  w", 1),         # double space before side
            "k7/8/8/8/8/8/8/K7\tw - -",             # tab between fields
            "  4k3/8/8/8/8/8/8/R3K3 w - -",         # leading spaces
            "4k3/8/8/8/8/8/8/R3K3 b - - ",          # trailing space
        ]
        v1_bytes = ("\n".join(tricky) + "\n").encode("utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            summary, out_bytes, man = self._build(tmp, v1_bytes)
            out_lines = [l for l in out_bytes.decode("utf-8").split("\n") if l != ""]
            for key in tricky:
                self.assertIn(key, out_lines, "v1 key not preserved verbatim: %r" % key)
            self.assertEqual(summary["missing_v1"], 0)
            self.assertEqual(man["output"]["missing_v1"], 0)
            self.assertTrue(man["output"]["v1_subset_verified"])
            # the collapsed forms are NOT substituted for the originals
            self.assertNotIn(STARTPOS4, out_lines)
            self.assertNotIn(EMPTYK4, out_lines)
            # audit reports the identity-risk lines (all but the normal one)
            pres = man["inputs"]["v1"]["preservation"]
            self.assertEqual(pres["whitespace_identity_risk_lines"], len(tricky) - 1)
            self.assertTrue(pres["mode"].startswith("verbatim"))

    def test_crlf_v1_preserves_key_identity(self):
        v1_bytes = (KPK4 + "\r\n" + STARTPOS4 + "\r\n").encode("utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            summary, out_bytes, man = self._build(tmp, v1_bytes)
            out_lines = out_bytes.decode("utf-8").splitlines()
            self.assertIn(KPK4, out_lines)
            self.assertIn(STARTPOS4, out_lines)
            self.assertNotIn(b"\r", out_bytes)
            self.assertEqual(summary["missing_v1"], 0)
            self.assertEqual(man["inputs"]["v1"]["preservation"]["crlf_lines_stripped"], 2)

    def test_check_superset_helper(self):
        self.assertEqual(mpe.check_superset(["a", "b"], ["a", "b", "c"]), [])
        self.assertEqual(mpe.check_superset(["a", "b"], ["a", "c"]), ["b"])
        self.assertEqual(mpe.check_superset([], ["a"]), [])

    def test_build_fails_loudly_if_superset_would_break(self):
        # the union structurally guarantees the superset; this test verifies
        # the enforcement wiring: build() must raise if check_superset ever
        # reports a missing v1 key (e.g. after a future regression).
        with tempfile.TemporaryDirectory() as tmp:
            v1 = os.path.join(tmp, "v1.fen")
            with open(v1, "wb") as fh:
                fh.write((KPK4 + "\n").encode("utf-8"))
            wt = os.path.join(tmp, "wt")
            os.makedirs(wt)
            original = mpe.check_superset
            mpe.check_superset = lambda a, b: ["missing-key"]
            try:
                with self.assertRaises(SystemExit):
                    mpe.build(v1_path=v1, worktrees=[wt],
                              out_path=os.path.join(tmp, "o.fen"),
                              manifest_path=os.path.join(tmp, "m.json"))
            finally:
                mpe.check_superset = original


class TestBothFormsCanonicalization(unittest.TestCase):
    """Canonicalization emits both original and canonical forms."""

    def test_noncanonical_castling_emits_both_forms(self):
        board = STARTPOS4.split(" ")[0]
        result = mpe.candidate_fens("%s w qK - 0 1" % board)
        fens = sorted(f for f, _ in result.fens)
        self.assertEqual(fens, ["%s w Kq -" % board, "%s w qK -" % board])
        self.assertIn("castling_original_form_kept:qK", result.events)

    def test_canonical_castling_emits_single_form(self):
        result = mpe.candidate_fens(STARTPOS6)
        self.assertEqual([f for f, _ in result.fens], [STARTPOS4])

    def test_placeholder_emits_both_turns_not_placeholder(self):
        result = mpe.candidate_fens("4k3/8/8/3N4/4P3/8/8/4K3 {turn} - - 0 1")
        fens = sorted(f for f, _ in result.fens)
        self.assertEqual(fens, [
            "4k3/8/8/3N4/4P3/8/8/4K3 b - -",
            "4k3/8/8/3N4/4P3/8/8/4K3 w - -",
        ])
        self.assertIn("turn_placeholder_expanded:{turn}", result.events)


class TestDedupAndSort(unittest.TestCase):
    """Deduplication and deterministic codepoint sorting."""

    def _build(self, tmp, v1_lines, files):
        v1 = os.path.join(tmp, "v1.fen")
        with open(v1, "wb") as fh:
            fh.write(("\n".join(v1_lines) + "\n").encode("utf-8"))
        wt = os.path.join(tmp, "wt")
        for rel, content in files.items():
            path = os.path.join(wt, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(content.encode("utf-8"))
        out = os.path.join(tmp, "out.fen")
        manifest = os.path.join(tmp, "manifest.json")
        summary = mpe.build(v1_path=v1, worktrees=[wt], out_path=out,
                            manifest_path=manifest)
        with open(out, "rb") as fh:
            out_bytes = fh.read()
        with open(manifest, "rb") as fh:
            manifest_bytes = fh.read()
        return summary, out_bytes, manifest_bytes

    def test_dedup_across_sources_and_v1(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = {
                "src/main.rs": 'let a = "%s";\nlet b = "%s";\n' % (KPK6, KPK6),
                "tools/x.py": 'FEN = "%s"\n' % KPK6,
                "docs.md": "see `%s` and `%s`\n" % (KPK4, STARTPOS4),
            }
            summary, out_bytes, _ = self._build(tmp, [KPK4], files)
            lines = out_bytes.decode("utf-8").splitlines()
            # KPK4 appears in v1 and in three source files -> exactly once
            self.assertEqual(lines.count(KPK4), 1)
            self.assertEqual(lines.count(STARTPOS4), 1)
            self.assertEqual(summary["out_count"], 2)
            self.assertEqual(summary["harvested_already_in_v1"], 1)
            self.assertEqual(summary["added_beyond_v1"], 1)

    def test_v1_duplicate_lines_collapsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary, out_bytes, _ = self._build(tmp, [KPK4, KPK4, STARTPOS4], {})
            self.assertEqual(summary["v1_lines"], 3)
            self.assertEqual(summary["v1_unique"], 2)
            self.assertEqual(summary["out_count"], 2)

    def test_output_sorted_codepoint_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            fens = [STARTPOS4, KPK4, EMPTYK4, "k7/8/8/8/8/8/8/K7 w - -"]
            files = {"src/main.rs": "".join('let f = "%s 0 1";\n' % f for f in fens)}
            _summary, out_bytes, _ = self._build(tmp, [], files)
            lines = out_bytes.decode("utf-8").splitlines()
            self.assertEqual(lines, sorted(lines))
            self.assertEqual(lines, sorted(fens))

    def test_deterministic_across_runs_and_file_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            files_a = {
                "src/main.rs": 'let a = "%s";\n' % KPK6,
                "tools/x.py": 'FEN = "%s"\n' % STARTPOS6,
                "docs.md": "`k7/8/8/8/8/8/8/K7 w`\n",
            }
            files_b = {  # same content, created in a different order
                "docs.md": "`k7/8/8/8/8/8/8/K7 w`\n",
                "tools/x.py": 'FEN = "%s"\n' % STARTPOS6,
                "src/main.rs": 'let a = "%s";\n' % KPK6,
            }
            s1, out1, man1 = self._build(tmp, [EMPTYK4], files_a)
            s2, out2, man2 = self._build(tmp, [EMPTYK4], files_b)
            self.assertEqual(out1, out2)
            self.assertEqual(s1["out_sha256"], s2["out_sha256"])
            self.assertEqual(s1["out_sha256"], sha256_bytes(out1))
            self.assertEqual(man1, man2)
            # and a third run is byte-identical again
            s3, out3, man3 = self._build(tmp, [EMPTYK4], files_a)
            self.assertEqual(out1, out3)
            self.assertEqual(man1, man3)

    def test_output_uses_lf_and_trailing_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            _s, out_bytes, _ = self._build(tmp, [KPK4], {})
            self.assertNotIn(b"\r", out_bytes)
            self.assertTrue(out_bytes.endswith(b"\n"))
            self.assertEqual(out_bytes, (KPK4 + "\n").encode("utf-8"))


class TestEndToEndFixture(unittest.TestCase):
    """Full build over a synthetic worktree with known expected output."""

    def test_fixture_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            v1 = os.path.join(tmp, "v1.fen")
            with open(v1, "wb") as fh:
                fh.write((EMPTYK4 + "\n" + STARTPOS4 + "\n").encode("utf-8"))
            wt = os.path.join(tmp, "wt")
            os.makedirs(os.path.join(wt, "src"))
            os.makedirs(os.path.join(wt, "tools"))
            os.makedirs(os.path.join(wt, "experiments", "e1"))
            with open(os.path.join(wt, "src", "main.rs"), "wb") as fh:
                fh.write((
                    'let ok = "%s";\n' % KPK6 +
                    'let ok2 = "%s";\n' % STARTPOS6 +
                    # negative tests: strictly rejected
                    'let bad = "8/8/8/8/8/8/8/8 x - - 0 1";\n' +
                    'let bad2 = "PPPPPPPPP/8/8/8/8/8/8/8 w - - 0 1";\n' +
                    'let tpl = "4k3/8/8/3N4/4P3/8/8/4K3 {turn} - - 0 1";\n' +
                    'let uci = "position fen 4k3/8/8/8/8/8/4r3/R3K3 b - - 0 1 moves e2e1";\n'
                ).encode("utf-8"))
            with open(os.path.join(wt, "tools", "gen.py"), "wb") as fh:
                fh.write(('SUITE = ["%s", "%s"]\n' % (KPK6, EMPTYK6)).encode("utf-8"))
            with open(os.path.join(wt, "notes.md"), "wb") as fh:
                fh.write(("pin `k7/8/8/8/8/8/8/K7 w` and `%s`\n" % KPK4).encode("utf-8"))
            with open(os.path.join(wt, "experiments", "e1", "log.md"), "wb") as fh:
                fh.write(("board-only `8/8/8/8/8/8/8/R7` rejected\n").encode("utf-8"))
            # binary extension skipped
            with open(os.path.join(wt, "tools", "table.rtbw"), "wb") as fh:
                fh.write(b"\x00\x01\x02")

            out = os.path.join(tmp, "out.fen")
            manifest = os.path.join(tmp, "manifest.json")
            summary = mpe.build(v1_path=v1, worktrees=[wt], out_path=out,
                                manifest_path=manifest)

            expected = sorted({
                EMPTYK4, STARTPOS4,                       # from v1
                KPK4,                                     # src + tools + docs
                "4k3/8/8/3N4/4P3/8/8/4K3 w - -",          # placeholder w
                "4k3/8/8/3N4/4P3/8/8/4K3 b - -",          # placeholder b
                "4k3/8/8/8/8/8/4r3/R3K3 b - -",           # window fallback
                "k7/8/8/8/8/8/8/K7 w - -",                # 2-field padding
            })
            with open(out, "rb") as fh:
                out_bytes = fh.read()
            self.assertEqual(out_bytes.decode("utf-8").splitlines(), expected)
            self.assertEqual(summary["out_count"], len(expected))
            self.assertEqual(summary["out_sha256"], sha256_bytes(out_bytes))
            self.assertEqual(summary["v1_unique"], 2)
            # STARTPOS4 and EMPTYK4 are harvested and already present in v1
            self.assertEqual(summary["harvested_already_in_v1"], 2)
            self.assertEqual(summary["added_beyond_v1"], len(expected) - 2)
            self.assertEqual(summary["missing_v1"], 0)

            with open(manifest, "rb") as fh:
                man = json.load(fh)
            self.assertEqual(man["output"]["count"], len(expected))
            self.assertEqual(man["output"]["sha256"], sha256_bytes(out_bytes))
            self.assertEqual(man["output"]["added_beyond_v1"], len(expected) - 2)
            self.assertEqual(man["output"]["missing_v1"], 0)
            self.assertTrue(man["output"]["v1_subset_verified"])
            self.assertEqual(man["inputs"]["v1"]["unique_lines"], 2)
            self.assertEqual(len(man["inputs"]["worktrees"]), 1)
            stats = man["harvest_stats"]
            self.assertEqual(stats["rejections_by_category"].get("invalid_side"), 1)
            self.assertEqual(stats["rejections_by_category"].get("invalid_board"), 1)
            self.assertEqual(stats["rejections_by_category"].get("board_only_no_side"), 1)
            routes = stats["acceptance_routes"]
            self.assertEqual(routes.get("whole-placeholder-turn"), 2)
            self.assertEqual(routes.get("window-6"), 1)
            self.assertEqual(routes.get("whole-2field-padded"), 1)
            # every harvested FEN carries exact source paths
            for entry in man["harvested_fens"]:
                self.assertTrue(entry["sources"])
                for src in entry["sources"]:
                    self.assertEqual(src["worktree"], "wt")
                    self.assertTrue(src["path"])

    def test_expect_v1_sha256_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            v1 = os.path.join(tmp, "v1.fen")
            with open(v1, "wb") as fh:
                fh.write((KPK4 + "\n").encode("utf-8"))
            wt = os.path.join(tmp, "wt")
            os.makedirs(wt)
            with self.assertRaises(SystemExit):
                mpe.build(v1_path=v1, worktrees=[wt],
                          out_path=os.path.join(tmp, "o.fen"),
                          manifest_path=os.path.join(tmp, "m.json"),
                          expect_v1_sha256="0" * 64)

    def test_expect_v1_sha256_match_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            v1 = os.path.join(tmp, "v1.fen")
            payload = (KPK4 + "\n").encode("utf-8")
            with open(v1, "wb") as fh:
                fh.write(payload)
            wt = os.path.join(tmp, "wt")
            os.makedirs(wt)
            summary = mpe.build(v1_path=v1, worktrees=[wt],
                                out_path=os.path.join(tmp, "o.fen"),
                                manifest_path=os.path.join(tmp, "m.json"),
                                expect_v1_sha256=sha256_bytes(payload))
            self.assertEqual(summary["v1_sha256"], sha256_bytes(payload))


if __name__ == "__main__":
    unittest.main(verbosity=2)
