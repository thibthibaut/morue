#!/usr/bin/env python3
"""Match harness for the morue chess engine.

Plays full games between the engine and a baseline opponent with
python-chess as the referee: every move is validated for legality.
Games end on checkmate, stalemate, insufficient material, the
automatic 75-move rule / fivefold repetition, or the ply cap
(adjudicated draw). No player ever claims the 50-move rule or
threefold repetition, so the referee does not claim on anyone's
behalf -- a claimable draw is not a drawn game.

The engine's color alternates each game. Results are reported from
the engine's perspective; an engine fault (illegal move, crash,
timeout) counts as a forfeit loss, while a harness/opponent fault
excludes the game from the score. Exits non-zero if either occurs.

Usage (from the repo root; a release build is much faster):
  cargo build --release
  uv run --with python-chess tools/match.py --engine target/release/moruesec --opponent random --games 8
  uv run --with python-chess tools/match.py --engine target/release/moruesec --opponent greedy --games 8
  uv run --with python-chess tools/match.py --engine target/release/moruesec --opponent engine --games 2 --movetime 50
  uv run --with python-chess tools/match.py --engine target/release/moruesec --opponent engine --opponent-engine /path/to/stockfish --opponent-elo 1800 --games 20 --movetime 100
  uv run --with python-chess tools/match.py --engine target/release/moruesec --opponent engine --opponent-engine /path/to/stockfish --start-fens book_exits.fen --games-per-fen 2 --movetime 100
  uv run --with python-chess tools/match.py --engine target/release/moruesec --opponent engine --opponent-engine /path/to/stockfish --start-fens book_exits.fen --syzygy-path /path/to/syzygy --games-per-fen 2 --movetime 100
"""

import argparse
import random
import sys

import chess
import chess.syzygy
import chess.engine

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}


class RandomPlayer:
    """Plays uniformly random legal moves."""

    def __init__(self, rng):
        self.rng = rng

    def select(self, board):
        return self.rng.choice(list(board.legal_moves)), False


class GreedyPlayer:
    """Grabs material: picks the move leaving the best immediate
    material balance from its own perspective, random tie-break."""

    def __init__(self, rng):
        self.rng = rng

    def select(self, board):
        mover = board.turn
        best_score = None
        best_moves = []
        for move in list(board.legal_moves):
            board.push(move)
            try:
                score = self._material_balance(board, mover)
            finally:
                board.pop()
            if best_score is None or score > best_score:
                best_score = score
                best_moves = [move]
            elif score == best_score:
                best_moves.append(move)
        return self.rng.choice(best_moves), False

    @staticmethod
    def _material_balance(board, color):
        balance = 0
        for piece in board.piece_map().values():
            sign = 1 if piece.color == color else -1
            balance += sign * PIECE_VALUES[piece.piece_type]
        return balance


class EnginePlayer:
    """Drives the morue binary over UCI with a fixed movetime."""

    def __init__(self, path, movetime_s, timeout_s=10.0, options=None, depth=None):
        # python-chess waits timeout_s + movetime for bestmove, so
        # timeout_s is the margin over the engine's own budget.
        # depth mode: fixed-depth search (deterministic, so gates can
        # run in parallel without timing noise); needs a larger
        # command timeout since a deep search has no time budget.
        if depth:
            timeout_s = max(timeout_s, 120.0)
        self.engine = chess.engine.SimpleEngine.popen_uci(path, timeout=timeout_s)
        if options:
            # e.g. {"UCI_LimitStrength": True, "Skill Level": 5} for Stockfish
            self.engine.configure(options)
        self.limit = (chess.engine.Limit(depth=depth) if depth
                      else chess.engine.Limit(time=movetime_s))

    def select(self, board):
        result = self.engine.play(board, self.limit)
        return result.move, result.resigned

    def close(self):
        try:
            # close(), not quit(): guarantees teardown even when the
            # engine is hung or already dead
            self.engine.close()
        except Exception:
            pass


def make_opponent(name, rng, engine_path, movetime_s, options=None, depth=None):
    if name == "random":
        return RandomPlayer(rng)
    if name == "greedy":
        return GreedyPlayer(rng)
    if name == "engine":
        return EnginePlayer(engine_path, movetime_s, options=options, depth=depth)
    raise ValueError(f"unknown opponent {name}")


def play_game(engine_path, movetime_s, opponent_name, engine_color, rng, max_plies,
              opponent_engine_path=None, opponent_options=None,
              start_fen=None, tb=None, tb_max_pieces=5, depth=None):
    """Play one game and return its result from the engine's
    perspective. Errors are recorded, not raised; error_by names the
    side at fault ("engine" or "opponent"). Starts from start_fen when
    given (book-exit style), else from the standard startpos. When tb
    is given, positions with <= tb_max_pieces pieces (no castling
    rights, no ep square) are adjudicated referee-side via Syzygy
    probe_wdl instead of being played out."""
    board = chess.Board(start_fen) if start_fen else chess.Board()
    tb_winner = None       # color that wins per tablebase, None = draw
    tb_adjudicated = False
    engine = None
    opponent = None
    opponent_is_engine = opponent_name == "engine"
    plies = 0
    error = None
    error_by = None
    resigned_by = None
    who = None
    try:
        engine = EnginePlayer(engine_path, movetime_s, depth=depth)
        opponent = make_opponent(
            opponent_name, rng, opponent_engine_path or engine_path, movetime_s,
            options=opponent_options, depth=depth,
        )
        while not board.is_game_over(claim_draw=False) and plies < max_plies:
            if (tb is not None and not board.castling_rights
                    and board.ep_square is None
                    and chess.popcount(board.occupied) <= tb_max_pieces):
                try:
                    # WDL from the side-to-move perspective; cursed
                    # wins / blessed losses count as win / loss here
                    wdl = tb.probe_wdl(board)
                except KeyError:
                    wdl = None  # table file missing: no adjudication
                if wdl is not None:
                    tb_adjudicated = True
                    if wdl > 0:
                        tb_winner = board.turn
                    elif wdl < 0:
                        tb_winner = not board.turn
                    break
            who = "engine" if board.turn == engine_color else "opponent"
            player = engine if board.turn == engine_color else opponent
            move, resigned = player.select(board)
            if resigned:
                resigned_by = board.turn
                break
            if move is None or move not in board.legal_moves:
                error = f"illegal or null move {move} by {who} at ply {plies}"
                error_by = who
                break
            board.push(move)
            plies += 1
    except Exception as exc:  # crash, timeout, broken pipe, init failure
        # `who` names the player whose select() was running; failures
        # before the first select are attributed by constructor
        error_by = who if who is not None else ("engine" if engine is None else "opponent")
        error = f"{type(exc).__name__} at ply {plies}: {exc}"
    finally:
        if engine is not None:
            engine.close()
        if opponent is not None and opponent_is_engine:
            opponent.close()

    outcome = board.outcome(claim_draw=False)
    if error is not None:
        result, termination = "error", error
    elif resigned_by is not None:
        termination = "resignation"
        result = "loss" if resigned_by == engine_color else "win"
    elif tb_adjudicated:
        termination = "tablebase"
        if tb_winner is None:
            result = "draw"
        elif tb_winner == engine_color:
            result = "win"
        else:
            result = "loss"
    elif outcome is None:
        result, termination = "draw", "ply cap"
    else:
        termination = outcome.termination.name.lower()
        if outcome.winner is None:
            result = "draw"
        elif outcome.winner == engine_color:
            result = "win"
        else:
            result = "loss"
    return {
        "result": result,
        "termination": termination,
        "plies": plies,
        "engine_color": engine_color,
        "error_by": error_by,
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--engine", required=True, help="path to the morue binary")
    parser.add_argument("--opponent", choices=["random", "greedy", "engine"], required=True)
    parser.add_argument("--opponent-engine", default=None,
                        help="path to the opponent engine binary (default: same as --engine)")
    parser.add_argument("--opponent-elo", type=int, default=None,
                        help="opponent UCI_Elo 1320-3190 (sends UCI_LimitStrength + UCI_Elo; "
                             "Stockfish: do NOT use Skill Level alone - with UCI_LimitStrength "
                             "the default UCI_Elo=1320 overrides it and cripples the engine)")
    parser.add_argument("--games", type=int, default=8)
    parser.add_argument("--start-fens", default=None,
                        help="file with one FEN per line (4 or 6 fields); games start from "
                             "these book-exit positions instead of startpos, colors reversed "
                             "per pair (TCEC/CCC style)")
    parser.add_argument("--games-per-fen", type=int, default=2,
                        help="games per start FEN (default 2 = one colors-reversed pair)")
    parser.add_argument("--syzygy-path", default=None,
                        help="directory with Syzygy .rtbw files; the referee adjudicates "
                             "positions with <= --tb-max-pieces pieces via probe_wdl")
    parser.add_argument("--tb-max-pieces", type=int, default=5,
                        help="max piece count for tablebase adjudication (default 5)")
    parser.add_argument("--movetime", type=int, default=100, help="engine movetime in ms")
    parser.add_argument("--depth", type=int, default=0,
                        help="fixed search depth per move instead of movetime; "
                             "deterministic, so gates can run in parallel (fast loop). "
                             "Measures strength at equal depth, not equal time.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-plies", type=int, default=300)
    args = parser.parse_args()
    if args.games < 1:
        parser.error("--games must be >= 1")
    if args.depth and args.depth < 1:
        parser.error("--depth must be >= 1")
    if not args.depth and args.movetime < 1:
        parser.error("--movetime must be >= 1 ms")
    if args.max_plies < 1:
        parser.error("--max-plies must be >= 1")
    if args.opponent_elo is not None and not 1320 <= args.opponent_elo <= 3190:
        parser.error("--opponent-elo must be in 1320..3190")
    if args.games_per_fen < 1:
        parser.error("--games-per-fen must be >= 1")
    if not 3 <= args.tb_max_pieces <= 7:
        parser.error("--tb-max-pieces must be in 3..7")
    if not args.start_fens and args.games % 2 == 1:
        print("note: odd --games leaves the color split unbalanced", file=sys.stderr)

    start_fens = None
    if args.start_fens:
        start_fens = []
        with open(args.start_fens) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if len(line.split()) == 4:
                    line += " 0 1"
                start_fens.append(line)
        if not start_fens:
            parser.error("--start-fens file has no FENs")

    tb = None
    if args.syzygy_path:
        tb = chess.syzygy.open_tablebase(args.syzygy_path)

    # Game plan: (start_fen, engine_color, fen_number). Book-exit mode
    # plays each FEN games-per-fen times with colors reversed per pair.
    plan = []
    if start_fens:
        for fi, fen in enumerate(start_fens):
            for g in range(args.games_per_fen):
                plan.append((fen, chess.WHITE if g % 2 == 0 else chess.BLACK, fi + 1))
    else:
        for i in range(args.games):
            plan.append((None, chess.WHITE if i % 2 == 0 else chess.BLACK, None))

    rng = random.Random(args.seed)
    movetime_s = args.movetime / 1000
    self_play = args.opponent == "engine" and not args.opponent_engine
    opponent_options = None
    if args.opponent_elo is not None:
        opponent_options = {"UCI_LimitStrength": True, "UCI_Elo": args.opponent_elo}
    counts = {"win": 0, "draw": 0, "loss": 0, "error": 0}
    by_color = {
        chess.WHITE: {"win": 0, "draw": 0, "loss": 0, "error": 0},
        chess.BLACK: {"win": 0, "draw": 0, "loss": 0, "error": 0},
    }
    engine_faults = 0
    harness_faults = 0

    for game_index, (start_fen, engine_color, fen_no) in enumerate(plan):
        game = play_game(
            args.engine, movetime_s, args.opponent, engine_color, rng, args.max_plies,
            opponent_engine_path=args.opponent_engine,
            opponent_options=opponent_options,
            start_fen=start_fen, tb=tb, tb_max_pieces=args.tb_max_pieces,
            depth=args.depth or None,
        )
        color = "white" if engine_color == chess.WHITE else "black"
        result = game["result"]
        if result == "error":
            by = game["error_by"]
            if by == "engine" and not self_play:
                # an engine fault forfeits the game
                result = "loss"
                engine_faults += 1
                shown = f"loss (engine fault: {game['termination']})"
            else:
                # self-play fault, or a baseline/harness fault: the
                # game is excluded from the score
                if self_play or by == "engine":
                    engine_faults += 1
                else:
                    harness_faults += 1
                shown = f"error ({game['termination']})"
        else:
            shown = f"{result} ({game['termination']})"
        counts[result] += 1
        by_color[game["engine_color"]][result] += 1
        extra = f" (start fen {fen_no})" if fen_no else ""
        print(
            f"game {game_index + 1}/{len(plan)}: engine as {color}: {shown}, "
            f"{game['plies']} plies{extra}",
            flush=True,
        )

    if tb is not None:
        tb.close()

    played = len(plan) - counts["error"]
    score = counts["win"] + 0.5 * counts["draw"]
    tc_label = f"depth {args.depth}" if args.depth else f"movetime {args.movetime}ms"
    print(
        f"\nengine vs {args.opponent} over {len(plan)} games "
        f"({tc_label}): "
        f"{counts['win']}W {counts['draw']}D {counts['loss']}L {counts['error']}E"
    )
    if played:
        print(
            f"score: {score}/{played} = {100 * score / played:.1f}%  "
            f"(as white: {by_color[chess.WHITE]}, as black: {by_color[chess.BLACK]})"
        )
    if engine_faults:
        print(f"ENGINE ERRORS DETECTED: {engine_faults}", file=sys.stderr)
    if harness_faults:
        print(f"OPPONENT/HARNESS ERRORS DETECTED: {harness_faults}", file=sys.stderr)
    return 1 if engine_faults or harness_faults else 0


if __name__ == "__main__":
    sys.exit(main())
