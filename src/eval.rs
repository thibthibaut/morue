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

// ---------------------------------------------------------------------------
// Tunable eval genes (E6-b; this branch e6-b2 is the PAIR=29-only fallback).
//
// Every weight the Texel-style tuner fits lives in this block as one
// `const NAME: i32 = <literal>;` line. The tuner (tools/tune_weights.py,
// branch e6-b) patches these literals BY CONSTANT NAME between the
// markers below — never by value — and verifies exactly one match per
// gene, so keep the markers and exactly one line per gene intact. Units:
// material values and the bishop-pair bonus are centipawns; KING_TAPER_CAP
// is a non-pawn material phase in centipawns; PST_SCALE is a percent
// (100 = the tables exactly as written). PAWN_VALUE and KING_VALUE are
// deliberately NOT genes: the pawn anchors the centipawn scale at 100
// and the king value only has to dominate (it cancels in every legal
// position).
// === TUNABLE GENES (patched by tools/tune_weights.py, branch e6-b) ===
const KNIGHT_VALUE: i32 = 320;
const BISHOP_VALUE: i32 = 330;
const ROOK_VALUE: i32 = 500;
const QUEEN_VALUE: i32 = 900;
// Flat bonus for holding two or more bishops, in centipawns. The check
// is count-based: any two bishops earn it, including a same-colored
// pair created by promotion. Awarded once per side (further bishops
// add nothing) and symmetric for both colors, so it cancels when both
// sides hold a pair. Originally 40 cp (experiment E2-a); re-tuned to
// 29 cp by the E6-b joint weight tuner (tuner and log on branch e6-b).
// This branch (e6-b2) carries ONLY this weight change.
const BISHOP_PAIR_BONUS: i32 = 29;
// Non-pawn material (both colors) at which the king table is fully
// middlegame again: a queen plus three rooks (2_400 cp), about 37% of
// the starting position's 6_400 cp of non-pawn material. Below it the
// endgame table fades in linearly, and at phase 0 (bare kings and
// pawns only) it applies exactly. King activity only pays once
// material is genuinely scarce, so the middlegame table stays
// dominant through the middlegame.
const KING_TAPER_CAP: i32 = 2_400;
// Global piece-square-table scale in percent: every PST entry
// (including both king tables, after tapering) is multiplied by
// PST_SCALE / 100. 100 leaves the tables exactly as written. The
// truncating division is odd-symmetric, so the scale preserves the
// eval's mirror symmetry exactly, and it reads no turn state, so
// turn-independence is preserved too. Added as a gene in E6-b: no
// global scale existed before. Kept at 100 on this branch (e6-b2, the
// PAIR=29-only fallback per review amendment A6); the 100->50 tuning
// lives on branch e6-b and requires the A6 winrate gate + fixed-depth
// A/B before any merge.
const PST_SCALE: i32 = 100;
// === END TUNABLE GENES ===

// Fixed material values that are not tuning genes (see the gene block
// above): the pawn anchors the centipawn scale and the king value only
// has to dominate the rest.
const PAWN_VALUE: i32 = 100;
const KING_VALUE: i32 = 20_000;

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
        score + bishop_pair_bonus(white_bishops, black_bishops)
    }
}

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

// Classic material values in centipawns, routed through the named
// constants so the E6-b tuner can patch them by name. In a legal game
// both sides have their king, so the king value cancels out; it just
// has to dominate the rest. from_fen does not enforce this: a kingless
// position simply scores without a king.
fn material_value(kind: Kind) -> i32 {
    match kind {
        Kind::Pawn => PAWN_VALUE,
        Kind::Knight => KNIGHT_VALUE,
        Kind::Bishop => BISHOP_VALUE,
        Kind::Rook => ROOK_VALUE,
        Kind::Queen => QUEEN_VALUE,
        Kind::King => KING_VALUE,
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
// independent. The raw table entry is then scaled by the global PST_SCALE
// gene (see the gene block). square must be a valid board square (0..64);
// the only caller iterates the board's squares.
fn piece_square_value(kind: Kind, square: i32, color: Color, phase: i32) -> i32 {
    let index = match color {
        Color::White => square ^ 56,
        Color::Black => square,
    } as usize;
    let raw = match kind {
        Kind::Pawn => PAWN_TABLE[index],
        Kind::Knight => KNIGHT_TABLE[index],
        Kind::Bishop => BISHOP_TABLE[index],
        Kind::Rook => ROOK_TABLE[index],
        Kind::Queen => QUEEN_TABLE[index],
        Kind::King => tapered_king_value(index, phase),
    };
    // Global PST scale (percent). The truncating division is
    // odd-symmetric — trunc(-x) = -trunc(x) — so scaling preserves the
    // eval's mirror symmetry exactly; it reads no turn state, so
    // turn-independence holds too.
    (raw * PST_SCALE) / 100
}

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
