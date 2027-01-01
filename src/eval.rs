// Static evaluation of a position, behind a trait so the search can swap
// implementations: BasicEval (material + piece-square tables) now,
// a neural evaluation later. Scores are in centipawns from White's
// perspective: positive is good for White, negative is good for Black.

use crate::board::{Board, Color, Kind};

// Evaluate a position in centipawns from White's perspective.
// The search works from the side-to-move perspective (negamax), so it
// must negate this score when it is Black's turn.
pub trait Evaluate {
    fn evaluate(&self, board: &Board) -> i32;
}

// The basic evaluation: classic material values plus piece-square
// tables, plus a flat bonus for holding the bishop pair
pub struct BasicEval;

impl Evaluate for BasicEval {
    fn evaluate(&self, board: &Board) -> i32 {
        let mut score = 0;
        let phase = game_phase(board);
        let mut white_bishops = 0;
        let mut black_bishops = 0;
        for (square, piece) in board.pieces.iter().enumerate() {
            if let Some(p) = piece {
                let value = material_value(p.kind)
                    + piece_square_value(p.kind, square as i32, p.color, phase);
                score += match p.color {
                    Color::White => value,
                    Color::Black => -value,
                };
                if p.kind == Kind::Bishop {
                    match p.color {
                        Color::White => white_bishops += 1,
                        Color::Black => black_bishops += 1,
                    }
                }
            }
        }
        score + bishop_pair_bonus(white_bishops, black_bishops) + bad_bishop_penalty(board)
            + king_tropism(board, phase)
    }
}

// Bad bishop, conservative form (experiment E7-T2, see E7-LOG.md): a
// bishop whose own pawns sit on its color complex is restricted.
// −10 cp per own pawn on the bishop's color, capped at 3 pawns
// (−30 max per bishop), flat in both phases. Classic sources scale
// −10..−20 per fixed pawn; Fruit's −50 blocked is the aggressive end
// and is deliberately not used here. One scan counts pawns and
// bishops per side and square color; the square color of index s is
// (file + rank) % 2 (a1 = 0 = dark). Under the color mirror both the
// bishop and its own pawns flip square color together, so the term
// negates exactly.
const BAD_BISHOP_PER_PAWN: i32 = 10;
const BAD_BISHOP_PAWN_CAP: i32 = 3;

// The White-perspective bad-bishop penalty of a position: White's
// bishops cost the score, Black's add to it.
fn bad_bishop_penalty(board: &Board) -> i32 {
    // [side][square color] counts; side 0 = White, 1 = Black.
    let mut pawns = [[0; 2]; 2];
    let mut bishops = [[0; 2]; 2];
    for (square, piece) in board.pieces.iter().enumerate() {
        if let Some(p) = piece {
            let side = match p.color {
                Color::White => 0,
                Color::Black => 1,
            };
            let color = (square % 8 + square / 8) % 2;
            match p.kind {
                Kind::Pawn => pawns[side][color] += 1,
                Kind::Bishop => bishops[side][color] += 1,
                _ => {}
            }
        }
    }
    let mut score = 0;
    for side in 0..2 {
        for color in 0..2 {
            let penalty = bishops[side][color]
                * pawns[side][color].min(BAD_BISHOP_PAWN_CAP)
                * BAD_BISHOP_PER_PAWN;
            score += if side == 0 { -penalty } else { penalty };
        }
    }
    score
}

// Flat bonus for holding two or more bishops, in centipawns. The check
// is count-based: any two bishops earn it, including a same-colored
// pair created by promotion. Awarded once per side (further bishops
// add nothing) and symmetric for both colors, so it cancels when both
// sides hold a pair. Valued at 40 cp; tuning sims and measurement
// gates are logged in EXPERIMENTS.md (experiment E2-a).
const BISHOP_PAIR_BONUS: i32 = 40;

// The White-perspective bishop-pair bonus of a position, given each
// side's bishop count.
fn bishop_pair_bonus(white_bishops: i32, black_bishops: i32) -> i32 {
    let mut bonus = 0;
    if white_bishops >= 2 {
        bonus += BISHOP_PAIR_BONUS;
    }
    if black_bishops >= 2 {
        bonus -= BISHOP_PAIR_BONUS;
    }
    bonus
}

// Classic material values in centipawns. In a legal game both sides
// have their king, so the king value cancels out; it just has to
// dominate the rest. from_fen does not enforce this: a kingless
// position simply scores without a king.
fn material_value(kind: Kind) -> i32 {
    match kind {
        Kind::Pawn => 100,
        Kind::Knight => 320,
        Kind::Bishop => 330,
        Kind::Rook => 500,
        Kind::Queen => 900,
        Kind::King => 20_000,
    }
}

// Game phase: the total non-pawn material on the board, both colors.
// Pawns and kings never count. Used to taper the king table and king
// tropism (see tapered_value) between their middlegame and endgame
// forms.
fn game_phase(board: &Board) -> i32 {
    let mut phase = 0;
    for piece in board.pieces.iter().flatten() {
        phase += match piece.kind {
            Kind::Pawn | Kind::King => 0,
            _ => material_value(piece.kind),
        };
    }
    phase
}

// The piece-square bonus of a piece of the given kind and color on the
// given square. The tables are written from White's perspective, one row
// per rank starting at rank 8 (like a printed board diagram). A white
// piece on square s reads the table at the vertically mirrored square
// s ^ 56; a black piece reads it at s directly, because its mirror image
// is the white square the table describes. The king table is tapered by
// the game phase (see tapered_king_value); every other table is phase
// independent.
// square must be a valid board square (0..64); the only caller iterates
// the board's squares.
fn piece_square_value(kind: Kind, square: i32, color: Color, phase: i32) -> i32 {
    let index = match color {
        Color::White => square ^ 56,
        Color::Black => square,
    } as usize;
    match kind {
        Kind::Pawn => PAWN_TABLE[index],
        Kind::Knight => KNIGHT_TABLE[index],
        Kind::Bishop => BISHOP_TABLE[index],
        Kind::Rook => ROOK_TABLE[index],
        Kind::Queen => QUEEN_TABLE[index],
        Kind::King => tapered_king_value(index, phase),
    }
}

// Non-pawn material (both colors) at which the tapered terms are
// fully middlegame again: a queen plus three rooks (2_400 cp), about
// 37% of the starting position's 6_400 cp of non-pawn material. Below
// it the endgame forms fade in linearly, and at phase 0 (bare kings
// and pawns only) they apply exactly. King activity only pays once
// material is genuinely scarce, so the middlegame forms stay dominant
// through the middlegame. Shared by the king table and king tropism.
const PHASE_TAPER_CAP: i32 = 2_400;

// The phase-taper interpolation shared by every tapered term: phase
// >= PHASE_TAPER_CAP yields the middlegame value exactly and phase ==
// 0 the endgame value exactly; in between the division truncates
// toward zero.
fn tapered_value(middlegame: i32, endgame: i32, phase: i32) -> i32 {
    if phase >= PHASE_TAPER_CAP {
        return middlegame;
    }
    (middlegame * phase + endgame * (PHASE_TAPER_CAP - phase)) / PHASE_TAPER_CAP
}

// The tapered king bonus: interpolate between the middlegame table
// (king safety: stay back) and the endgame table (king activity:
// centralize) by the game phase.
fn tapered_king_value(index: usize, phase: i32) -> i32 {
    tapered_value(
        KING_TABLE_MIDDLEGAME[index],
        KING_TABLE_ENDGAME[index],
        phase,
    )
}

// Chebyshev distance between two board squares (the king-move
// distance). Squares must be valid board squares (0..64).
fn chebyshev(a: i32, b: i32) -> i32 {
    let dx = (a % 8 - b % 8).abs();
    let dy = (a / 8 - b / 8).abs();
    dx.max(dy)
}

// King tropism light (experiment E7-T3, see E7-LOG.md): a small
// middlegame bonus for each own piece near the ENEMY king — a
// probabilistic attack-building signal (Crafty-style tropism, clamped
// like Crafty's accumulator). Piece weights follow the Kaufman 6:3:2
// ratio (Q6 / R3 / N2 / B2) scaled by closeness (4 − Chebyshev
// distance; distances 1..=3 count, so adjacent is worth triple); the
// per-side total is capped at 24 cp and tapered to ZERO in the
// endgame (endgame component 0) so endgame king activity is never
// penalized and dead draws are not inflated — the E5-c lesson.
// White-perspective: White's bonus adds to the score, Black's
// subtracts. Kingless FENs skip the term without panicking.
const TROPISM_CAP: i32 = 24;

// The White-perspective king-tropism bonus of a position.
fn king_tropism(board: &Board, phase: i32) -> i32 {
    // King squares per side: side 0 = White, 1 = Black.
    let mut kings = [None; 2];
    for (square, piece) in board.pieces.iter().enumerate() {
        if let Some(p) = piece {
            if p.kind == Kind::King {
                let side = match p.color {
                    Color::White => 0,
                    Color::Black => 1,
                };
                kings[side] = Some(square as i32);
            }
        }
    }
    let mut units = [0; 2];
    for (square, piece) in board.pieces.iter().enumerate() {
        if let Some(p) = piece {
            let side = match p.color {
                Color::White => 0,
                Color::Black => 1,
            };
            let Some(enemy_king) = kings[1 - side] else {
                continue;
            };
            let weight = match p.kind {
                Kind::Knight | Kind::Bishop => 4,
                Kind::Rook => 6,
                Kind::Queen => 12,
                _ => 0,
            };
            if weight == 0 {
                continue;
            }
            let distance = chebyshev(square as i32, enemy_king);
            if (1..=3).contains(&distance) {
                units[side] += weight * (4 - distance);
            }
        }
    }
    let white = tapered_value(units[0].min(TROPISM_CAP), 0, phase);
    let black = tapered_value(units[1].min(TROPISM_CAP), 0, phase);
    white - black
}

// Piece-square tables from the Chess Programming Wiki "Simplified
// Evaluation Function", written from White's perspective, rank 8 first.
const PAWN_TABLE: [i32; 64] = [
     0,   0,   0,   0,   0,   0,   0,   0,
    50,  50,  50,  50,  50,  50,  50,  50,
    10,  10,  20,  30,  30,  20,  10,  10,
     5,   5,  10,  25,  25,  10,   5,   5,
     0,   0,   0,  20,  20,   0,   0,   0,
     5,  -5, -10,   0,   0, -10,  -5,   5,
     5,  10,  10, -20, -20,  10,  10,   5,
     0,   0,   0,   0,   0,   0,   0,   0,
];

const KNIGHT_TABLE: [i32; 64] = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20,   0,   0,   0,   0, -20, -40,
    -30,   0,  10,  15,  15,  10,   0, -30,
    -30,   5,  15,  20,  20,  15,   5, -30,
    -30,   0,  15,  20,  20,  15,   0, -30,
    -30,   5,  10,  15,  15,  10,   5, -30,
    -40, -20,   0,   5,   5,   0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50,
];

const BISHOP_TABLE: [i32; 64] = [
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10,   0,   0,   0,   0,   0,   0, -10,
    -10,   0,   5,  10,  10,   5,   0, -10,
    -10,   5,   5,  10,  10,   5,   5, -10,
    -10,   0,  10,  10,  10,  10,   0, -10,
    -10,  10,  10,  10,  10,  10,  10, -10,
    -10,   5,   0,   0,   0,   0,   5, -10,
    -20, -10, -10, -10, -10, -10, -10, -20,
];

const ROOK_TABLE: [i32; 64] = [
     0,   0,   0,   0,   0,   0,   0,   0,
     5,  10,  10,  10,  10,  10,  10,   5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
     0,   0,   0,   5,   5,   0,   0,   0,
];

const QUEEN_TABLE: [i32; 64] = [
    -20, -10, -10,  -5,  -5, -10, -10, -20,
    -10,   0,   0,   0,   0,   0,   0, -10,
    -10,   0,   5,   5,   5,   5,   0, -10,
     -5,   0,   5,   5,   5,   5,   0,  -5,
      0,   0,   5,   5,   5,   5,   0,  -5,
    -10,   5,   5,   5,   5,   5,   0, -10,
    -10,   0,   5,   0,   0,   0,   0, -10,
    -20, -10, -10,  -5,  -5, -10, -10, -20,
];

// King piece-square tables, written from White's perspective, rank 8
// first. The middlegame table is the original Simplified Evaluation
// Function king table: it rewards keeping the king back. The endgame
// table instead rewards centralization — a small bonus on the central
// squares and their neighbors, zero elsewhere — because an active king
// is strong once little material remains. The endgame table is rank-
// and file-symmetric (centralization does not depend on the home
// rank); the middlegame table deliberately is NOT rank-symmetric —
// king safety means staying back, which is its entire purpose. The
// endgame bonuses are deliberately mild: large swings added noise on
// drawn endgames (see the E1-H1 experiment log).
const KING_TABLE_MIDDLEGAME: [i32; 64] = [
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -10, -20, -20, -20, -20, -20, -20, -10,
     20,  20,   0,   0,   0,   0,  20,  20,
     20,  30,  10,   0,   0,  10,  30,  20,
];

const KING_TABLE_ENDGAME: [i32; 64] = [
     0,   0,   0,   0,   0,   0,   0,   0,
     0,   0,   0,   0,   0,   0,   0,   0,
     0,   0,   5,   5,   5,   5,   0,   0,
     0,   0,   5,  10,  10,   5,   0,   0,
     0,   0,   5,  10,  10,   5,   0,   0,
     0,   0,   5,   5,   5,   5,   0,   0,
     0,   0,   0,   0,   0,   0,   0,   0,
     0,   0,   0,   0,   0,   0,   0,   0,
];
