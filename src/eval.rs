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
// E6-c endgame recognizers (experiment log: E6-LOG.md)
//
// Eval-level recognizers from the ICCA scout report (experiments/
// icca-scout.md, ideas #2 and #3), with the published conditions
// verified against the primary sources (chessprogramming.org
// "Queen versus Pawn", "KBNK Endgame", "Blockage Detection",
// "Fortress"; en.wikipedia.org "Queen versus pawn endgame").
//
// WIN-FLIP PROTECTION (the E5-b OCB lesson) is the critical guard.
// No recognizer here can flip the sign of a score: the KQKP bonus is
// additive-only (it never zeroes or caps), the KBNK scale never
// reaches zero, and the fortress recognizer caps the advantaged side
// at FORTRESS_DRAW_CAP through cap_advantage's sign-preserving
// min/max form (it reduces the advantage to the cap, never past
// zero). See E6-LOG.md for the exhaustive oracle evidence that the
// pre-registered KQKP draw-cap gene is unsafe and was rejected.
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

// Cap one side's advantage at `cap` centipawns without ever increasing
// the absolute score or flipping its sign: a White advantage above cap
// is reduced to cap, a Black advantage below -cap is raised to -cap,
// and scores already favoring the other side are untouched. The
// min/max form is exactly odd-symmetric, so mirror symmetry of the
// eval is preserved.
pub(crate) fn cap_advantage(score: i32, side: Color, cap: i32) -> i32 {
    match side {
        Color::White => score.min(cap),
        Color::Black => score.max(-cap),
    }
}

// Apply every recognizer whose exact material signature matches.
// Each recognizer either leaves the score untouched or reduces one
// side's advantage; none can flip the sign of the score.
fn apply_endgame_recognizers(board: &Board, counts: &[[u8; 6]; 2], score: i32) -> i32 {
    let mut score = score;
    if let Some(attacker) = kqkp_win_bonus_side(board, counts) {
        score = add_advantage(score, attacker, KQKP_WIN_BONUS);
    }
    if let Some((attacker, distance)) = kbnk_corner_distance(board, counts) {
        score = scale_advantage(score, attacker, distance);
    }
    if let Some(advantaged) = fortress_blocked_side(board, counts) {
        score = cap_advantage(score, advantaged, FORTRESS_DRAW_CAP);
    }
    score
}

// ---------------------------------------------------------------------------
// KQKP: queen vs pawn on the 7th rank (scout idea #3) — WIN-REGION BONUS
//
// NEGATIVE RESULT for the pre-registered draw-cap gene (see E6-LOG.md
// §6.2 for the exhaustive evidence): the scout's published win area
// ("Chebyshev >= 4 to the promotion square AND Manhattan < 8", CPW
// "Queen versus Pawn") was implemented as a draw classifier and
// verified against an independent retrograde oracle
// (tools/retro_oracle.rs) over the complete firing domain (~3.4M
// positions, both sides to move). Result: 20,128 classified-draw
// positions are genuine attacker wins — the guard rejects the gene.
// Ground truth (oracle + en.wikipedia.org "Queen versus pawn
// endgame") shows the opposite of the scout's reading: with the
// defender's rook/bishop pawn on the 7th and the defending king in
// the corner, the attacker wins when its king is CLOSE to the
// promotion square (it covers the corner escape squares, supports
// Qxp, or mates after promotion), and draws when the king is far —
// but even far kings win with specific queen placements (tactical
// shots like Qc1#), so no king-distance-only draw classifier is
// safe. Every geometric draw predicate tested still had win-flips.
//
// Shipped instead: an additive WIN-REGION BONUS. When the attacking
// king stands inside the oracle-verified win box around the
// promotion square (|file delta| <= 4, |rank delta| <= 3), the
// attacker's score gets a bonus. The bonus only ever ADDS to the
// side it favors and only when the score already favors that side,
// so it can never zero, cap or sign-flip anything — the win-flip
// guard holds by construction. Oracle precision of the box region
// over the full domain: 99.6% (RP) / 97.1% (BP) of fired positions
// are true attacker wins in at least one side-to-move variant
// (E6-LOG.md §6.2).
// ---------------------------------------------------------------------------

// GENE KQKP_WIN_BONUS: centipawns added to the attacker's score when
// the attacking king is inside the win box. Gene values tried: 50,
// 100 (results in E6-LOG.md §7).
pub(crate) const KQKP_WIN_BONUS: i32 = 50;

// Win-box half-extents around the promotion square, verified against
// the oracle (E6-LOG.md §6.2): 4 files toward the board center,
// 3 ranks away from the promotion rank.
const KQKP_BOX_FILES: i32 = 4;
const KQKP_BOX_RANKS: i32 = 3;

// Add a bonus to one side's score, only when the score already
// favors that side, so the sign of the score can never change.
// Exactly odd-symmetric, so mirror symmetry of the eval is preserved.
pub(crate) fn add_advantage(score: i32, side: Color, bonus: i32) -> i32 {
    let favors = match side {
        Color::White => score > 0,
        Color::Black => score < 0,
    };
    if !favors {
        return score;
    }
    match side {
        Color::White => score + bonus,
        Color::Black => score - bonus,
    }
}

// Returns the attacker's color when the KQKP win bonus applies:
// exact K+Q vs K+P signature, defender pawn on its 7th rank on a
// rook or bishop file, and the attacking king inside the win box
// around the promotion square.
pub(crate) fn kqkp_win_bonus_side(board: &Board, counts: &[[u8; 6]; 2]) -> Option<Color> {
    let total: u32 = counts.iter().flatten().map(|&c| c as u32).sum();
    if total != 4 {
        return None;
    }
    let (attacker, defender) = kqkp_sides(counts)?;
    let pawn_sq = piece_square(board, defender, Kind::Pawn)?;
    if pawn_sq / 8 != defender.pawn_promotion_rank() {
        return None;
    }
    // File-dependence, explicit: rook and bishop pawns carry the
    // corner win/draw theory (verified files); center and knight
    // pawns on the 7th are wins anyway (Wikipedia) and get no term.
    match pawn_sq % 8 {
        0 | 7 | 2 | 5 => {}
        _ => return None,
    }
    let promo = pawn_sq + defender.forward_offset();
    let att_king = piece_square(board, attacker, Kind::King)?;
    let df = (att_king % 8 - promo % 8).abs();
    let dr = (att_king / 8 - promo / 8).abs();
    if df <= KQKP_BOX_FILES && dr <= KQKP_BOX_RANKS {
        Some(attacker)
    } else {
        None
    }
}

// Which side holds the queen (attacker) and which the pawn (defender)
// under the exact K+Q vs K+P signature.
fn kqkp_sides(counts: &[[u8; 6]; 2]) -> Option<(Color, Color)> {
    for (att, def) in [(Color::White, Color::Black), (Color::Black, Color::White)] {
        let a = &counts[color_index(att)];
        let d = &counts[color_index(def)];
        if a[kind_index(Kind::King)] == 1
            && a[kind_index(Kind::Queen)] == 1
            && a[kind_index(Kind::Pawn)] == 0
            && a[kind_index(Kind::Knight)] == 0
            && a[kind_index(Kind::Bishop)] == 0
            && a[kind_index(Kind::Rook)] == 0
            && d[kind_index(Kind::King)] == 1
            && d[kind_index(Kind::Pawn)] == 1
            && d[kind_index(Kind::Queen)] == 0
            && d[kind_index(Kind::Knight)] == 0
            && d[kind_index(Kind::Bishop)] == 0
            && d[kind_index(Kind::Rook)] == 0
        {
            return Some((att, def));
        }
    }
    None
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

// ---------------------------------------------------------------------------
// Fortress / blockage: ram-fence recognizer in pawn endgames
// (scout idea #2, stretch gene)
//
// Published (chessprogramming.org "Blockage Detection", after David,
// Felner & Netanyahu 2004): a fence of the advancing side's fixed
// (rammed) pawns plus the defender's pawn attacks divides the board
// into two disconnected regions; if the advancing king's flood from
// its base rank cannot reach above the fence, the material advantage
// cannot win and the score must be capped toward draw. Published
// cheap precondition: at least three rams. Published sample position
// (pinned in the tests): 4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w - -.
//
// This array-board port keeps the published fence construction and
// flood test, and adds two conservative guards the bitboard original
// handles with its "drowning" refinement, which is omitted here:
// the flood may not touch any defender pawn, and the kings must sit
// on opposite sides of the fence. Conservative = the recognizer
// fires less often, never on a penetrable fence.
// ---------------------------------------------------------------------------

// GENE FORTRESS_DRAW_CAP: cap applied to the advantaged side's eval
// when the ram fence fires. Gene values tried: 0, 100.
const FORTRESS_DRAW_CAP: i32 = 0;

// Published precondition: at least three rams.
const RAM_FENCE_MIN_RAMS: usize = 3;

// Returns the advantaged side when the ram-fence blockage fires for
// it; None otherwise. Gate: pawn endgame (kings and pawns only) with
// a strict pawn-count advantage.
pub(crate) fn fortress_blocked_side(board: &Board, counts: &[[u8; 6]; 2]) -> Option<Color> {
    // No pieces other than kings and pawns
    for side in counts.iter() {
        if side[kind_index(Kind::Knight)] > 0
            || side[kind_index(Kind::Bishop)] > 0
            || side[kind_index(Kind::Rook)] > 0
            || side[kind_index(Kind::Queen)] > 0
        {
            return None;
        }
    }
    let white_pawns = counts[color_index(Color::White)][kind_index(Kind::Pawn)];
    let black_pawns = counts[color_index(Color::Black)][kind_index(Kind::Pawn)];
    if white_pawns == black_pawns || white_pawns == 0 || black_pawns == 0 {
        return None;
    }
    let advantaged = if white_pawns > black_pawns {
        Color::White
    } else {
        Color::Black
    };
    if ram_fence_blocked(board, advantaged) {
        Some(advantaged)
    } else {
        None
    }
}

// The ram-fence blockage test for the advancing side `adv`. Squares
// are mirrored (rank flip) when adv is Black, so inside this function
// the advancing side always moves toward increasing ranks and the
// defender's pawns attack toward decreasing ranks. Mirroring makes
// the test exactly color-symmetric.
pub(crate) fn ram_fence_blocked(board: &Board, adv: Color) -> bool {
    let mirror = |sq: i32| -> i32 {
        match adv {
            Color::White => sq,
            Color::Black => sq ^ 56,
        }
    };
    // Fixed-capacity stack storage only: the eval hot path must not
    // allocate (binding project philosophy; regression-checked by
    // alloc_check::test_eval_allocates_zero). Bitmaps are used instead
    // of Vecs so that even illegal FEN input cannot overflow a
    // fixed-length list.
    let mut adv_pawns = [false; 64];
    let mut def_pawns = [false; 64];
    let mut adv_king: Option<i32> = None;
    let mut def_king: Option<i32> = None;
    for (square, piece) in board.pieces.iter().enumerate() {
        let Some(p) = piece else { continue };
        let sq = mirror(square as i32);
        match (p.color == adv, p.kind) {
            (true, Kind::Pawn) => adv_pawns[sq as usize] = true,
            (false, Kind::Pawn) => def_pawns[sq as usize] = true,
            (true, Kind::King) => adv_king = Some(sq),
            (false, Kind::King) => def_king = Some(sq),
            _ => return false, // gate checked by the caller; be safe
        }
    }
    let (Some(adv_king), Some(def_king)) = (adv_king, def_king) else {
        return false;
    };
    if !adv_pawns.iter().any(|&p| p) || !def_pawns.iter().any(|&p| p) {
        return false;
    }

    // Rams: advancing pawns with a defender pawn directly in front
    let mut fence = [false; 64];
    let mut rams = 0usize;
    for sq in 0..64i32 {
        if adv_pawns[sq as usize] && sq + 8 < 64 && def_pawns[(sq + 8) as usize] {
            fence[sq as usize] = true;
            rams += 1;
        }
    }
    if rams < RAM_FENCE_MIN_RAMS {
        return false;
    }
    // Extend the fence through advancing pawns blocked by their own
    // rams (published: four successive extensions). Each round reads
    // the previous round's fence, so additions do not cascade within
    // a round (same as the published construction).
    for _ in 0..4 {
        let mut grown = fence;
        for sq in 0..64i32 {
            if adv_pawns[sq as usize]
                && sq + 8 < 64
                && fence[(sq + 8) as usize]
                && !grown[sq as usize]
            {
                grown[sq as usize] = true;
            }
        }
        fence = grown;
    }
    // Add the squares the defender's pawns attack (in the mirrored
    // view they attack toward decreasing ranks)
    for sq in 0..64i32 {
        if !def_pawns[sq as usize] {
            continue;
        }
        for df in [-1, 1] {
            let target = sq - 8 + df;
            if (0..64).contains(&target)
                && (target % 8 - sq % 8).abs() == 1
                && !fence[target as usize]
            {
                fence[target as usize] = true;
            }
        }
    }

    // Flood fill from the advancing side's base rank and everything
    // below the lowest fence square, over the 8-neighborhood, stopping
    // at fence squares (array-board BFS; the published bitboard code
    // does the same fill). Bounded stack: a square is pushed at most
    // once (flood is set at push time), so the depth never exceeds 64.
    let mut min_fence = 63i32;
    let mut max_fence = 0i32;
    for (sq, &is_fence) in fence.iter().enumerate() {
        if is_fence {
            let sq = sq as i32;
            if sq < min_fence {
                min_fence = sq;
            }
            if sq > max_fence {
                max_fence = sq;
            }
        }
    }
    let mut flood = [false; 64];
    let mut stack = [0i32; 64];
    let mut sp = 0usize;
    for sq in 0..64i32 {
        if (sq / 8 == 0 || sq < min_fence) && !fence[sq as usize] {
            flood[sq as usize] = true;
            stack[sp] = sq;
            sp += 1;
        }
    }
    while sp > 0 {
        sp -= 1;
        let sq = stack[sp];
        let file = sq % 8;
        let rank = sq / 8;
        for dr in -1..=1 {
            for df in -1..=1 {
                if dr == 0 && df == 0 {
                    continue;
                }
                let f = file + df;
                let r = rank + dr;
                if !(0..8).contains(&f) || !(0..8).contains(&r) {
                    continue;
                }
                let target = r * 8 + f;
                if flood[target as usize] || fence[target as usize] {
                    continue;
                }
                flood[target as usize] = true;
                stack[sp] = target;
                sp += 1;
            }
        }
    }

    // Breakthrough: the flood reached a square above the highest
    // fence square -> the fence is penetrable, no blockage
    if (0..64i32).any(|sq| flood[sq as usize] && sq > max_fence) {
        return false;
    }
    // Conservative guard replacing the published "drowning"
    // refinement: the flood may not reach any defender pawn
    if (0..64i32).any(|sq| def_pawns[sq as usize] && flood[sq as usize]) {
        return false;
    }
    // The kings must sit on opposite sides of the fence: the
    // advancing king inside the flood, the defending king outside
    if !flood[adv_king as usize] || flood[def_king as usize] {
        return false;
    }
    true
}
