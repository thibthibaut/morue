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
        score + bishop_pair_bonus(white_bishops, black_bishops) + endgame_king_bonus(board)
    }
}

// ---- E5-c: mop-up evaluation + endgame king-pawn tropism ----
//
// When one side is clearly winning on material, two classic endgame
// terms (Chess 4.x mop-up, Demoschach king-pawn tropism; see
// experiments/e4/e4-research-eval.md sections 1.15 and 1.18) help
// convert the win: the winning king is drawn toward the losing king
// and toward the pawns, and the losing king is pushed toward the
// edge/corner. The whole term is gated on a material-imbalance
// threshold so it NEVER fires in equal positions (the critical
// guard of experiment E5-c; pinned by tests in src/main.rs).

// Material lead in centipawns (kings excluded) at which the term
// switches on. 300 cp ~ "up a piece": below it the position is not
// decided and king geometry must not distort the score. Gene of
// experiment E5-c (pre-registered start value; sweep candidates
// 200/500 logged in E5-LOG.md).
const MOPUP_MATERIAL_THRESHOLD: i32 = 300;

// Chess 4.x mop-up weights 4.7 and 1.6, stored in tenths of a
// centipawn so the pre-registered gene values are exact:
// bonus = (47 * CMD + 16 * (14 - MD)) / 10, where CMD is the center
// Manhattan distance of the LOSING king (0 in the center, 6 in a
// corner) and MD the Manhattan distance between the kings. The bonus
// grows as the losing king is driven to the edge/corner and as the
// winning king closes in. Maximum ~49 cp: a tie-break-scale term,
// deliberately far below any material value.
const MOPUP_W1_TENTHS: i32 = 47;
const MOPUP_W2_TENTHS: i32 = 16;

// King-pawn tropism class weights (Demoschach 6:3:2 via the E4
// research): the winning king should stay close to its own most
// advanced pawn (6, the promotion candidate it must escort), to the
// nearest enemy pawn (3, the blockade/round-up target), and to its
// remaining pawns (2). morue has no passed/backward pawn
// classification (that is E5-a territory), so the classes are
// approximated by advancement and color as described.
const TROPISM_W_OWN_ADVANCED: i32 = 6;
const TROPISM_W_ENEMY: i32 = 3;
const TROPISM_W_OWN_REST: i32 = 2;

// Centipawns subtracted per unit of weighted-average king-to-pawn
// distance (the research recommends "a few cp per unit"). Gene of
// experiment E5-c; start value 3.
const TROPISM_CP_PER_UNIT: i32 = 3;

// The White-perspective E5-c bonus of a position: mop-up minus the
// tropism penalty, awarded to the winning side (negated for Black).
// Returns 0 when the material lead is below MOPUP_MATERIAL_THRESHOLD
// or when a king is missing (from_fen does not enforce kings; the
// term simply does not apply rather than panicking).
fn endgame_king_bonus(board: &Board) -> i32 {
    let balance = material_balance(board);
    if balance.abs() < MOPUP_MATERIAL_THRESHOLD {
        return 0;
    }
    // Dead-draw exclusions (E5-c review finding B.1): the term converts
    // WON endgames and must never add phantom advantage to positions
    // that are drawn despite the material lead. The material gate alone
    // fires on KBvK/KNvK (a lone minor is >= 300 cp), KNNvK and the
    // wrong-colored-bishop + rook-pawn draw, all label-~0 positions
    // inside the equal bucket this term must not distort.
    if board.has_insufficient_material()
        || is_two_knights_vs_bare_king(board)
        || is_wrong_bishop_rook_pawn_draw(board)
    {
        return 0;
    }
    let winning = if balance > 0 { Color::White } else { Color::Black };
    let (Some(winning_king), Some(losing_king)) = (
        board.king_square(winning),
        board.king_square(winning.opposite()),
    ) else {
        return 0;
    };
    // The net can go negative when the winning king is badly placed
    // (far from the losing king and from every pawn): the term then
    // penalizes the winner's poor king placement, which is the
    // intended gradient. Material (>= 300 cp) always dominates it.
    let bonus = mopup_bonus(winning_king, losing_king)
        - king_pawn_tropism_penalty(board, winning, winning_king);
    match winning {
        Color::White => bonus,
        Color::Black => -bonus,
    }
}

// K + two knights vs a bare king cannot force mate (mate needs a
// defender blunder), so it is a dead draw in practice even though FIDE
// does not call it insufficient material — mate is possible with help —
// and has_insufficient_material deliberately does not cover it. The
// mop-up term must not fire on it (E5-c review finding B.1); E5-b's
// lone-minor scale would zero the term on this family post-merge, but
// this gate check keeps E5-c correct standalone.
fn is_two_knights_vs_bare_king(board: &Board) -> bool {
    // Per side: knight count and count of any other non-king piece.
    let mut knights = [0; 2];
    let mut others = [0; 2];
    for piece in board.pieces.iter().flatten() {
        let side = match piece.color {
            Color::White => 0,
            Color::Black => 1,
        };
        match piece.kind {
            Kind::King => {}
            Kind::Knight => knights[side] += 1,
            _ => others[side] += 1,
        }
    }
    // One side has exactly two knights and nothing else; the other
    // side has only its king.
    (knights[0] == 2 && others[0] == 0 && knights[1] == 0 && others[1] == 0)
        || (knights[1] == 2 && others[1] == 0 && knights[0] == 0 && others[0] == 0)
}

// The textbook wrong-colored-bishop + rook-pawn draw: one side has
// exactly a bishop and a rook pawn (a/h file) against a lone king, the
// bishop's square color differs from the promotion square's (so it can
// never control that square), and the defending king already sits on or
// next to the promotion square. A dead draw; the mop-up term must not
// fire (E5-c review finding B.1). Only the clear case is closed: a
// correct-colored bishop, a non-rook pawn, or a defender king still
// far from the corner all leave the gate open.
fn is_wrong_bishop_rook_pawn_draw(board: &Board) -> bool {
    for strong in [Color::White, Color::Black] {
        let mut bishop: Option<i32> = None;
        let mut pawn: Option<i32> = None;
        let mut strong_others = 0;
        let mut weak_others = 0;
        let mut weak_king: Option<i32> = None;
        for (square, piece) in board.pieces.iter().enumerate() {
            let Some(p) = piece else { continue };
            let sq = square as i32;
            if p.color == strong {
                match p.kind {
                    Kind::King => {}
                    Kind::Bishop if bishop.is_none() => bishop = Some(sq),
                    Kind::Pawn if pawn.is_none() => pawn = Some(sq),
                    _ => strong_others += 1,
                }
            } else {
                match p.kind {
                    Kind::King => weak_king = Some(sq),
                    _ => weak_others += 1,
                }
            }
        }
        let (Some(bishop), Some(pawn), Some(weak_king)) = (bishop, pawn, weak_king) else {
            continue;
        };
        // Exactly one bishop and one pawn on the strong side, nothing
        // but the king on the weak side.
        if strong_others != 0 || weak_others != 0 {
            continue;
        }
        let pawn_file = pawn % 8;
        if pawn_file != 0 && pawn_file != 7 {
            continue; // rook pawns only
        }
        let promo_rank = if strong == Color::White { 7 } else { 0 };
        let promo = pawn_file + 8 * promo_rank;
        // Square color is (file + rank) % 2 with a1 = 0. The bishop is
        // "wrong" when its color differs from the promotion square's.
        if (bishop % 8 + bishop / 8) % 2 == (promo % 8 + promo / 8) % 2 {
            continue;
        }
        // The defending king already on or next to the promotion square.
        let df = (weak_king % 8 - promo % 8).abs();
        let dr = (weak_king / 8 - promo / 8).abs();
        if df.max(dr) <= 1 {
            return true;
        }
    }
    false
}

// Material balance (White minus Black) in centipawns, kings excluded:
// both sides always have their king in a legal game, so kings would
// only cancel out anyway.
fn material_balance(board: &Board) -> i32 {
    let mut balance = 0;
    for piece in board.pieces.iter().flatten() {
        if piece.kind != Kind::King {
            balance += match piece.color {
                Color::White => material_value(piece.kind),
                Color::Black => -material_value(piece.kind),
            };
        }
    }
    balance
}

// Manhattan distance between two board squares (a1 = 0): file and
// rank distance summed. Mirror-symmetric by construction, which is
// what keeps the whole term color-symmetric.
fn manhattan_distance(a: i32, b: i32) -> i32 {
    (a % 8 - b % 8).abs() + (a / 8 - b / 8).abs()
}

// Manhattan distance from a square to the nearest of the four center
// squares (d4, e4, d5, e5): 0 on the center band (files/ranks 3-4),
// growing to 6 in the corners. Rank-symmetric, so it is invariant
// under the color mirror.
fn center_manhattan_distance(square: i32) -> i32 {
    let file = square % 8;
    let rank = square / 8;
    let file_dist = if file < 3 {
        3 - file
    } else if file > 4 {
        file - 4
    } else {
        0
    };
    let rank_dist = if rank < 3 {
        3 - rank
    } else if rank > 4 {
        rank - 4
    } else {
        0
    };
    file_dist + rank_dist
}

// The Chess 4.x mop-up bonus for the winning side: push the losing
// king toward the edge/corner (center Manhattan distance) and keep
// the winning king close to it (14 - Manhattan distance between the
// kings; 14 is the maximum possible distance, corner to corner, so
// the term is always non-negative).
fn mopup_bonus(winning_king: i32, losing_king: i32) -> i32 {
    let cmd = center_manhattan_distance(losing_king);
    let md = manhattan_distance(winning_king, losing_king);
    (MOPUP_W1_TENTHS * cmd + MOPUP_W2_TENTHS * (14 - md)) / 10
}

// The king-pawn tropism penalty for the winning side: the weighted
// average Manhattan distance from the winning king to the nearest
// pawn of each class (own most advanced / enemy / own remaining),
// times TROPISM_CP_PER_UNIT. Closer pawns mean a smaller penalty.
// Classes with no pawn contribute nothing; with no pawns at all the
// penalty is 0 (pure piece endgames get pure mop-up).
fn king_pawn_tropism_penalty(board: &Board, winning: Color, king: i32) -> i32 {
    // First pass: the most advanced own pawn rank (White advances
    // toward rank index 7, Black toward rank index 0).
    let mut advanced_rank: Option<i32> = None;
    for (square, piece) in board.pieces.iter().enumerate() {
        if let Some(p) = piece {
            if p.kind == Kind::Pawn && p.color == winning {
                let rank = square as i32 / 8;
                advanced_rank = Some(match advanced_rank {
                    None => rank,
                    Some(best) => {
                        if winning == Color::White {
                            best.max(rank)
                        } else {
                            best.min(rank)
                        }
                    }
                });
            }
        }
    }
    // Second pass: nearest-pawn distance per class.
    let mut d_own_advanced: Option<i32> = None;
    let mut d_own_rest: Option<i32> = None;
    let mut d_enemy: Option<i32> = None;
    for (square, piece) in board.pieces.iter().enumerate() {
        if let Some(p) = piece {
            if p.kind == Kind::Pawn {
                let distance = manhattan_distance(king, square as i32);
                let slot = if p.color != winning {
                    &mut d_enemy
                } else if Some(square as i32 / 8) == advanced_rank {
                    &mut d_own_advanced
                } else {
                    &mut d_own_rest
                };
                *slot = Some(match *slot {
                    None => distance,
                    Some(best) => best.min(distance),
                });
            }
        }
    }
    let mut weighted = 0;
    let mut weight_sum = 0;
    for (distance, weight) in [
        (d_own_advanced, TROPISM_W_OWN_ADVANCED),
        (d_enemy, TROPISM_W_ENEMY),
        (d_own_rest, TROPISM_W_OWN_REST),
    ] {
        if let Some(d) = distance {
            weighted += weight * d;
            weight_sum += weight;
        }
    }
    if weight_sum == 0 {
        return 0;
    }
    TROPISM_CP_PER_UNIT * weighted / weight_sum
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
