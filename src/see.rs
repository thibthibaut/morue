// Static exchange evaluation (SEE): the material outcome of the capture
// sequence on a target square when both sides recapture optimally,
// least-valuable attacker first (the "swap" algorithm).
//
// The algorithm works on a scratch copy of the square array: every
// recapture vacates its origin square (which uncovers x-ray sliders
// behind it) and lands on the target square. gain[d] holds the net
// material result of the sequence truncated after the capture at depth
// d, from the perspective of the side that made that capture; a
// backward pass then models each side's option to stop the sequence
// (stand pat) instead of recapturing.
//
// Modeled assumptions and known blind spots (deliberate, documented):
// - Pins are ignored: a pinned piece still counts as an attacker, so
//   SEE can undervalue a capture whose only "defender" cannot legally
//   recapture. Legality of the recaptures is never checked.
// - The king is just a very valuable attacker. Capturing with the king
//   when the target square is still attacked looks catastrophic (the
//   king is "recaptured"), which matches reality closely enough:
//   illegal king captures never reach SEE from a legal move list, and
//   legal ones (undefended target) score correctly.
// - A pawn recapturing on its promotion rank is modeled as promoting
//   to a queen.
// - SEE counts captured material only: the promotion gain of a
//   capture-promotion is invisible to it, so capture-promotions can
//   look worse than they are. Callers that prune on SEE must keep
//   promotions.
// - En passant is handled for the initial capture (the victim pawn
//   sits behind the target square); no en passant can arise mid-sequence.

use crate::board::{attackers_to_in, Board, Color, Kind, Move, Piece};

// Material values for SEE only, in centipawns. Defined here rather
// than imported from the eval so the search does not couple to the
// eval's scale (a neural eval has no material values). The king value
// dominates everything else, like in the eval.
fn see_value(kind: Kind) -> i32 {
    match kind {
        Kind::Pawn => 100,
        Kind::Knight => 320,
        Kind::Bishop => 330,
        Kind::Rook => 500,
        Kind::Queen => 900,
        Kind::King => 20_000,
    }
}

// The least valuable attacker of `side` on `target` in the given square
// array: the swap algorithm assumes recapturing with the least valuable
// attacker first is optimal.
fn least_valuable_attacker(
    pieces: &[Option<Piece>; 64],
    target: i32,
    side: Color,
) -> Option<(i32, Piece)> {
    attackers_to_in(pieces, target, side)
        .into_iter()
        .filter_map(|square| pieces[square as usize].map(|p| (square, p)))
        .min_by_key(|(_, p)| see_value(p.kind))
}

// The static exchange evaluation of the capture `m`, in centipawns from
// the perspective of the side making the capture: positive means the
// exchange sequence wins material. `m` must be a capture from the move
// generator (a piece sits on its start square).
pub(crate) fn static_exchange_evaluation(board: &Board, m: &Move) -> i32 {
    // Scratch copy of the squares; recaptures mutate it (see the module
    // comment). Copying 64 options is cheap next to the attack scans.
    let mut pieces = board.pieces;
    let start = m.start();
    let target = m.target();

    let Some(attacker) = pieces[start as usize] else {
        // No piece on the start square: not a real move, no exchange
        return 0;
    };

    // The initial capture. En passant: the victim pawn sits behind the
    // target square and is removed from the scratch board so it cannot
    // block a ray.
    let victim_value = if board.is_en_passant(m) {
        let captured = target - attacker.color.forward_offset();
        if (0..64).contains(&captured) {
            pieces[captured as usize] = None;
        }
        see_value(Kind::Pawn)
    } else {
        match pieces[target as usize] {
            Some(p) => see_value(p.kind),
            None => 0,
        }
    };

    // The (possibly promoted) attacker lands on the target square
    let placed = match m.promotion() {
        Some(kind) => Piece::new(attacker.color, kind),
        None => attacker,
    };
    pieces[start as usize] = None;
    pieces[target as usize] = Some(placed);

    // One slot per capture; a square array holds at most 64 pieces, so
    // the sequence can never exceed 63 captures even on an absurd FEN
    // (from_fen does not validate piece counts, and an overflow here
    // would panic the search thread).
    const MAX_EXCHANGE_PLIES: usize = 64;
    let mut gain = [0; MAX_EXCHANGE_PLIES];
    gain[0] = victim_value;
    let mut depth = 0;
    let mut on_target = placed;
    let mut side = attacker.color.opposite();

    loop {
        if depth + 1 >= MAX_EXCHANGE_PLIES {
            break;
        }
        // The side to move may recapture the piece on the target square
        // with its least valuable attacker, or stand pat (modeled by the
        // backward pass below)
        let Some((from, piece)) = least_valuable_attacker(&pieces, target, side) else {
            break;
        };
        depth += 1;
        // Speculative result of the recapture from `side`'s perspective:
        // it wins the piece on the target square, but the sequence so far
        // netted the opponent gain[depth - 1]
        gain[depth] = see_value(on_target.kind) - gain[depth - 1];
        // Apply the recapture to the scratch board. A pawn landing on its
        // promotion rank promotes (modeled as a queen)
        let promotion_rank = match piece.color {
            Color::White => 7,
            Color::Black => 0,
        };
        let landed = if piece.kind == Kind::Pawn && target / 8 == promotion_rank {
            Piece::new(piece.color, Kind::Queen)
        } else {
            piece
        };
        pieces[from as usize] = None;
        pieces[target as usize] = Some(landed);
        on_target = landed;
        side = side.opposite();
    }

    // Backward pass: at each depth the side to move picks the better of
    // standing pat (worth -gain[depth - 1] to them) and the recapture
    // (gain[depth]); the result for the previous capturer is the negation
    while depth > 0 {
        gain[depth - 1] = -(-gain[depth - 1]).max(gain[depth]);
        depth -= 1;
    }
    gain[0]
}
