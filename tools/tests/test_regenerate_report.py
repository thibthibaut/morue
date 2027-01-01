#!/usr/bin/env python3
"""Synthetic regression tests for tools/regenerate_loss_report.py.

File processing only — no engines, no real historical data required (tiny
synthetic PGNs/JSON built in tmp_path). Run with:
  uv run --with python-chess --with pytest pytest tools/tests/test_regenerate_report.py -v
"""
import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import chess

import e8_common
from e8_common import ToolError
import regenerate_loss_report as regen

FOOLS_MATE_PGN = """[Event "synthetic"]
[Result "0-1"]

1. f3 e5 2. g4 Qh4# 0-1
"""

FOUR_PLY_PGN = """[Event "synthetic"]
[Result "*"]

1. e4 e5 2. Nf3 Nc6 *
"""

TWO_PLY_PGN = """[Event "synthetic"]
[Result "*"]

1. e4 e5 *
"""

# queenless rook endgame, npm=2000, 9 pieces: old rule says NOT endgame
# (pieces>8 and npm>1600), canonical rule (npm<=2400) says endgame.
ENDGAME_FEN = "r3r1k1/8/8/8/8/8/PPP5/K2R3R w - - 0 1"
MIDDLEGAME_FEN = chess.STARTING_FEN


def write_pgn(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    return p


def test_replay_and_detect_termination(tmp_path):
    p = write_pgn(tmp_path, "mate.pgn", FOOLS_MATE_PGN)
    rep = regen.replay_pgn(p)
    assert rep["plies"] == 4 and rep["over"] is True and rep["actual_result"] == "0-1"
    assert regen.detect_termination(rep["plies"], rep["over"], 160) == "normal"

    p2 = write_pgn(tmp_path, "cap.pgn", FOUR_PLY_PGN)
    rep2 = regen.replay_pgn(p2)
    assert rep2["plies"] == 4 and rep2["over"] is False
    assert regen.detect_termination(4, False, 4) == "ply_cap_adjudicated"
    assert regen.detect_termination(4, False, 160) == "incomplete"

    p3 = write_pgn(tmp_path, "short.pgn", TWO_PLY_PGN)
    rep3 = regen.replay_pgn(p3)
    assert regen.detect_termination(rep3["plies"], rep3["over"], 160) == "incomplete"


def test_corrected_morue_result_color_aware():
    assert regen.corrected_morue_result("1-0", True, "normal") == "win"
    assert regen.corrected_morue_result("1-0", False, "normal") == "loss"
    assert regen.corrected_morue_result("0-1", True, "normal") == "loss"
    assert regen.corrected_morue_result("0-1", False, "normal") == "win"
    assert regen.corrected_morue_result("1/2-1/2", True, "normal") == "draw"
    assert regen.corrected_morue_result("*", True, "ply_cap_adjudicated") == "adjudicated"
    assert regen.corrected_morue_result("*", False, "incomplete") == "error"


def test_audit_games_detects_adjudication_and_mismatches(tmp_path):
    games = tmp_path / "games"
    games.mkdir()
    mate = write_pgn(games, "a.pgn", FOOLS_MATE_PGN)
    cap = write_pgn(games, "b.pgn", FOUR_PLY_PGN)
    results = [
        # normal loss, recorded correctly
        {"game_idx": 0, "suite": "book", "sf_elo": 1800, "morue_white": True,
         "result": "0-1", "morue_result": "loss", "plies": 4, "pgn": str(mate)},
        # ply-cap game recorded as a draw (the game_09 pattern)
        {"game_idx": 1, "suite": "book", "sf_elo": 1800, "morue_white": True,
         "result": "1/2-1/2", "morue_result": "draw", "plies": 4, "pgn": str(cap)},
        # recorded result contradicts the PGN (data-quality catch)
        {"game_idx": 2, "suite": "endgame", "sf_elo": 2500, "morue_white": False,
         "result": "1-0", "morue_result": "loss", "plies": 4, "pgn": str(mate)},
    ]
    records, corrections = regen.audit_games(results, games, max_plies=4)
    assert records[0]["termination"] == "normal"
    assert records[0]["corrected"]["morue_result"] == "loss"
    assert records[1]["termination"] == "ply_cap_adjudicated"
    assert records[1]["corrected"]["morue_result"] == "adjudicated"
    assert "final_position_facts" in records[1]
    assert records[2]["termination"] == "normal"
    assert records[2]["actual"]["result"] == "0-1"  # PGN truth
    text = "\n".join(corrections)
    assert "game 1" in text and "ADJUDICATED" in text and "not a real draw" in text
    assert "game 2" in text and "recorded result" in text  # mismatch flagged
    # game 0 recorded correctly -> no correction entry for it
    assert not any(c.startswith("game 0") for c in corrections)


def test_accounting_markdown_old_vs_corrected(tmp_path):
    games = tmp_path / "games"
    games.mkdir()
    mate = write_pgn(games, "a.pgn", FOOLS_MATE_PGN)
    cap = write_pgn(games, "b.pgn", FOUR_PLY_PGN)
    results = [
        {"game_idx": 0, "suite": "book", "sf_elo": 1800, "morue_white": True,
         "result": "0-1", "morue_result": "loss", "plies": 4, "pgn": str(mate)},
        {"game_idx": 1, "suite": "book", "sf_elo": 1800, "morue_white": True,
         "result": "1/2-1/2", "morue_result": "draw", "plies": 4, "pgn": str(cap)},
    ]
    records, _ = regen.audit_games(results, games, max_plies=4)
    md, cuts = regen.accounting_markdown(records, max_plies=4)
    assert cuts["total"]["old"] == {"loss": 1, "draw": 1}
    assert cuts["total"]["corrected"] == {"loss": 1, "adjudicated": 1}
    assert "0W-1L-1D+0adj" in md and "0W-1L-0D+1adj" in md
    assert "draw +1" not in md  # delta must show draw -1, adjudicated +1
    assert "draw -1" in md and "adjudicated +1" in md
    assert "game 1" in md and "Adjudicated games: 1" in md


def test_endgame_rule_change_documentation():
    crit_end = {"fen": ENDGAME_FEN, "pieces": 9, "non_pawn_material": 2000, "queens": 0}
    rc = regen.endgame_rule_change(crit_end)
    assert rc["old_rule_endgame"] is False   # pieces>8 and npm>1600
    assert rc["canonical_endgame"] is True   # npm 2000 <= 2400
    assert rc["changed"] is True
    crit_mid = {"fen": MIDDLEGAME_FEN, "pieces": 32, "non_pawn_material": 7680, "queens": 2}
    rc2 = regen.endgame_rule_change(crit_mid)
    assert rc2["old_rule_endgame"] is False and rc2["canonical_endgame"] is False
    assert rc2["changed"] is False
    # sanity: canonical helper agrees
    assert e8_common.is_endgame(chess.Board(ENDGAME_FEN)) is True


def _synthetic_crit():
    return {"ply": 0, "fen": ENDGAME_FEN, "san": "Rd2", "morue_move": "d1d2",
            "sf_best": "d1d2", "swing_cp": 150, "eval_best_cp": 0, "eval_after_cp": -150,
            "confirm": None, "morue_static_cp": 20, "sf_static_cp": 10,
            "static_diff_cp": 10, "pieces": 9, "non_pawn_material": 2000, "queens": 0,
            "morue_wall_s": 0.1, "material_lost_immediately": 0}


def test_main_end_to_end_synthetic_and_inputs_preserved(tmp_path):
    games = tmp_path / "games"
    analysis = tmp_path / "analysis"
    out = tmp_path / "out"
    games.mkdir(); analysis.mkdir()
    mate = write_pgn(games, "a.pgn", FOOLS_MATE_PGN)
    cap = write_pgn(games, "b.pgn", FOUR_PLY_PGN)
    results = [
        {"game_idx": 0, "suite": "book", "sf_elo": 1800, "morue_white": True,
         "result": "0-1", "morue_result": "loss", "plies": 4, "pgn": str(mate),
         "fen": chess.STARTING_FEN, "move_times": []},
        {"game_idx": 1, "suite": "book", "sf_elo": 1800, "morue_white": True,
         "result": "1/2-1/2", "morue_result": "draw", "plies": 4, "pgn": str(cap),
         "fen": chess.STARTING_FEN, "move_times": []},
    ]
    (games / "results.json").write_text(json.dumps(results))
    rep = {"game_idx": 0, "suite": "book", "sf_elo": 1800, "morue_white": True,
           "result": "0-1", "plies": 4, "pgn": str(mate), "start_fen": chess.STARTING_FEN,
           "max_swing_cp": 150, "n_morue_plies_scanned": 1,
           "critical": _synthetic_crit(), "critical_is_max_swing_fallback": False}
    (analysis / "analysis.json").write_text(json.dumps([rep]))
    old_classified = [dict(rep, classification="positional/eval (no immediate tactic)",
                           classification_notes=[], material_lost_in_exchange=0)]
    (analysis / "analysis_classified.json").write_text(json.dumps(old_classified))

    inputs_before = {p: p.read_text() for p in
                     [games / "results.json", analysis / "analysis.json",
                      analysis / "analysis_classified.json", mate, cap]}

    summary = regen.main(["--games", str(games), "--analysis", str(analysis),
                          "--out", str(out), "--max-plies", "4"])

    # corrected accounting: the recorded draw becomes adjudicated
    assert summary["old_counts"] == {"loss": 1, "draw": 1}
    assert summary["corrected_counts"] == {"loss": 1, "adjudicated": 1}
    assert summary["adjudicated_games"] == [1]
    assert summary["normal_games_verified"] == 1 and summary["normal_games_total"] == 1
    assert summary["engines_run"] is False and summary["inputs_modified"] is False
    assert any("game 1" in c and "ADJUDICATED" in c for c in summary["corrections"])

    # canonical endgame reclassification: old class -> endgame misunderstanding
    assert len(summary["class_changes"]) == 1
    ch = summary["class_changes"][0]
    assert ch["game_idx"] == 0
    assert ch["old"] == "positional/eval (no immediate tactic)"
    assert ch["new"] == "endgame misunderstanding"
    assert ch["rule_change"]["changed"] is True
    assert summary["class_counts_old"] == {"positional/eval (no immediate tactic)": 1}
    assert summary["class_counts_new"] == {"endgame misunderstanding": 1}

    # all artifacts written, atomically (no temp leftovers)
    for name in ("corrected_results.json", "match_accounting.md", "losses_regenerated.md",
                 "analysis_classified_regenerated.json", "class_counts_diff.md", "summary.json"):
        assert (out / name).exists(), name
    assert not list(out.glob(".*.tmp.*"))
    assert "endgame misunderstanding" in (out / "losses_regenerated.md").read_text()
    assert "canonical" in (out / "class_counts_diff.md").read_text()

    # historical inputs untouched
    for p, content in inputs_before.items():
        assert p.read_text() == content, f"input modified: {p}"
