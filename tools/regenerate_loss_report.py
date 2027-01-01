#!/usr/bin/env python3
"""Regenerate the PR #11 loss report from EXISTING historical data only.

Post-merge regeneration (PR #11 merged): corrected match accounting (game_09
ply-cap = adjudicated, NOT a draw), canonical endgame definitions, and all
tooling-hardening fixes — using ONLY file processing (python-chess PGN replay
+ the fixed make_report classifier + e8_common). NO engines, NO new games,
NO cargo, NO screens, NO dataset scans, NO sealed data.

Usage (from repo root):
  uv run --with python-chess tools/regenerate_loss_report.py \
      --games games --analysis analysis --out analysis/regenerated --max-plies 160

Inputs (opened read-only, never modified — staging uses copies in a temp dir):
  games/results.json, games/*.pgn, analysis/analysis.json,
  analysis/analysis_classified.json (old classes, for the diff).
Outputs (NEW directory only; historical files preserved as-is):
  corrected_results.json           per-game audit: recorded vs actual vs corrected
  match_accounting.md              old vs corrected W/L/D/adjudicated, all cuts
  losses_regenerated.md            fixed make_report output on staging copies
  analysis_classified_regenerated.json
  class_counts_diff.md             old vs new classes + per-game change reasons
  summary.json                     all numbers for the narrative report
"""
import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

import chess
import chess.pgn

import e8_common
from e8_common import ToolError
import make_report

PIECE_V = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
           chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


# ----------------------------- PGN replay / audit -----------------------------

def resolve_pgn(games_dir, pgn_field):
    """Historical results.json may hold paths relative to an old worktree;
    resolve as-is, then relative to games_dir, then by basename inside games_dir."""
    p = Path(pgn_field)
    if p.exists():
        return p
    alt = Path(games_dir) / p.name
    if alt.exists():
        return alt
    raise ToolError(f"regenerate: PGN not found for record: {pgn_field!r} "
                    f"(tried as-is and {alt})")


def replay_pgn(pgn_path):
    """Replay a PGN with python-chess (file processing only, no engine)."""
    with open(pgn_path) as f:
        game = chess.pgn.read_game(f)
    if game is None:
        raise ToolError(f"regenerate: unparseable PGN: {pgn_path}")
    board = game.board()
    plies = 0
    for mv in game.mainline_moves():
        board.push(mv)
        plies += 1
    over = board.is_game_over(claim_draw=True)
    return {"plies": plies, "final_fen": board.fen(), "over": over,
            "actual_result": board.result(claim_draw=True) if over else "*",
            "final_board": board}


def detect_termination(plies, over, max_plies):
    """normal | ply_cap_adjudicated | incomplete (loud — should not happen)."""
    if over:
        return "normal"
    if plies >= max_plies:
        return "ply_cap_adjudicated"
    return "incomplete"


def corrected_morue_result(actual_result, morue_white, termination):
    if termination == "ply_cap_adjudicated":
        return "adjudicated"
    if termination != "normal":
        return "error"
    if actual_result == "1-0":
        return "win" if morue_white else "loss"
    if actual_result == "0-1":
        return "loss" if morue_white else "win"
    return "draw"


def final_position_facts(board, morue_white):
    """Material/structure facts about an adjudicated game's final position
    (file processing only) — used to document what game_09 actually was."""
    pm = board.piece_map()
    morue_color = chess.WHITE if morue_white else chess.BLACK
    mat = lambda color: sum(PIECE_V[p.piece_type] for p in pm.values() if p.color == color)
    npm = e8_common.non_pawn_material(board)
    wc = {(chess.square_file(s) + chess.square_rank(s)) % 2
          for s in board.pieces(chess.BISHOP, chess.WHITE)}
    bc = {(chess.square_file(s) + chess.square_rank(s)) % 2
          for s in board.pieces(chess.BISHOP, chess.BLACK)}
    return {
        "final_fen": board.fen(),
        "pieces": len(pm),
        "morue_material_cp": mat(morue_color),
        "opponent_material_cp": mat(not morue_color),
        "morue_material_balance_cp": mat(morue_color) - mat(not morue_color),
        "non_pawn_material": npm,
        "canonical_endgame": e8_common.is_endgame(board),
        "white_bishop_square_colors": sorted(wc),
        "black_bishop_square_colors": sorted(bc),
        "opposite_colored_bishops": bool(wc) and bool(bc) and wc.isdisjoint(bc),
        "halfmove_clock": board.halfmove_clock,
        "can_claim_fifty_moves": board.can_claim_fifty_moves(),
        "insufficient_material": board.is_insufficient_material(),
    }


def audit_games(results, games_dir, max_plies):
    """Replay every historical game; return (records, corrections)."""
    records, corrections = [], []
    for r in results:
        pgn = resolve_pgn(games_dir, r["pgn"])
        rep = replay_pgn(pgn)
        term = detect_termination(rep["plies"], rep["over"], max_plies)
        corrected_result = rep["actual_result"] if rep["over"] else "*"
        corrected_mr = corrected_morue_result(rep["actual_result"], r["morue_white"], term)
        rec = {
            "game_idx": r["game_idx"], "suite": r["suite"], "sf_elo": r["sf_elo"],
            "morue_white": r["morue_white"], "pgn": str(pgn),
            "recorded": {"result": r.get("result"), "morue_result": r.get("morue_result"),
                         "plies": r.get("plies")},
            "actual": {"plies": rep["plies"], "over": rep["over"],
                       "result": rep["actual_result"], "final_fen": rep["final_fen"]},
            "termination": term,
            "corrected": {"result": corrected_result, "morue_result": corrected_mr},
        }
        if term == "ply_cap_adjudicated":
            rec["final_position_facts"] = final_position_facts(rep["final_board"], r["morue_white"])
            if r.get("morue_result") == "draw":
                corrections.append(
                    f"game {r['game_idx']} ({r['suite']} sf{r['sf_elo']}): hit the "
                    f"{max_plies}-ply cap with the game undecided (final FEN "
                    f"{rep['final_fen']}) but was recorded as result="
                    f"{r.get('result')!r} morue_result='draw' — reclassified as "
                    f"ADJUDICATED, not a real draw")
        if term == "incomplete":
            corrections.append(
                f"game {r['game_idx']}: WARNING incomplete game ({rep['plies']} plies, "
                f"not over, below cap {max_plies}) — recorded result unverifiable")
        if rep["over"] and r.get("result") != rep["actual_result"]:
            corrections.append(
                f"game {r['game_idx']}: recorded result {r.get('result')!r} != actual "
                f"final-board result {rep['actual_result']!r}")
        if rep["over"] and corrected_mr != r.get("morue_result"):
            corrections.append(
                f"game {r['game_idx']}: recorded morue_result {r.get('morue_result')!r} "
                f"!= color-corrected {corrected_mr!r} (actual {rep['actual_result']!r}, "
                f"morue_white={r['morue_white']})")
        records.append(rec)
    return records, corrections


def result_counts(records, which):
    """which='recorded' or 'corrected' -> Counter of morue_result values."""
    return Counter(rec[which]["morue_result"] for rec in records)


def fmt_counts(c):
    return (f"{c.get('win', 0)}W-{c.get('loss', 0)}L-{c.get('draw', 0)}D"
            f"+{c.get('adjudicated', 0)}adj"
            + (f"+{c.get('error', 0)}err" if c.get("error") else ""))


def accounting_markdown(records, max_plies):
    cuts = [("total", lambda r: True),
            ("suite=book", lambda r: r["suite"] == "book"),
            ("suite=endgame", lambda r: r["suite"] == "endgame"),
            ("sf2500", lambda r: r["sf_elo"] == 2500),
            ("sf1800", lambda r: r["sf_elo"] == 1800),
            ("book sf2500", lambda r: r["suite"] == "book" and r["sf_elo"] == 2500),
            ("book sf1800", lambda r: r["suite"] == "book" and r["sf_elo"] == 1800),
            ("endgame sf2500", lambda r: r["suite"] == "endgame" and r["sf_elo"] == 2500),
            ("endgame sf1800", lambda r: r["suite"] == "endgame" and r["sf_elo"] == 1800)]
    lines = ["# Corrected match accounting (regenerated from historical PGNs)", "",
             f"Historical games re-played from PGN with python-chess; termination "
             f"detected with max_plies={max_plies}. 'Old' = as recorded by the "
             f"pre-hardening tool; 'corrected' = after re-classification.", "",
             "| cut | n | old (recorded) | corrected | delta |",
             "|---|---|---|---|---|"]
    summary_cuts = {}
    for name, fn in cuts:
        sub = [r for r in records if fn(r)]
        old = result_counts(sub, "recorded")
        new = result_counts(sub, "corrected")
        delta = []
        for k in ("win", "loss", "draw", "adjudicated", "error"):
            d = new.get(k, 0) - old.get(k, 0)
            if d:
                delta.append(f"{k} {d:+d}")
        lines.append(f"| {name} | {len(sub)} | {fmt_counts(old)} | {fmt_counts(new)} "
                     f"| {', '.join(delta) if delta else '—'} |")
        summary_cuts[name] = {"n": len(sub), "old": dict(old), "corrected": dict(new)}
    adj = [r for r in records if r["termination"] == "ply_cap_adjudicated"]
    lines += ["", f"## Adjudicated games: {len(adj)}", ""]
    for r in adj:
        f = r.get("final_position_facts", {})
        lines.append(
            f"- **game {r['game_idx']}** ({r['suite']} sf{r['sf_elo']}, morue "
            f"{'White' if r['morue_white'] else 'Black'}): {r['actual']['plies']} plies, "
            f"game NOT over at the cap. Final FEN `{r['actual']['final_fen']}`; "
            f"morue material balance {f.get('morue_material_balance_cp')} cp, "
            f"npm {f.get('non_pawn_material')} "
            f"(canonical endgame: {f.get('canonical_endgame')}), "
            f"opposite-colored bishops: {f.get('opposite_colored_bishops')}, "
            f"halfmove clock {f.get('halfmove_clock')}. Recorded as "
            f"{r['recorded']['result']!r}/{r['recorded']['morue_result']!r} → "
            f"corrected to adjudicated.")
    normal = [r for r in records if r["termination"] == "normal"]
    verified = sum(1 for r in normal
                   if r["recorded"]["result"] == r["actual"]["result"]
                   and r["recorded"]["morue_result"] == r["corrected"]["morue_result"])
    lines += ["", f"## Verification of normal games: {verified}/{len(normal)} "
                  f"recorded results match the replayed final board exactly "
                  f"(result and color-aware morue_result).", ""]
    return "\n".join(lines) + "\n", summary_cuts


# ----------------------------- classification regen -----------------------------

def old_rule_endgame(pieces, npm, queens):
    """The PRE-hardening make_report rule, kept only to document the diff:
    pieces <= 8 or (queens == 0 and npm <= 1600)."""
    return pieces <= 8 or (queens == 0 and npm <= 1600)


def endgame_rule_change(crit):
    board = chess.Board(crit["fen"])
    new = e8_common.is_endgame(board)
    old = old_rule_endgame(crit["pieces"], crit["non_pawn_material"], crit["queens"])
    return {"old_rule_endgame": old, "canonical_endgame": new, "changed": old != new,
            "pieces": crit["pieces"], "non_pawn_material": crit["non_pawn_material"],
            "queens": crit["queens"]}


def run_fixed_make_report(games_dir, analysis_dir, out_dir, movetime_s):
    """Run the FIXED make_report end-to-end on staging COPIES (originals never
    touched), then copy its outputs into out_dir."""
    with tempfile.TemporaryDirectory() as td:
        sg, sa = Path(td) / "games", Path(td) / "analysis"
        sg.mkdir(); sa.mkdir()
        shutil.copy(Path(games_dir) / "results.json", sg / "results.json")
        shutil.copy(Path(analysis_dir) / "analysis.json", sa / "analysis.json")
        make_report.main(["--games", str(sg), "--analysis", str(sa),
                          "--movetime", str(movetime_s)])
        shutil.copy(sa / "losses.md", Path(out_dir) / "losses_regenerated.md")
        shutil.copy(sa / "analysis_classified.json",
                    Path(out_dir) / "analysis_classified_regenerated.json")


def class_diff_markdown(analysis_dir, out_dir):
    old_path = Path(analysis_dir) / "analysis_classified.json"
    new_path = Path(out_dir) / "analysis_classified_regenerated.json"
    new_cls = {r["game_idx"]: r for r in json.load(open(new_path))}
    if not old_path.exists():
        return "(no historical analysis_classified.json — diff skipped)\n", {}, []
    old_cls = {r["game_idx"]: r for r in json.load(open(old_path))}
    reports = {r["game_idx"]: r for r in json.load(open(Path(analysis_dir) / "analysis.json"))}
    lines = ["# Class-count diff: old report vs regenerated (canonical endgame)", "",
             "Old rule (pre-hardening make_report): endgame iff `pieces <= 8 or "
             "(queens == 0 and npm <= 1600)`. Canonical rule (e8_common.is_endgame, "
             "all fixed tools): endgame iff non-pawn material <= 2400 (= morue "
             "KING_TAPER_CAP). Note: eval_compare's phase buckets already used "
             "npm <= 2400 historically, so they are unaffected by this fix.", "",
             "| game | old class | new class | changed | old-rule endgame | canonical endgame | pieces | npm | queens | static diff |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    changes = []
    for gi in sorted(new_cls):
        old_c = old_cls.get(gi, {}).get("classification")
        new_c = new_cls[gi].get("classification")
        crit = (reports.get(gi) or {}).get("critical") or {}
        rc = endgame_rule_change(crit) if crit else None
        changed = old_c != new_c
        if changed:
            changes.append({"game_idx": gi, "old": old_c, "new": new_c,
                            "rule_change": rc})
        lines.append(f"| {gi} | {old_c} | {new_c} | {'YES' if changed else 'no'} | "
                     f"{rc['old_rule_endgame'] if rc else '-'} | "
                     f"{rc['canonical_endgame'] if rc else '-'} | "
                     f"{rc['pieces'] if rc else '-'} | "
                     f"{rc['non_pawn_material'] if rc else '-'} | "
                     f"{rc['queens'] if rc else '-'} | "
                     f"{crit.get('static_diff_cp', '-')} |")
    old_counts = Counter(r.get("classification") for r in old_cls.values() if r.get("classification"))
    new_counts = Counter(r.get("classification") for r in new_cls.values() if r.get("classification"))
    lines += ["", "## Class counts", "", "| class | old | new | delta |", "|---|---|---|---|"]
    for k in sorted(set(old_counts) | set(new_counts)):
        lines.append(f"| {k} | {old_counts.get(k, 0)} | {new_counts.get(k, 0)} | "
                     f"{new_counts.get(k, 0) - old_counts.get(k, 0):+d} |")
    lines.append("")
    return "\n".join(lines) + "\n", {"old": dict(old_counts), "new": dict(new_counts)}, changes


# ----------------------------- main -----------------------------

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", default="games")
    ap.add_argument("--analysis", default="analysis")
    ap.add_argument("--out", default="analysis/regenerated")
    ap.add_argument("--max-plies", type=int, default=160)
    ap.add_argument("--movetime", type=float, default=0.15,
                    help="movetime (s) used for the timing-noise note in classify")
    args = ap.parse_args(argv)

    games_dir, analysis_dir, out_dir = Path(args.games), Path(args.analysis), Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    results = json.load(open(games_dir / "results.json"))
    records, corrections = audit_games(results, games_dir, args.max_plies)
    e8_common.atomic_write_json(out_dir / "corrected_results.json", records)

    accounting_md, cuts = accounting_markdown(records, args.max_plies)
    e8_common.atomic_write_text(out_dir / "match_accounting.md", accounting_md)

    run_fixed_make_report(games_dir, analysis_dir, out_dir, args.movetime)
    diff_md, class_counts, changes = class_diff_markdown(analysis_dir, out_dir)
    e8_common.atomic_write_text(out_dir / "class_counts_diff.md", diff_md)

    summary = {
        "n_games": len(records),
        "max_plies": args.max_plies,
        "old_counts": dict(result_counts(records, "recorded")),
        "corrected_counts": dict(result_counts(records, "corrected")),
        "cuts": cuts,
        "corrections": corrections,
        "adjudicated_games": [r["game_idx"] for r in records
                              if r["termination"] == "ply_cap_adjudicated"],
        "normal_games_verified": sum(
            1 for r in records if r["termination"] == "normal"
            and r["recorded"]["result"] == r["actual"]["result"]
            and r["recorded"]["morue_result"] == r["corrected"]["morue_result"]),
        "normal_games_total": sum(1 for r in records if r["termination"] == "normal"),
        "class_counts_old": class_counts.get("old", {}),
        "class_counts_new": class_counts.get("new", {}),
        "class_changes": changes,
        "inputs_modified": False,
        "engines_run": False,
    }
    e8_common.atomic_write_json(out_dir / "summary.json", summary)

    print(f"regenerate: {len(records)} games audited, "
          f"{summary['normal_games_verified']}/{summary['normal_games_total']} normal games verified, "
          f"{len(summary['adjudicated_games'])} adjudicated {summary['adjudicated_games']}")
    print(f"old counts: {summary['old_counts']}")
    print(f"corrected counts: {summary['corrected_counts']}")
    print(f"class changes: {[(c['game_idx'], c['old'], c['new']) for c in changes]}")
    print(f"corrections: {len(corrections)}")
    for c in corrections:
        print(f"  - {c}")
    print(f"wrote {out_dir}/ (corrected_results.json, match_accounting.md, "
          f"losses_regenerated.md, analysis_classified_regenerated.json, "
          f"class_counts_diff.md, summary.json)")
    return summary


if __name__ == "__main__":
    main()
