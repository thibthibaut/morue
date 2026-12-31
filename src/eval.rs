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
// tables, plus a flat bonus for holding the bishop pair, plus the
// tapered passed-pawn term (experiment E5-a)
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
                if p.kind == Kind::Pawn {
                    // The passed-pawn bonus is computed from the
                    // passer's perspective; negate it for Black to
                    // keep the White-perspective total.
                    let bonus = passed_pawn_bonus(board, square as i32, p.color, phase);
                    score += match p.color {
                        Color::White => bonus,
                        Color::Black => -bonus,
                    };
                }
            }
        }
        score + bishop_pair_bonus(white_bishops, black_bishops)
    }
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
// Pawns and kings never count. Used to taper the king table and the
// passed-pawn bonus between their middlegame and endgame forms (see
// tapered_value).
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

// Non-pawn material (both colors) at which the evaluation is fully
// middlegame again: a queen plus three rooks (2_400 cp), about 37% of
// the starting position's 6_400 cp of non-pawn material. Below it the
// endgame terms fade in linearly, and at phase 0 (bare kings and
// pawns only) they apply exactly. Shared by every tapered term: the
// king table and the passed-pawn bonus (see tapered_value).
const PHASE_TAPER_CAP: i32 = 2_400;

// Interpolate between a middlegame and an endgame value by the game
// phase. phase >= PHASE_TAPER_CAP yields the middlegame value exactly
// and phase == 0 the endgame value exactly; in between the division
// truncates toward zero.
fn tapered_value(middlegame: i32, endgame: i32, phase: i32) -> i32 {
    if phase >= PHASE_TAPER_CAP {
        return middlegame;
    }
    (middlegame * phase + endgame * (PHASE_TAPER_CAP - phase)) / PHASE_TAPER_CAP
}

// The tapered king bonus: interpolate between the middlegame table
// (king safety: stay back) and the endgame table (king activity:
// centralize) by the game phase. King activity only pays once
// material is genuinely scarce, so the middlegame table stays
// dominant through the middlegame.
fn tapered_king_value(index: usize, phase: i32) -> i32 {
    tapered_value(KING_TABLE_MIDDLEGAME[index], KING_TABLE_ENDGAME[index], phase)
}

// ---- Passed pawns (experiment E5-a: tapered + king interaction) ----
//
// A passed pawn has no enemy pawn on its own or an adjacent file on
// any rank ahead of it. The bonus grows with the pawn's relative rank
// and is tapered between a middlegame and an endgame table by the same
// phase plumbing as the king PST. Two interaction genes modify it:
// the defending king's distance to the promotion square scales the
// rank bonus down (a nearby king catches the passer), and an
// unstoppable passer (rule of the square) earns a large flat bonus.
// Unlike the rejected E1-H2 attempt (a flat rank table with no taper
// and no king interaction), every gene here is pre-registered in
// BASELINE_E5.md; the starting tables come from the E4 research
// survey (experiments/e4/e4-research-eval.md, section 1.2).

// Rank bonus by relative rank: index 0 is the pawn's home rank, index
// 5 is one step from promotion. Gene table A ("fruit-mid"): inside
// the Fruit ranges from the E4 survey (mg +10..+70, eg +20..+140).
// Swept locally against tables B ("madchess") and C ("conservative");
// see E5-LOG.md.
const PASSED_PAWN_MG: [i32; 6] = [10, 15, 25, 40, 55, 70];
const PASSED_PAWN_EG: [i32; 6] = [20, 35, 55, 80, 110, 140];

// Percentage of the rank bonus that survives the defending king's
// Chebyshev distance to the promotion square: a king on or next to
// the promotion square catches the passer, so the bonus shrinks to
// nothing; from distance 4 on the king is too far and the bonus
// applies in full.
const PASSED_KING_DISTANCE_PCT: [i32; 8] = [0, 25, 50, 75, 100, 100, 100, 100];

// Flat bonus for a passer that cannot be caught at all (rule of the
// square, see is_unstoppable_passer). Fruit's UnstoppablePasser is
// 800; MadChess goes up to 775.
const UNSTOPPABLE_PASSER_BONUS: i32 = 800;

// The passed-pawn bonus of the pawn on `square`, from the passer's
// own perspective (always >= 0; the caller negates for Black). Zero
// when the pawn is not passed. `square` must hold a pawn of `color`;
// the only caller iterates the board's squares.
fn passed_pawn_bonus(board: &Board, square: i32, color: Color, phase: i32) -> i32 {
    let rank = square / 8;
    // Relative rank: 0 on the home rank, 5 one step from promotion.
    // Pawns on the first or eighth rank (only reachable through
    // invalid FENs) are inert and earn nothing.
    let rel = match color {
        Color::White => rank - 1,
        Color::Black => 6 - rank,
    };
    if !(0..6).contains(&rel) || !is_passed_pawn(board, square, color) {
        return 0;
    }
    let mut bonus = tapered_value(
        PASSED_PAWN_MG[rel as usize],
        PASSED_PAWN_EG[rel as usize],
        phase,
    );
    let file = square % 8;
    let promotion_square = match color {
        Color::White => 56 + file,
        Color::Black => file,
    };
    let enemy_king = board.king_square(color.opposite());
    if let Some(king) = enemy_king {
        let distance = chebyshev(king, promotion_square);
        bonus = bonus * PASSED_KING_DISTANCE_PCT[distance as usize] / 100;
    }
    if is_unstoppable_passer(board, square, color, promotion_square, enemy_king) {
        bonus += UNSTOPPABLE_PASSER_BONUS;
    }
    bonus
}

// Is the pawn on `square` passed? No enemy pawn may stand on the same
// or an adjacent file on any rank ahead of it, and no own pawn may
// stand ahead on the same file: the back twin of a doubled pair can
// never advance past its own pawn, so it is not a passer (the E4
// survey lists scoring it as a classic pitfall). Own pawns on
// adjacent files do not matter: connected passers are both passed.
fn is_passed_pawn(board: &Board, square: i32, color: Color) -> bool {
    let file = square % 8;
    let forward = color.forward_offset();
    let mut target = square + forward;
    while (0..64).contains(&target) {
        for df in [-1, 0, 1] {
            if !(0..8).contains(&(file + df)) {
                continue;
            }
            // target and target + df share a rank; the file check
            // above keeps the scan on the board (no wraparound).
            if let Some(p) = board.pieces[(target + df) as usize] {
                if p.kind == Kind::Pawn && (p.color != color || df == 0) {
                    return false;
                }
            }
        }
        target += forward;
    }
    true
}

// Can the passer promote no matter what the defender does? Three
// conditions, all deliberate:
// 1. The defending side has no pieces left to blockade with (only its
//    king and pawns). With a minor or major left the trajectory can
//    still be blocked, so the search decides (E4 survey pitfall).
// 2. Every square ahead on the pawn's file up to the promotion square
//    is empty: a blocked passer cannot run, whatever the race math
//    says.
// 3. Rule of the square in its conservative, side-to-move-independent
//    reading: the pawn's steps to promotion (capped at 5, because the
//    double push saves one step from the home rank) must be at least
//    two fewer than the defending king's Chebyshev distance to the
//    promotion square — i.e. the pawn promotes even when the
//    defending king moves first. Keeping the eval independent of the
//    side to move preserves the pinned turn-independence property.
fn is_unstoppable_passer(
    board: &Board,
    square: i32,
    color: Color,
    promotion_square: i32,
    enemy_king: Option<i32>,
) -> bool {
    let Some(king) = enemy_king else {
        return false;
    };
    if board.has_non_pawn_material(color.opposite()) {
        return false;
    }
    let forward = color.forward_offset();
    let mut target = square + forward;
    while (0..64).contains(&target) {
        if board.pieces[target as usize].is_some() {
            return false;
        }
        if target == promotion_square {
            break;
        }
        target += forward;
    }
    let pawn_steps = chebyshev(square, promotion_square).min(5);
    let king_steps = chebyshev(king, promotion_square);
    pawn_steps + 1 < king_steps
}

// Chebyshev distance between two squares: the number of king moves
// between them. Both squares must be valid board squares (0..64).
fn chebyshev(a: i32, b: i32) -> i32 {
    (a % 8 - b % 8).abs().max((a / 8 - b / 8).abs())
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
