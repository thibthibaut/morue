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
// tables, plus a flat bonus for holding the bishop pair, plus
// penalties for doubled and isolated pawns
pub struct BasicEval;

impl Evaluate for BasicEval {
    fn evaluate(&self, board: &Board) -> i32 {
        let mut score = pawn_structure_score(board);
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
        score + bishop_pair_bonus(white_bishops, black_bishops)
    }
}

// Pawn-structure score: penalties for doubled and isolated pawns, from
// White's perspective (negative when White's pawn structure is worse).
// Doubled: each pawn beyond the first on a file. Isolated: a pawn with
// no friendly pawns on adjacent files, but only when its color has at
// least two pawns — a lone pawn (K+P vs K) has no pawn structure left
// to weaken. Both colors use the same constants, so the term is
// color-symmetric.
fn pawn_structure_score(board: &Board) -> i32 {
    let mut white_files = [0; 8];
    let mut black_files = [0; 8];
    for (square, piece) in board.pieces.iter().enumerate() {
        if let Some(p) = piece {
            if p.kind == Kind::Pawn {
                match p.color {
                    Color::White => white_files[square % 8] += 1,
                    Color::Black => black_files[square % 8] += 1,
                }
            }
        }
    }
    structure_penalty(&black_files) - structure_penalty(&white_files)
}

// Pawn-structure penalty constants, chosen by an offline additive sim
// over the dev split (eval terms compose linearly, so one engine run
// plus per-FEN pawn-file counts scores any constant pair exactly; the
// sim was validated against the real binary on all dev positions).
// Doubled pawns cost more than isolated ones here: the dev labels
// penalize stacked pawns roughly 2.5x as much as unneighbored ones.
const DOUBLED_PAWN_PENALTY: i32 = 20;
const ISOLATED_PAWN_PENALTY: i32 = 8;

// One color's pawn-structure penalty from its per-file pawn counts:
// DOUBLED_PAWN_PENALTY for each pawn beyond the first on a file, plus
// ISOLATED_PAWN_PENALTY for each pawn on a file whose adjacent files
// hold no friendly pawns (only when the color has 2+ pawns in total).
fn structure_penalty(files: &[i32; 8]) -> i32 {
    let total: i32 = files.iter().sum();
    let mut penalty = 0;
    for file in 0..8 {
        let count = files[file];
        if count == 0 {
            continue;
        }
        penalty += DOUBLED_PAWN_PENALTY * (count - 1);
        if total >= 2 {
            let left = if file > 0 { files[file - 1] } else { 0 };
            let right = if file < 7 { files[file + 1] } else { 0 };
            if left == 0 && right == 0 {
                penalty += ISOLATED_PAWN_PENALTY * count;
            }
        }
    }
    penalty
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
// Pawns and kings never count. Used to taper the king table between
// its middlegame and endgame forms (see tapered_king_value).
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

// Non-pawn material (both colors) at which the king table is fully
// middlegame again: a queen plus three rooks (2_400 cp), about 37% of
// the starting position's 6_400 cp of non-pawn material. Below it the
// endgame table fades in linearly, and at phase 0 (bare kings and
// pawns only) it applies exactly. King activity only pays once
// material is genuinely scarce, so the middlegame table stays
// dominant through the middlegame.
const KING_TAPER_CAP: i32 = 2_400;

// The tapered king bonus: interpolate between the middlegame table
// (king safety: stay back) and the endgame table (king activity:
// centralize) by the game phase. phase >= KING_TAPER_CAP yields the
// middlegame table exactly and phase == 0 the endgame table exactly;
// in between the division truncates toward zero.
fn tapered_king_value(index: usize, phase: i32) -> i32 {
    let middlegame = KING_TABLE_MIDDLEGAME[index];
    if phase >= KING_TAPER_CAP {
        return middlegame;
    }
    let endgame = KING_TABLE_ENDGAME[index];
    (middlegame * phase + endgame * (KING_TAPER_CAP - phase)) / KING_TAPER_CAP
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
