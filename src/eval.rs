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
        // Material census for the endgame recognizers, collected in the
        // same pass as the base terms (the recognizers gate on exact
        // signatures, so the counts must be exact)
        let mut counts = [[0u8; 6]; 2];
        for (square, piece) in board.pieces.iter().enumerate() {
            if let Some(p) = piece {
                let value = material_value(p.kind)
                    + piece_square_value(p.kind, square as i32, p.color, phase);
                score += match p.color {
                    Color::White => value,
                    Color::Black => -value,
                };
                counts[color_index(p.color)][kind_index(p.kind)] += 1;
                if p.kind == Kind::Bishop {
                    match p.color {
                        Color::White => white_bishops += 1,
                        Color::Black => black_bishops += 1,
                    }
                }
            }
        }
        let score = score + bishop_pair_bonus(white_bishops, black_bishops);
        apply_endgame_recognizers(board, &counts, score)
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

// ---------------------------------------------------------------------------
// E6-c endgame recognizer, KBNK-only minimal draft (unverified:
// constructed by deletion from the verified e6-c-lean branch; no
// cargo run since the CPU token was revoked). The pawn-fence cap and
// the queen-vs-pawn bonus stay in PR #14 / PR #6 for comparison.
//
// Eval-level recognizer from the ICCA scout report (experiments/
// icca-scout.md, idea #3), published condition verified against the
// primary source (chessprogramming.org "KBNK Endgame").
//
// WIN-FLIP PROTECTION (the E5-b OCB lesson): the scale never reaches
// zero (d <= 7 < KBNK_SCALE_BASE) and applies only to scores already
// favoring the attacker, so a KBNK win can never be zeroed, capped or
// sign-flipped — the guard holds by construction.
// ---------------------------------------------------------------------------

// Index of a color in the census arrays (White = 0, Black = 1).
pub(crate) fn color_index(color: Color) -> usize {
    match color {
        Color::White => 0,
        Color::Black => 1,
    }
}

// Index of a kind in the census arrays, in declaration order.
pub(crate) fn kind_index(kind: Kind) -> usize {
    match kind {
        Kind::Pawn => 0,
        Kind::Knight => 1,
        Kind::Bishop => 2,
        Kind::Rook => 3,
        Kind::Queen => 4,
        Kind::King => 5,
    }
}

// The material census of a position: piece counts per color, indexed
// by kind. Recognizers gate on exact signatures, so counts must be
// exact. Test-only helper: the eval itself collects the counts inline
// in its single board pass.
#[cfg(test)]
pub(crate) fn census(board: &Board) -> [[u8; 6]; 2] {
    let mut counts = [[0u8; 6]; 2];
    for piece in board.pieces.iter().flatten() {
        counts[color_index(piece.color)][kind_index(piece.kind)] += 1;
    }
    counts
}

// The square of the unique piece of the given color and kind. The
// recognizers call this only under exact-signature gates that
// guarantee at most one such piece; None when absent.
fn piece_square(board: &Board, color: Color, kind: Kind) -> Option<i32> {
    board.pieces.iter().enumerate().find_map(|(square, piece)| {
        match piece {
            Some(p) if p.color == color && p.kind == kind => Some(square as i32),
            _ => None,
        }
    })
}

// Manhattan distance between two squares.
pub(crate) fn manhattan(a: i32, b: i32) -> i32 {
    (a % 8 - b % 8).abs() + (a / 8 - b / 8).abs()
}

// Apply the recognizer whose exact material signature matches.
// It either leaves the score untouched or reduces one side's
// advantage; it cannot flip the sign of the score.
fn apply_endgame_recognizers(board: &Board, counts: &[[u8; 6]; 2], score: i32) -> i32 {
    let mut score = score;
    if let Some((attacker, distance)) = kbnk_corner_distance(board, counts) {
        score = scale_advantage(score, attacker, distance);
    }
    score
}

// ---------------------------------------------------------------------------
// KBNK: bishop + knight vs lone king (scout idea #3)
//
// Published (chessprogramming.org "KBNK Endgame"): mate is delivered
// only in the corner of the bishop's square color, so the eval should
// drive the defending king toward that corner via a corner-distance
// table. The table is Gerd Isenberg's Manhattan distance to the
// closest corner of the bishop's square color (a1/h8 for a dark
// bishop, a8/h1 for a light bishop; a1 is dark), range 0..=7.
//
// GENE KBNK_SCALE_BASE: the attacker's advantage is scaled by
// (KBNK_SCALE_BASE - d) / KBNK_SCALE_BASE where d is the defending
// king's corner distance. The scale is applied only when the score
// already favors the attacker and never reaches zero (d <= 7 <
// base), so a KBNK win can never be zeroed or sign-flipped — the
// win-flip guard holds by construction. Gene values tried: 8, 14.
// ---------------------------------------------------------------------------

const KBNK_SCALE_BASE: i32 = 8;

// Scale one side's advantage by the KBNK corner-distance factor,
// only when the score already favors that side. Integer division
// truncates toward zero, which is odd-symmetric, so mirror symmetry
// of the eval is preserved exactly.
pub(crate) fn scale_advantage(score: i32, side: Color, distance: i32) -> i32 {
    let factor = KBNK_SCALE_BASE - distance;
    let favors = match side {
        Color::White => score > 0,
        Color::Black => score < 0,
    };
    if !favors {
        return score;
    }
    score * factor / KBNK_SCALE_BASE
}

// Published corner distance (CPW "KBNK Endgame", Gerd Isenberg): the
// Manhattan distance of the lone king to the closest corner of the
// bishop's square color — a1/h8 for a dark-squared bishop, a8/h1 for
// a light-squared bishop (a1 is dark: file 0 + rank 0 = 0, even).
// Range 0..=7. Pure function, pinned exhaustively in the tests
// against the published table.
pub(crate) fn kbnk_distance(bishop_sq: i32, def_king_sq: i32) -> i32 {
    let dark = (bishop_sq % 8 + bishop_sq / 8) % 2 == 0;
    let corners: [i32; 2] = if dark { [0, 63] } else { [56, 7] };
    manhattan(def_king_sq, corners[0]).min(manhattan(def_king_sq, corners[1]))
}

// Returns (attacker, corner distance of the defending king) under the
// exact K+B+N vs lone-K signature.
pub(crate) fn kbnk_corner_distance(board: &Board, counts: &[[u8; 6]; 2]) -> Option<(Color, i32)> {
    let total: u32 = counts.iter().flatten().map(|&c| c as u32).sum();
    if total != 4 {
        return None;
    }
    for (att, def) in [(Color::White, Color::Black), (Color::Black, Color::White)] {
        let a = &counts[color_index(att)];
        let d = &counts[color_index(def)];
        let signature = a[kind_index(Kind::King)] == 1
            && a[kind_index(Kind::Bishop)] == 1
            && a[kind_index(Kind::Knight)] == 1
            && a[kind_index(Kind::Pawn)] == 0
            && a[kind_index(Kind::Rook)] == 0
            && a[kind_index(Kind::Queen)] == 0
            && d[kind_index(Kind::King)] == 1
            && d[kind_index(Kind::Pawn)] == 0
            && d[kind_index(Kind::Knight)] == 0
            && d[kind_index(Kind::Bishop)] == 0
            && d[kind_index(Kind::Rook)] == 0
            && d[kind_index(Kind::Queen)] == 0;
        if !signature {
            continue;
        }
        let bishop_sq = piece_square(board, att, Kind::Bishop)?;
        let def_king = piece_square(board, def, Kind::King)?;
        return Some((att, kbnk_distance(bishop_sq, def_king)));
    }
    None
}
