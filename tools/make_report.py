#!/usr/bin/env python3
"""Turn analysis.json + eval_compare.json + results.json into the per-loss
classification table (losses.md fragment) with failure classes:

  - tactical miss (horizon): morue's move allows an immediate material win
    (opponent's best reply wins >=200cp of material within 1-2 plies) while
    static evals roughly agree -> search problem, not eval problem
  - eval misjudgment: |morue static - SF static| > 80cp at the critical
    position -> morue mis-scores the position itself
  - endgame misunderstanding: critical position is an endgame by the
    CANONICAL definition shared by all tools (e8_common.is_endgame:
    non-pawn material <= 2400, matching morue's KING_TAPER_CAP)
  - positional/slow squeeze: no single >100cp blunder found (fallback max-swing)
  - timing noise flag: morue's wall time on the critical move > 2.5x movetime

Usage: uv run --with python-chess tools/make_report.py --games games --analysis analysis
"""
import argparse
import json
from pathlib import Path

import chess

import e8_common
from e8_common import ToolError

PIECE_V = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
           chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


def material(board):
    return sum(PIECE_V[p.piece_type] for p in board.piece_map().values())


def classify(crit, movetime_s):
    """Return (primary_class, notes)."""
    notes = []
    fen = crit["fen"]
    board = chess.Board(fen)
    morue_mv = chess.Move.from_uci(crit["morue_move"])
    # material swing over morue's move + opponent best reply
    b = chess.Board(fen)
    m0 = material(b)
    b.push(morue_mv)
    m1 = material(b)
    reply = None
    pv_after = (crit.get("confirm") or {}).get("pv_after_morue") or []
    if pv_after:
        reply = chess.Move.from_uci(pv_after[0])
        if reply in b.legal_moves:
            b.push(reply)
    m2 = material(b)
    # material lost by morue's side specifically: compare side material
    def side_material(bd, color):
        return sum(PIECE_V[p.piece_type] for p in bd.piece_map().values() if p.color == color)
    b3 = chess.Board(fen)
    morue_color = b3.turn
    sm0 = side_material(b3, morue_color)
    b3.push(morue_mv)
    sm1 = side_material(b3, morue_color)
    if reply and reply in b3.legal_moves:
        b3.push(reply)
    sm2 = side_material(b3, morue_color)
    lost_in_exchange = sm0 - sm2  # >0: morue lost material in the 2-ply exchange

    pieces = crit["pieces"]
    npm = crit["non_pawn_material"]
    queens = crit["queens"]
    static_diff = crit["static_diff_cp"]
    swing = crit["swing_cp"]
    wall = crit.get("morue_wall_s")

    # Canonical endgame definition shared by ALL tools (e8_common.is_endgame,
    # non-pawn material <= 2400 = morue KING_TAPER_CAP). Replaces the old
    # inconsistent local rule (pieces <= 8 or (queens == 0 and npm <= 1600)).
    is_endgame = e8_common.is_endgame(board)
    if wall is not None and wall > 2.5 * movetime_s:
        notes.append(f"TIMING NOISE: morue move took {wall}s (movetime {movetime_s}s)")

    if is_endgame:
        cls = "endgame misunderstanding"
        if static_diff is not None and abs(static_diff) > 80:
            notes.append(f"static eval disagreement {static_diff}cp supports eval cause")
        if lost_in_exchange >= 200:
            notes.append(f"also dropped {lost_in_exchange}cp material in 2 plies (tactic)")
            cls = "endgame misunderstanding + tactical"
    elif lost_in_exchange >= 200 and (static_diff is None or abs(static_diff) <= 80):
        cls = "tactical miss (horizon)"
        notes.append(f"morue lost {lost_in_exchange}cp material within 2 plies; static evals agree ({static_diff}cp)")
    elif static_diff is not None and abs(static_diff) > 80:
        cls = "eval misjudgment"
        notes.append(f"morue static {crit['morue_static_cp']} vs SF static {crit['sf_static_cp']} (diff {static_diff}cp)")
        if lost_in_exchange >= 200:
            notes.append(f"also dropped {lost_in_exchange}cp material in 2 plies")
    elif lost_in_exchange >= 200:
        cls = "tactical miss (horizon) + eval disagreement"
        notes.append(f"lost {lost_in_exchange}cp material in 2 plies AND static diff {static_diff}cp")
    else:
        cls = "positional/eval (no immediate tactic)"
        notes.append(f"swing {swing}cp without immediate material loss; static diff {static_diff}cp")
    return cls, notes, lost_in_exchange


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", default="games")
    ap.add_argument("--analysis", default="analysis")
    ap.add_argument("--movetime", type=float, default=0.15)
    args = ap.parse_args(argv)

    results = json.load(open(Path(args.games) / "results.json"))
    reports = json.load(open(Path(args.analysis) / "analysis.json"))
    by_idx = {}
    for r in results:
        if "game_idx" not in r:
            raise ToolError(f"make_report: entry in {args.games}/results.json is missing "
                            f"'game_idx' (keys: {sorted(r.keys())}) — cannot join reports")
        by_idx[r["game_idx"]] = r

    lines = ["# Per-loss critical positions\n",
             "| # | suite | SF Elo | morue | result | ply | critical FEN | morue move | SF best | swing (cp) | morue static | SF static | static diff | pieces | class |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    classes = {}
    for rep in reports:
        if "game_idx" not in rep:
            raise ToolError(f"make_report: report entry in {args.analysis}/analysis.json is "
                            f"missing 'game_idx' (keys: {sorted(rep.keys())}) — cannot join "
                            f"with results.json")
        if rep["game_idx"] not in by_idx:
            raise ToolError(f"make_report: report game_idx {rep['game_idx']} not found in "
                            f"{args.games}/results.json (available game_idx: {sorted(by_idx)}) — "
                            f"analysis.json and results.json are out of sync; re-run "
                            f"analyze_losses.py or restore the matching results.json "
                            f"(raw KeyError wrapped as ToolError per re-review)")
        r = by_idx[rep["game_idx"]]
        crit = rep["critical"]
        if not crit:
            continue
        cls, notes, lost = classify(crit, args.movetime)
        classes[cls] = classes.get(cls, 0) + 1
        conf = crit.get("confirm") or {}
        swing = conf.get("swing_cp", crit["swing_cp"])
        sf_best = conf.get("sf_best", crit["sf_best"])
        lines.append(
            f"| {rep['game_idx']} | {rep['suite']} | {rep['sf_elo']} | "
            f"{'W' if rep['morue_white'] else 'B'} | {rep['result']} | {crit['ply']} | "
            f"`{crit['fen']}` | {crit['morue_move']} ({crit['san']}) | {sf_best} | "
            f"{swing} | {crit['morue_static_cp']} | {crit['sf_static_cp']} | "
            f"{crit['static_diff_cp']} | {crit['pieces']} | {cls} |")
        rep["classification"] = cls
        rep["classification_notes"] = notes
        rep["material_lost_in_exchange"] = lost

    lines.append("\n## Class counts\n")
    for k, v in sorted(classes.items(), key=lambda x: -x[1]):
        lines.append(f"- {k}: {v}")
    lines.append("\n## Notes\n")
    for rep in reports:
        if rep.get("classification_notes"):
            lines.append(f"- game {rep['game_idx']} ({rep['suite']} sf{rep['sf_elo']}): "
                         + "; ".join(rep["classification_notes"]))
    out = Path(args.analysis) / "losses.md"
    e8_common.atomic_write_text(out, "\n".join(lines) + "\n")
    e8_common.atomic_write_json(Path(args.analysis) / "analysis_classified.json", reports)
    print(f"wrote {out}")
    print("class counts:", classes)


if __name__ == "__main__":
    main()
