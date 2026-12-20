// Classic alpha-beta search: negamax with move ordering, quiescence
// search, and iterative deepening with a time limit. Scores are from
// the side-to-move perspective (negamax convention); the evaluation is
// from White's perspective, so it is negated when Black is to move.

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use crate::board::{Board, Color, Kind, Move};
use crate::eval::Evaluate;

// Mate scores must sit outside the evaluation range (|eval| stays well
// under 100k), and INF must exceed any mate score.
pub const MATE_SCORE: i32 = 1_000_000;
const INF: i32 = 1_000_000_000;

// Cap the total ply to bound the quiescence search, which has no depth
// limit of its own: capture sequences and check evasions could
// otherwise recurse indefinitely in pathological positions. The cap
// sits below the terminal check, so mates are never mis-scored.
const MAX_PLY: u32 = 100;

// How often the clock is checked, in nodes. Checking at every node
// would cost more than it saves; the tradeoff is up to this many
// nodes of overshoot past the deadline.
const CLOCK_CHECK_NODES: u64 = 4096;

// The result of a search: the best move from the last fully completed
// depth, its score, and statistics.
#[derive(Debug)]
pub struct SearchResult {
    // None only for terminal positions (checkmate or stalemate)
    pub best_move: Option<Move>,
    // Side-to-move perspective; mate scores are MATE_SCORE - ply,
    // where ply is in half-moves from the root
    pub score: i32,
    pub depth: u32,
    pub nodes: u64,
}

// Search the position with iterative deepening up to max_depth,
// stopping early when the time limit is reached or the stop flag is
// set (UCI `stop`). The best move comes
// from the last fully completed depth; when no depth completed but
// legal moves exist (time limit during depth 1, max_depth == 0), the
// first ordered move is returned with score 0. best_move is None only
// for terminal positions (checkmate or stalemate).
pub fn search(
    board: &Board,
    eval: &dyn Evaluate,
    max_depth: u32,
    time_limit: Option<Duration>,
    stop: Option<&AtomicBool>,
) -> SearchResult {
    let mut searcher = Searcher {
        eval,
        deadline: time_limit.map(|limit| Instant::now() + limit),
        stop,
        nodes: 0,
        stopped: false,
    };

    let mut best: Option<(Move, i32)> = None;
    let mut completed_depth = 0;

    for depth in 1..=max_depth {
        // Try the previous iteration's best move first: the main
        // strength benefit of iterative deepening
        let preferred = best.map(|(m, _)| m);
        match searcher.root(board, depth, preferred) {
            Some((m, score)) => {
                best = Some((m, score));
                completed_depth = depth;
            }
            // No legal moves, or the time limit hit mid-iteration:
            // keep the previous depth's result
            None => break,
        }
        // A forced mate is found: searching deeper cannot improve it.
        // Only exit on winning mates — when being mated, a deeper
        // search may still find a defense.
        if let Some((_, score)) = best {
            if score > MATE_SCORE / 2 {
                break;
            }
        }
    }

    // If no depth completed but legal moves exist (time limit during
    // depth 1, max_depth == 0), fall back to the first ordered move so
    // callers always get a legal move when one exists. Terminal
    // positions (no legal moves) still return None.
    if best.is_none() {
        let mut moves = board.generate_legal_moves();
        order_moves(board, &mut moves);
        if let Some(m) = moves.first() {
            best = Some((*m, 0));
        }
    }

    let (best_move, score) = match best {
        Some((m, s)) => (Some(m), s),
        None => (None, 0),
    };
    SearchResult {
        best_move,
        score,
        depth: completed_depth,
        nodes: searcher.nodes,
    }
}

struct Searcher<'a> {
    eval: &'a dyn Evaluate,
    deadline: Option<Instant>,
    stop: Option<&'a AtomicBool>,
    nodes: u64,
    stopped: bool,
}

impl Searcher<'_> {
    // Search the root position at the given depth, returning the best
    // move and its score. Returns None when there are no legal moves
    // or when the time limit interrupts the search.
    fn root(&mut self, board: &Board, depth: u32, preferred: Option<Move>) -> Option<(Move, i32)> {
        let mut moves = board.generate_legal_moves();
        if moves.is_empty() {
            return None;
        }
        order_moves(board, &mut moves);
        if let Some(preferred) = preferred {
            if let Some(index) = moves.iter().position(|m| *m == preferred) {
                moves.swap(0, index);
            }
        }

        let mut best: Option<(Move, i32)> = None;
        let mut alpha = -INF;
        for m in moves {
            let score = -self.negamax(&board.make_move(&m), depth - 1, 1, -INF, -alpha);
            if self.stopped {
                return None;
            }
            let better = match best {
                None => true,
                Some((_, best_score)) => score > best_score,
            };
            if better {
                best = Some((m, score));
            }
            if score > alpha {
                alpha = score;
            }
        }
        best
    }

    // Negamax with alpha-beta pruning. The returned score is from the
    // perspective of the side to move.
    fn negamax(&mut self, board: &Board, depth: u32, ply: u32, mut alpha: i32, beta: i32) -> i32 {
        if self.enter_node() {
            return 0;
        }

        if depth == 0 {
            return self.quiescence(board, ply, alpha, beta);
        }

        let mut moves = board.generate_legal_moves();
        if moves.is_empty() {
            // Checkmate or stalemate
            return if is_in_check(board) { mated_score(ply) } else { 0 };
        }

        order_moves(board, &mut moves);
        for m in moves {
            let score = -self.negamax(&board.make_move(&m), depth - 1, ply + 1, -beta, -alpha);
            if self.stopped {
                return 0;
            }
            if score >= beta {
                return beta;
            }
            if score > alpha {
                alpha = score;
            }
        }
        alpha
    }

    // Quiescence search: resolve captures before evaluating, so the
    // horizon never cuts a capture sequence in half. When in check,
    // all evasions are searched instead of standing pat.
    fn quiescence(&mut self, board: &Board, ply: u32, mut alpha: i32, beta: i32) -> i32 {
        if self.enter_node() {
            return 0;
        }

        let in_check = is_in_check(board);
        let mut moves = board.generate_legal_moves();
        if moves.is_empty() {
            // Checkmate or stalemate
            return if in_check { mated_score(ply) } else { 0 };
        }
        if ply >= MAX_PLY {
            // Safety cap below the terminal check, so a mate is never
            // mis-scored as a static eval
            return evaluate_side_to_move(board, self.eval);
        }

        if !in_check {
            // Stand pat: doing nothing is an option when not in check
            let stand_pat = evaluate_side_to_move(board, self.eval);
            if stand_pat >= beta {
                return beta;
            }
            if stand_pat > alpha {
                alpha = stand_pat;
            }
            // Only captures and promotions are searched when not in check
            moves.retain(|m| board.is_capture(m) || m.promotion().is_some());
        }

        order_moves(board, &mut moves);
        for m in moves {
            let score = -self.quiescence(&board.make_move(&m), ply + 1, -beta, -alpha);
            if self.stopped {
                return 0;
            }
            if score >= beta {
                return beta;
            }
            if score > alpha {
                alpha = score;
            }
        }
        alpha
    }

    // Record a node visit and check the clock and stop flag
    // periodically (checking at every node would cost more than it
    // saves). Returns true when the search must stop.
    fn enter_node(&mut self) -> bool {
        self.nodes += 1;
        if self.stopped {
            return true;
        }
        if self.nodes.is_multiple_of(CLOCK_CHECK_NODES) {
            if let Some(deadline) = self.deadline {
                if Instant::now() >= deadline {
                    self.stopped = true;
                }
            }
            if let Some(stop) = self.stop {
                if stop.load(Ordering::Relaxed) {
                    self.stopped = true;
                }
            }
        }
        self.stopped
    }
}

// The score of a checkmated side to move, adjusted by ply so that
// faster mates score higher (and being mated later scores better).
fn mated_score(ply: u32) -> i32 {
    -MATE_SCORE + ply as i32
}

// The evaluation is from White's perspective; the search works from
// the side-to-move perspective, so negate when Black is to move.
fn evaluate_side_to_move(board: &Board, eval: &dyn Evaluate) -> i32 {
    let score = eval.evaluate(board);
    match board.turn() {
        Color::White => score,
        Color::Black => -score,
    }
}

// Is the side to move's king attacked?
fn is_in_check(board: &Board) -> bool {
    match board.king_square(board.turn()) {
        Some(square) => board.is_square_attacked(square, board.turn().opposite()),
        // Kingless positions are invalid, but the search must not panic
        None => false,
    }
}

// Piece ranks for move ordering only. Distinct from the eval's
// material values: ordering needs a monotonic scale, small ranks keep
// the king's huge eval value from distorting capture scores, and the
// search must not couple to the eval's scale (a neural eval has no
// material values).
fn piece_rank(kind: Kind) -> i32 {
    match kind {
        Kind::Pawn => 1,
        Kind::Knight => 2,
        Kind::Bishop => 3,
        Kind::Rook => 4,
        Kind::Queen => 5,
        Kind::King => 6,
    }
}

// Order moves for alpha-beta, highest score first. Score bands:
// capture-promotions (1105..=1165), captures (1004..=1059, MVV-LVA:
// most valuable victim, least valuable attacker), promotions
// (101..=106), quiet moves (0).
fn order_moves(board: &Board, moves: &mut [Move]) {
    moves.sort_by_cached_key(|m| -move_score(board, m));
}

// Score a move for ordering. The move must come from the move
// generator: a piece exists on the start square and the target is a
// valid board square.
fn move_score(board: &Board, m: &Move) -> i32 {
    let mut score = 0;
    if let Some(kind) = m.promotion() {
        score += 100 + piece_rank(kind);
    }
    if board.is_capture(m) {
        let victim = if board.is_en_passant(m) {
            piece_rank(Kind::Pawn)
        } else {
            match board.pieces[m.target() as usize] {
                Some(p) => piece_rank(p.kind),
                None => 0,
            }
        };
        let attacker = match board.pieces[m.start() as usize] {
            Some(p) => piece_rank(p.kind),
            None => 0,
        };
        score += 1000 + 10 * victim - attacker;
    }
    score
}
