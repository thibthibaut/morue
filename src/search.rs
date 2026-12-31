// Classic alpha-beta search: negamax with move ordering, quiescence
// search, and iterative deepening with a time limit. Scores are from
// the side-to-move perspective (negamax convention); the evaluation is
// from White's perspective, so it is negated when Black is to move.
//
// Phase 4.5 additions: transposition table (probe/store with mate-score
// normalization), killer moves, null-move pruning, and draw knowledge
// (search-path repetition + 50-move rule).

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use crate::board::{Board, Color, Kind, Move};
use crate::eval::Evaluate;
use crate::tt::{probe_score, Flag, TranspositionTable};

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

// Null-move pruning: search the position after passing the turn at a
// reduced depth; if even that fails high, prune the real search.
// Guards keep it away from checks, shallow depths and pawn endgames
// (zugzwang), and consecutive null moves are never allowed. At the
// minimum depth the null search is a quiescence search (captures are
// still resolved), which measurements showed to be a net strength win
// at bullet time controls despite the coarser prune.
const NULL_MOVE_MIN_DEPTH: u32 = 3;
const NULL_MOVE_REDUCTION: u32 = 2;

// Null-move positions are pushed onto the repetition path marked with
// this constant: they never occurred in a real line, so they must not
// count as repetition ancestors (a real key could otherwise collide
// with a null key inside the null subtree).
const NULL_PATH_MARKER: u64 = 0x4E55_4C4C_4D4F_5645; // "NULLMOVE"

// Late move reductions: moves late in the ordering are searched at a
// reduced depth first, and a fail-high on the reduced search triggers
// a full-depth re-search. Exemptions keep tactically sensitive moves
// at full depth: the TT move, killers, captures, promotions, moves
// that give check, and any move while the side to move is in check.
//
// The minimum depth is deliberately high: reductions only happen at
// interior depth >= 5, so iterative-deepening iterations up to depth
// 5 are identical to a search without LMR. That keeps the shallow
// mate and stalemate oracles exact (measured: the KRK mate-in-3
// positions at depth 5 return the same score, move and node count as
// the reference binary); lower values were measured to miss a
// mate-in-3 at depth 5. The reduced search also stays well above
// quiescence (reduced depth >= 3), so a reduction never drops a move
// straight into the capture-only horizon.
const LMR_MIN_DEPTH: u32 = 5;
const LMR_REDUCTION: u32 = 1;
const LMR_LATE_INDEX: usize = 4;

// The 50-move rule: 100 halfmoves without a pawn move or capture.
pub(crate) const FIFTY_MOVE_LIMIT: u32 = 100;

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
    let mut tt = TranspositionTable::new();
    search_with_tt(board, eval, max_depth, time_limit, stop, &mut tt)
}

// Same as search, but with a caller-owned transposition table that
// persists across calls (across `go` commands in the UCI loop). The
// caller clears it on `ucinewgame`. A warm table is worth roughly a
// ply per move: the previous search already covered the opponent's
// likely replies.
pub fn search_with_tt(
    board: &Board,
    eval: &dyn Evaluate,
    max_depth: u32,
    time_limit: Option<Duration>,
    stop: Option<&AtomicBool>,
    tt: &mut TranspositionTable,
) -> SearchResult {
    let mut searcher = Searcher {
        eval,
        deadline: time_limit.map(|limit| Instant::now() + limit),
        stop,
        nodes: 0,
        stopped: false,
        tt,
        killers: [[None; 2]; MAX_PLY as usize],
        // Keys from the root to the current node, the current node last
        path: vec![board.key()],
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
        order_moves(board, &mut moves, &[None, None]);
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
    tt: &'a mut TranspositionTable,
    // Two killer moves per ply: quiet moves that caused a beta cutoff
    killers: [[Option<Move>; 2]; MAX_PLY as usize],
    // Keys from the root to the current node, the current node last
    path: Vec<u64>,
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
        order_moves(board, &mut moves, &[None, None]);
        // The TT best move first, then the previous iteration's best
        let tt_best = self.tt.probe(board.key()).and_then(|e| e.best);
        prioritize(&mut moves, &[tt_best, preferred]);

        let mut best: Option<(Move, i32)> = None;
        let mut alpha = -INF;
        for m in moves {
            let child = board.make_move(&m);
            self.path.push(child.key());
            let score = -self.negamax(&child, depth - 1, 1, -INF, -alpha, true);
            self.path.pop();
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
        if let Some((m, score)) = best {
            self.tt.store(board.key(), depth, score, Flag::Exact, Some(m), 0);
        }
        best
    }

    // Negamax with alpha-beta pruning. The returned score is from the
    // perspective of the side to move.
    fn negamax(
        &mut self,
        board: &Board,
        depth: u32,
        ply: u32,
        mut alpha: i32,
        mut beta: i32,
        allow_null: bool,
    ) -> i32 {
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

        // Draw knowledge: repetition within the search path or the
        // 50-move rule scores as a draw
        if is_draw(board, &self.path) {
            return 0;
        }

        let alpha_orig = alpha;
        let mut tt_best = None;
        if let Some(entry) = self.tt.probe(board.key()) {
            tt_best = entry.best;
            if entry.depth as u32 >= depth {
                let score = probe_score(entry.score, ply);
                match entry.flag {
                    Flag::Exact => return score,
                    Flag::Lower => alpha = alpha.max(score),
                    Flag::Upper => beta = beta.min(score),
                }
                if alpha >= beta {
                    return score;
                }
            }
        }

        // Null-move pruning: if passing the turn still fails high, the
        // position is strong enough to prune the real search
        if allow_null
            && depth >= NULL_MOVE_MIN_DEPTH
            && !is_in_check(board)
            && board.has_non_pawn_material(board.turn())
        {
            let null_board = board.make_null_move();
            self.path.push(null_board.key() ^ NULL_PATH_MARKER);
            let score = -self.negamax(
                &null_board,
                depth - 1 - NULL_MOVE_REDUCTION,
                ply + 1,
                -beta,
                -beta + 1,
                false,
            );
            self.path.pop();
            if self.stopped {
                return 0;
            }
            if score >= beta {
                return beta;
            }
        }

        // Plies beyond the table are clamped into the last slot.
        let ply_index = (ply as usize).min(MAX_PLY as usize - 1);
        order_moves(board, &mut moves, &self.killers[ply_index]);
        // TT best move first, then the scored order (captures, killers,
        // promotions, quiets)
        prioritize(&mut moves, &[tt_best]);

        let in_check = is_in_check(board);
        let mut best_move = None;
        for (index, m) in moves.into_iter().enumerate() {
            let child = board.make_move(&m);
            self.path.push(child.key());
            // LMR: a late move that is tactically quiet gets a
            // reduced-depth search first. The gives-check test comes
            // last: it is the expensive one and only matters when
            // every cheaper exemption passed.
            let reduce = depth >= LMR_MIN_DEPTH
                && index >= LMR_LATE_INDEX
                && !in_check
                && !board.is_capture(&m)
                && m.promotion().is_none()
                && Some(m) != tt_best
                && !self.killers[ply_index].contains(&Some(m))
                && !is_in_check(&child);
            let mut score = if reduce {
                -self.negamax(&child, depth - 1 - LMR_REDUCTION, ply + 1, -beta, -alpha, true)
            } else {
                -self.negamax(&child, depth - 1, ply + 1, -beta, -alpha, true)
            };
            if reduce && !self.stopped && score >= beta {
                // The reduced search failed high: the reduction may
                // have hidden the move's real strength, so re-search
                // at full depth.
                score = -self.negamax(&child, depth - 1, ply + 1, -beta, -alpha, true);
            }
            self.path.pop();
            if self.stopped {
                return 0;
            }
            if score >= beta {
                // A quiet move that causes a cutoff becomes a killer
                if !board.is_capture(&m) && m.promotion().is_none() {
                    self.killers[ply_index][1] = self.killers[ply_index][0];
                    self.killers[ply_index][0] = Some(m);
                }
                self.tt
                    .store(board.key(), depth, beta, Flag::Lower, Some(m), ply);
                return beta;
            }
            if score > alpha {
                alpha = score;
                best_move = Some(m);
            }
        }
        // Store only what the search established: an exact score when a
        // move raised alpha, an upper bound when none did. Alpha raised
        // by the TT probe alone is not stored.
        if best_move.is_some() {
            self.tt
                .store(board.key(), depth, alpha, Flag::Exact, best_move, ply);
        } else if alpha <= alpha_orig {
            self.tt
                .store(board.key(), depth, alpha, Flag::Upper, None, ply);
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
        let mut moves: Vec<Move>;
        if !in_check {
            // Variant C (exactness-preserving perf fix). Cheap checks
            // before move gen; the early stand-pat cutoff is taken only
            // when beta <= 0, where the returned bound stays valid even
            // at a stalemate position (true score 0 >= beta). When
            // beta > 0 the old exact order is kept (legal gen + terminal
            // check before any cutoff), because a cutoff there could
            // return an invalid bound at a stalemate. Captures-only gen
            // with a full-gen terminal fallback keeps stalemate exact on
            // the no-cutoff path. MAX_PLY nodes do a full gen first
            // (rare) so the terminal check stays exact there too.
            if is_draw(board, &self.path) {
                return 0;
            }
            if ply >= MAX_PLY {
                // Rare path: pay the full gen to keep the terminal
                // check exact at the ply cap (old behavior).
                if board.generate_legal_moves().is_empty() {
                    return 0; // stalemate
                }
                return evaluate_side_to_move(board, self.eval);
            }
            let stand_pat = evaluate_side_to_move(board, self.eval);
            if stand_pat >= beta {
                if beta <= 0 {
                    return beta; // sound early cutoff (bound valid at stalemate)
                }
                if board.generate_legal_moves().is_empty() {
                    return 0; // stalemate: exact terminal check first
                }
                return beta; // old behavior: cutoff after terminal check
            }
            if stand_pat > alpha {
                alpha = stand_pat;
            }
            moves = board.generate_legal_captures();
            if moves.is_empty() {
                if board.generate_legal_moves().is_empty() {
                    return 0; // stalemate: exact terminal check preserved
                }
                return alpha;
            }
        } else {
            moves = board.generate_legal_moves();
            if moves.is_empty() {
                // Checkmate or stalemate
                return if in_check { mated_score(ply) } else { 0 };
            }
            if is_draw(board, &self.path) {
                return 0;
            }
            if ply >= MAX_PLY {
                // Safety cap below the terminal check, so a mate is never
                // mis-scored as a static eval
                return evaluate_side_to_move(board, self.eval);
            }
        }

        order_moves(board, &mut moves, &[None, None]);
        for m in moves {
            let child = board.make_move(&m);
            self.path.push(child.key());
            let score = -self.quiescence(&child, ply + 1, -beta, -alpha);
            self.path.pop();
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

// Draw knowledge: the position is a draw if it occurred earlier in the
// search path (repetition), the 50-move rule applies, or the material
// is insufficient to mate. `path` holds the keys from the root to the
// current node, the current node's key last; only earlier occurrences
// count as a repetition.
pub(crate) fn is_draw(board: &Board, path: &[u64]) -> bool {
    if board.has_insufficient_material() {
        return true;
    }
    if board.halfmove_clock() >= FIFTY_MOVE_LIMIT {
        return true;
    }
    let key = board.key();
    path[..path.len().saturating_sub(1)].contains(&key)
}

// Move the given priority moves to the front of the list, in order.
// Moves already placed are skipped, so duplicate priorities are
// harmless. Swaps can slightly disturb the relative order of the
// remaining moves, which is harmless for an ordering heuristic.
fn prioritize(moves: &mut [Move], priority: &[Option<Move>]) {
    let mut pos = 0;
    for p in priority.iter().flatten() {
        if moves[..pos].contains(p) {
            continue;
        }
        if let Some(index) = moves.iter().position(|m| m == p) {
            moves.swap(pos, index);
            pos += 1;
        }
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
// most valuable victim, least valuable attacker), killers (500),
// promotions (101..=106), quiet moves (0). Killers sit between captures
// and the rest, matching the usual TT move -> captures -> killers ->
// quiets ordering.
fn order_moves(board: &Board, moves: &mut [Move], killers: &[Option<Move>; 2]) {
    moves.sort_by_cached_key(|m| -move_score(board, m, killers));
}

// Score a move for ordering. The move must come from the move
// generator: a piece exists on the start square and the target is a
// valid board square.
fn move_score(board: &Board, m: &Move, killers: &[Option<Move>; 2]) -> i32 {
    let mut score = 0;
    if killers.iter().flatten().any(|k| *k == *m) {
        // A killer move from this ply's earlier cutoffs
        score += 500;
    }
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
