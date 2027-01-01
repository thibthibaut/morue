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
// tables, plus a flat bonus for holding the bishop pair, plus E5-b
// drawish endgame scale factors that pull theoretically drawn
// material signatures toward 0.
pub struct BasicEval;

impl Evaluate for BasicEval {
    fn evaluate(&self, board: &Board) -> i32 {
        let mut score = 0;
        let phase = game_phase(board);
        let mut white = SideCensus::default();
        let mut black = SideCensus::default();
        for (square, piece) in board.pieces.iter().enumerate() {
            if let Some(p) = piece {
                let value = material_value(p.kind)
                    + piece_square_value(p.kind, square as i32, p.color, phase);
                score += match p.color {
                    Color::White => value,
                    Color::Black => -value,
                };
                match p.color {
                    Color::White => white.count(p.kind, square as i32, Color::White),
                    Color::Black => black.count(p.kind, square as i32, Color::Black),
                }
            }
        }
        let raw = score + bishop_pair_bonus(white.bishops, black.bishops);
        // E5-b: drawish signatures scale the whole score toward 0.
        // The factor is mirror-invariant and integer division
        // truncates toward zero, so eval(mirror) == -eval(position)
        // holds exactly (see drawish_scale).
        raw * drawish_scale(&white, &black, raw) / SCALE_ONE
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

// ---- E5-b: drawish endgame scale factors ----
//
// Theoretically drawish material signatures scale the whole eval
// toward 0 (experiment E5-b, pre-registered in BASELINE_E5.md; idea
// and starting weights from experiments/e4/e4-research-eval.md
// section 1.14, SF-classic endgame.cpp/evaluate.cpp and Crafty
// evaluate.c). The scale is a factor in 128ths: 128 leaves the score
// untouched, 0 scores the position as a draw. Every signature check
// below is symmetric in the two sides or uses color-agnostic square
// arithmetic, so the mirrored position yields the same factor; with
// integer division truncating toward zero,
// `scale * (-score) / 128 == -(scale * score / 128)`, and the eval
// stays exactly mirror-symmetric. The signatures are mutually
// exclusive by construction; `min` combines them defensively anyway.
// This is eval-level scaling only: the rule-based draw detection in
// the search (is_draw / has_insufficient_material) is untouched.
//
// Win guard (pre-registered): a scale must never flip a clear win.
// - OCB scaling is gated on the raw score staying inside the drawish
//   range, on no clear pawn-material edge, and on no imminent
//   promotion (review MAJOR-1: an about-to-queen pawn is a win that
//   the raw score prices at only ~150cp, below the raw gate), so it
//   cannot touch those clear wins. A raw-score gate alone is NOT a
//   sufficient win guard — clear wins can sit far below 300cp raw.
// - The wrong-bishop and lone-minor signatures only fire on
//   positions that are theoretical draws (no win exists in them);
//   their winning counterparts (defending king out of the corner,
//   right-colored bishop, two bishops) fail the signature and keep
//   their full score.
// - Rook-vs-minor material bounds the raw score well below 300cp,
//   so that scale cannot fire on a clear win either.

// One side's material census for the drawish-signature checks.
// `bishop_square`/`pawn_square` are only meaningful when the matching
// count is exactly one; `king_square` when a king is present.
// `imminent_promotion` is set when any pawn of this side already
// stands on its pre-promotion rank (White's 7th, Black's 2nd): one
// step from queening.
#[derive(Default)]
struct SideCensus {
    pawns: i32,
    knights: i32,
    bishops: i32,
    rooks: i32,
    queens: i32,
    king_square: Option<i32>,
    bishop_square: i32,
    pawn_square: i32,
    imminent_promotion: bool,
}

impl SideCensus {
    fn count(&mut self, kind: Kind, square: i32, color: Color) {
        match kind {
            Kind::Pawn => {
                self.pawns += 1;
                self.pawn_square = square;
                if square / 8 == color.pawn_promotion_rank() {
                    self.imminent_promotion = true;
                }
            }
            Kind::Knight => self.knights += 1,
            Kind::Bishop => {
                self.bishops += 1;
                self.bishop_square = square;
            }
            Kind::Rook => self.rooks += 1,
            Kind::Queen => self.queens += 1,
            Kind::King => self.king_square = Some(square),
        }
    }
}

// The scale that leaves the eval untouched, in 128ths.
const SCALE_ONE: i32 = 128;

// The drawish scale factor of a position, in 128ths.
fn drawish_scale(white: &SideCensus, black: &SideCensus, raw: i32) -> i32 {
    let mut scale = SCALE_ONE;
    scale = scale.min(opposite_bishops_scale(white, black, raw));
    scale = scale.min(wrong_bishop_scale(white, black));
    scale = scale.min(lone_minor_scale(white, black));
    scale = scale.min(rook_vs_minor_scale(white, black));
    scale
}

// E5-b gene: opposite-colored-bishops scale, in 128ths. OCB endgames
// are famously drawish; SF-classic uses 8..50/128 depending on the
// material left.
//
// e5-b3 ABLATION (screen round 1): OCB scaling DISABLED — gene set to
// 128 (= SCALE_ONE, identity), so OCB positions evaluate to raw.
// Only the theoretical-draw zeroing signatures stay active
// (wrong-bishop 0, lone-minor 0); rook-vs-minor is also disabled
// below. Purpose: isolate which signature family drives the e5-b
// full-dev gain (-1.5% round 1) — if this ablation retains most of
// it, the gain is metric-only (zeroing signatures are search-invisible
// per the review); if it drops, OCB/RvM scaling does the work.
const OCB_SCALE: i32 = 128;

// Win-guard gate: OCB scaling applies only while the raw score stays
// inside the drawish range; a clear win is never scaled.
const OCB_MAX_RAW: i32 = 300;

// Opposite-colored bishops: one bishop each on opposite square
// colors, no other non-pawn material on either side, no clear pawn
// edge, no imminent promotion, and no clear win on the board.
fn opposite_bishops_scale(white: &SideCensus, black: &SideCensus, raw: i32) -> i32 {
    if white.bishops != 1 || black.bishops != 1 {
        return SCALE_ONE;
    }
    if white.knights > 0
        || white.rooks > 0
        || white.queens > 0
        || black.knights > 0
        || black.rooks > 0
        || black.queens > 0
    {
        return SCALE_ONE;
    }
    // A vertical mirror flips both square colors, so opposite-ness
    // is mirror-invariant.
    if square_color(white.bishop_square) == square_color(black.bishop_square) {
        return SCALE_ONE;
    }
    if (white.pawns - black.pawns).abs() > 1 {
        return SCALE_ONE;
    }
    // Review MAJOR-1: a pawn already on its pre-promotion rank (White's
    // 7th, Black's 2nd) queens next move — the position is a win, not
    // drawish, regardless of bishop colors (the raw score only prices
    // the pawn at ~150cp, far below OCB_MAX_RAW, so the raw gate alone
    // cannot see this family). Over-exclusion is the conservative
    // direction. The wrong-bishop gate deliberately does NOT get this
    // exclusion: there the corner fortress holds at any pawn rank (the
    // strong king can never defend the promotion square while the lone
    // king sits next to it), so those positions really are draws.
    if white.imminent_promotion || black.imminent_promotion {
        return SCALE_ONE;
    }
    if raw.abs() > OCB_MAX_RAW {
        return SCALE_ONE;
    }
    OCB_SCALE
}

// E5-b gene: wrong-colored bishop + rook pawn vs a lone king scales
// hard toward 0 — a theoretical draw once the defending king sits in
// the promotion corner.
const WRONG_BISHOP_SCALE: i32 = 0;

fn wrong_bishop_scale(white: &SideCensus, black: &SideCensus) -> i32 {
    wrong_bishop_one_side(white, black, Color::White)
        .min(wrong_bishop_one_side(black, white, Color::Black))
}

// Strong side: king + one bishop + one pawn, nothing else; weak
// side: a lone king. The pawn must be a rook pawn, the bishop must
// be unable to ever control the promotion square (wrong square
// color — a bishop never changes color), and the lone king must
// already sit in the promotion corner (Chebyshev distance <= 1):
// then it cannot be driven out and the game is drawn. Finer
// king-distance rules (Uri's rule) are a possible refinement.
fn wrong_bishop_one_side(strong: &SideCensus, weak: &SideCensus, strong_color: Color) -> i32 {
    if strong.king_square.is_none()
        || strong.bishops != 1
        || strong.pawns != 1
        || strong.knights > 0
        || strong.rooks > 0
        || strong.queens > 0
        || !is_lone_king(weak)
    {
        return SCALE_ONE;
    }
    let pawn_file = strong.pawn_square % 8;
    if pawn_file != 0 && pawn_file != 7 {
        return SCALE_ONE;
    }
    let promo_rank = if strong_color == Color::White { 7 } else { 0 };
    let promo_square = promo_rank * 8 + pawn_file;
    if square_color(strong.bishop_square) == square_color(promo_square) {
        return SCALE_ONE;
    }
    let Some(king_square) = weak.king_square else {
        return SCALE_ONE;
    };
    if chebyshev(king_square, promo_square) > 1 {
        return SCALE_ONE;
    }
    WRONG_BISHOP_SCALE
}

// E5-b gene: king + one minor, or king + two knights, vs a lone king
// cannot force mate, so the static eval scales to 0. The search
// already scores KBvK/KNvK as draws (has_insufficient_material);
// this aligns the static eval with that knowledge and adds KNNvK,
// which the rule-based detection deliberately leaves out.
const LONE_MINOR_SCALE: i32 = 0;

fn lone_minor_scale(white: &SideCensus, black: &SideCensus) -> i32 {
    lone_minor_one_side(white, black).min(lone_minor_one_side(black, white))
}

fn lone_minor_one_side(strong: &SideCensus, weak: &SideCensus) -> i32 {
    if !is_lone_king(weak)
        || strong.king_square.is_none()
        || strong.pawns > 0
        || strong.rooks > 0
        || strong.queens > 0
    {
        return SCALE_ONE;
    }
    let minors = strong.knights + strong.bishops;
    // One minor never mates and two knights cannot force it; two
    // bishops or bishop + knight can, so they keep their full score.
    let cannot_force_mate = minors == 1 || (minors == 2 && strong.knights == 2);
    if cannot_force_mate {
        LONE_MINOR_SCALE
    } else {
        SCALE_ONE
    }
}

// E5-b gene (optional term): rook vs a single minor with no pawns is
// drawish but not dead, so it scales only moderately. Material bounds
// the raw score of this signature well below 300cp, so the scale can
// never fire on a clear win.
//
// e5-b3 ABLATION (screen round 1): rook-vs-minor scaling DISABLED —
// gene set to 128 (= SCALE_ONE, identity); see OCB_SCALE above.
const ROOK_VS_MINOR_SCALE: i32 = 128;

fn rook_vs_minor_scale(white: &SideCensus, black: &SideCensus) -> i32 {
    rook_vs_minor_one_side(white, black).min(rook_vs_minor_one_side(black, white))
}

fn rook_vs_minor_one_side(strong: &SideCensus, weak: &SideCensus) -> i32 {
    // Strong side: king + exactly one rook, nothing else.
    if strong.king_square.is_none()
        || strong.rooks != 1
        || strong.pawns > 0
        || strong.knights > 0
        || strong.bishops > 0
        || strong.queens > 0
    {
        return SCALE_ONE;
    }
    // Weak side: king + exactly one minor, nothing else.
    if weak.king_square.is_none()
        || weak.pawns > 0
        || weak.rooks > 0
        || weak.queens > 0
        || weak.knights + weak.bishops != 1
    {
        return SCALE_ONE;
    }
    ROOK_VS_MINOR_SCALE
}

// Is this side a bare king?
fn is_lone_king(side: &SideCensus) -> bool {
    side.king_square.is_some()
        && side.pawns == 0
        && side.knights == 0
        && side.bishops == 0
        && side.rooks == 0
        && side.queens == 0
}

// The square color of a board square (a1 = 0), which a bishop never
// changes. A vertical mirror flips the color of every square, so
// comparisons between two squares stay mirror-invariant.
fn square_color(square: i32) -> i32 {
    (square % 8 + square / 8) % 2
}

// Chebyshev distance between two board squares: a king's move count.
fn chebyshev(a: i32, b: i32) -> i32 {
    let file_distance = (a % 8 - b % 8).abs();
    let rank_distance = (a / 8 - b / 8).abs();
    file_distance.max(rank_distance)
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
