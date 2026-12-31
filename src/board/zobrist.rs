// Zobrist hashing: a position key built by XORing random 64-bit values
// per piece-square, castling right, en passant file and side to move.
// The tables are generated at compile time by a splitmix64 PRNG with a
// fixed seed ("MORUESEC" in ASCII), so keys are deterministic across
// runs and platforms, with no external entropy and zero dependencies.

use super::piece::{Color, Kind, Piece};
use super::{Board, CastlingRights};

// splitmix64: a tiny, well-distributed 64-bit PRNG
const fn splitmix64(state: &mut u64) -> u64 {
    *state = state.wrapping_add(0x9E37_79B9_7F4A_7C15);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

const fn build_keys() -> ([[u64; 64]; 12], [u64; 16], [u64; 8], u64) {
    // "MORUESEC" in ASCII, as the fixed PRNG seed
    let mut state = 0x4D4F_5255_4553_4643u64;

    // 12 piece kinds (2 colors x 6 kinds) x 64 squares
    let mut piece_keys = [[0u64; 64]; 12];
    let mut i = 0;
    while i < 12 {
        let mut square = 0;
        while square < 64 {
            piece_keys[i][square] = splitmix64(&mut state);
            square += 1;
        }
        i += 1;
    }

    // 16 castling rights combinations (4-bit mask)
    let mut castling_keys = [0u64; 16];
    let mut i = 0;
    while i < 16 {
        castling_keys[i] = splitmix64(&mut state);
        i += 1;
    }

    // 8 en passant files
    let mut ep_keys = [0u64; 8];
    let mut i = 0;
    while i < 8 {
        ep_keys[i] = splitmix64(&mut state);
        i += 1;
    }

    let side_key = splitmix64(&mut state);
    (piece_keys, castling_keys, ep_keys, side_key)
}

const KEYS: ([[u64; 64]; 12], [u64; 16], [u64; 8], u64) = build_keys();

pub(crate) const PIECE_KEYS: [[u64; 64]; 12] = KEYS.0;
pub(crate) const CASTLING_KEYS: [u64; 16] = KEYS.1;
pub(crate) const EP_KEYS: [u64; 8] = KEYS.2;
pub(crate) const SIDE_KEY: u64 = KEYS.3;

// The key of a piece on a square. Pieces are indexed by color then kind
// (declaration order: White/Black x Pawn..King).
pub(crate) fn piece_key(piece: Piece, square: i32) -> u64 {
    PIECE_KEYS[piece.color as usize * 6 + piece.kind as usize][square as usize]
}

// The key of a castling rights combination, as a 4-bit mask:
// white short, white long, black short, black long.
pub(crate) fn castling_key(white: CastlingRights, black: CastlingRights) -> u64 {
    let mask = (white.short_side as usize)
        | ((white.long_side as usize) << 1)
        | ((black.short_side as usize) << 2)
        | ((black.long_side as usize) << 3);
    CASTLING_KEYS[mask]
}

// The key of an en passant square; only the file matters.
pub(crate) fn ep_key(en_passant: Option<i32>) -> u64 {
    match en_passant {
        Some(square) => EP_KEYS[(square % 8) as usize],
        None => 0,
    }
}

// The key of the side to move: White contributes nothing, Black XORs
// SIDE_KEY, so flipping the turn always XORs SIDE_KEY.
pub(crate) fn side_key(turn: Color) -> u64 {
    match turn {
        Color::White => 0,
        Color::Black => SIDE_KEY,
    }
}

// Compute a position key from scratch. Used by from_fen, and by tests
// as the oracle for the incremental updates in make_move.
pub(crate) fn compute_key(board: &Board) -> u64 {
    let mut key = 0u64;
    for (square, piece) in board.pieces.iter().enumerate() {
        if let Some(p) = piece {
            key ^= piece_key(*p, square as i32);
        }
    }
    key ^= castling_key(board.white_castling_rights, board.black_castling_rights);
    key ^= ep_key(board.en_passant);
    key ^= side_key(board.turn);
    key
}

// Compute the pawn-structure key from scratch: the XOR of the piece
// keys of every pawn on the board, both colors. Castling rights, en
// passant and the side to move are deliberately excluded, so positions
// that differ only in those share a pawn key. Used by from_fen, and by
// tests as the oracle for the incremental updates in make_move.
pub(crate) fn compute_pawn_key(board: &Board) -> u64 {
    let mut key = 0u64;
    for (square, piece) in board.pieces.iter().enumerate() {
        if let Some(p) = piece.filter(|p| p.kind == Kind::Pawn) {
            key ^= piece_key(p, square as i32);
        }
    }
    key
}
