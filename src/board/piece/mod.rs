use crate::board::Move;
use crate::Board;

#[derive(Copy, Clone, Debug, PartialEq)]
pub enum Kind {
    Pawn,
    Knight,
    Bishop,
    Rook,
    Queen,
    King,
}

#[derive(Copy, Clone, Debug, PartialEq)]
pub enum Color {
    White,
    Black,
}

#[derive(Copy, Clone)]
pub struct Piece {
    pub kind: Kind,
    pub color: Color,
}

pub fn make_piece(color: Color, kind: Kind) -> Option<Piece> {
    Some(Piece { color, kind })
}

impl Color {
    pub fn opposite(&self) -> Self {
        if *self == Color::Black {
            Color::White
        } else {
            Color::Black
        }
    }
}

// Generate the pseudo-legal moves of a single piece
pub fn generate_piece_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    match p.kind {
        Kind::Pawn => generate_pawn_moves(p, square, board, moves),
        Kind::Knight => generate_knight_moves(p, square, board, moves),
        Kind::Bishop => generate_bishop_moves(p, square, board, moves),
        Kind::Rook => generate_rook_moves(p, square, board, moves),
        Kind::Queen => generate_queen_moves(p, square, board, moves),
        Kind::King => generate_king_moves(p, square, board, moves),
    }
}
fn generate_pawn_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    let promotion_rank = if p.color == Color::White { 6 } else { 1 };
    let start_rank = if p.color == Color::White { 1 } else { 6 };
    let direction_offset: i32 = if p.color == Color::White { 8 } else { -8 };

    let rank = square / 8;

    // Let's see what is just in front of us
    let target_square = square + direction_offset;
    // Break if we are on the last rank
    if target_square < 0 || target_square >= 64 {
        return;
    }

    // If there is no piece blocking the move
    if board.pieces[target_square as usize].is_none() {
        push_pawn_move(moves, square, target_square, rank, promotion_rank);

        // Handle 2 square move on start rank
        if rank == start_rank {
            let double_target_square = square + 2 * direction_offset;
            if board.pieces[double_target_square as usize].is_none() {
                moves.push(Move::new(square, double_target_square));
            }
        }
    }

    // Handle captures
    // Captures are +-1 from the square in front of us
    let opposite_color = p.color.opposite();
    let file = square % 8;

    for capture_square in [target_square - 1, target_square + 1] {
        // Check boundaries: the capture square must be on the board and on
        // an adjacent file (no wrapping around the files)
        if capture_square < 0 || capture_square >= 64 {
            continue;
        }
        if (capture_square % 8 - file).abs() != 1 {
            continue;
        }

        if let Some(target_piece) = board.pieces[capture_square as usize] {
            if target_piece.color == opposite_color {
                push_pawn_move(moves, square, capture_square, rank, promotion_rank);
            }
        } else {
            // An empty capture square can still be an en passant capture;
            // is_en_passant validates the en passant square and the
            // captured pawn behind it
            let m = Move::new(square, capture_square);
            if board.is_en_passant(&m) {
                moves.push(m);
            }
        }
    }
    // End capture handling
}

// Push a pawn move to `target_square`, generating the four possible
// promotions when the pawn reaches the last rank
fn push_pawn_move(
    moves: &mut Vec<Move>,
    square: i32,
    target_square: i32,
    rank: i32,
    promotion_rank: i32,
) {
    // If we're on the last rank
    if rank == promotion_rank {
        moves.push(Move::new_with_promotion(
            square,
            target_square,
            Some(Kind::Queen),
        ));
        moves.push(Move::new_with_promotion(
            square,
            target_square,
            Some(Kind::Rook),
        ));
        moves.push(Move::new_with_promotion(
            square,
            target_square,
            Some(Kind::Bishop),
        ));
        moves.push(Move::new_with_promotion(
            square,
            target_square,
            Some(Kind::Knight),
        ));
    } else {
        // Normal case
        moves.push(Move::new(square, target_square));
    }
}

fn generate_knight_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    // Table of possible knight moves according to file position
    let knight_moves: [&[i32]; 8] = [
        &[-6, -15, 10, 17],
        &[-6, -15, -17, 10, 15, 17],
        &[-6, -10, -15, -17, 6, 10, 15, 17],
        &[-6, -10, -15, -17, 6, 10, 15, 17],
        &[-6, -10, -15, -17, 6, 10, 15, 17],
        &[-6, -10, -15, -17, 6, 10, 15, 17],
        &[-10, -15, -17, 6, 15, 17],
        &[-10, -17, 6, 15],
    ];

    let file = square % 8;
    let current_moves = knight_moves[file as usize];

    for offset in current_moves.iter() {
        let target_square = square + offset;

        // Skip squares that are not on the board
        if target_square < 0 || target_square >= 64 {
            continue;
        }

        if let Some(target_piece) = board.pieces[target_square as usize] {
            // Skip if the piece is of the same color
            if target_piece.color == p.color {
                continue;
            }
            // Create a capture move
            moves.push(Move::new(square, target_square));
        } else {
            // The square is free, the knight can go there
            moves.push(Move::new(square, target_square));
        }
    }
}

fn explore_direction(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>, step: i32) {
    let mut target_square = square + step;
    let mut previous_file = square % 8;

    while target_square >= 0 && target_square < 64 {
        // Stop when we wrap-around the files
        if (previous_file == 0 && (target_square % 8) == 7)
            || (previous_file == 7 && (target_square % 8) == 0)
        {
            break;
        }
        previous_file = target_square % 8;

        if let Some(target_piece) = board.pieces[target_square as usize] {
            if target_piece.color != p.color {
                // Create a capture move
                moves.push(Move::new(square, target_square));
                break;
            } else {
                // We hit a friend piece we need to stop here
                break;
            }
        } else {
            // The square is free we can go
            moves.push(Move::new(square, target_square));
        }
        target_square += step;
    }
}

fn generate_rook_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    // Exploring upwards (+8)
    explore_direction(p, square, board, moves, 8);
    // Exploring downwards (-8)
    explore_direction(p, square, board, moves, -8);
    // Exploring left (-1)
    explore_direction(p, square, board, moves, -1);
    // Exploring right (+1)
    explore_direction(p, square, board, moves, 1);
}

fn generate_bishop_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    // Exploring the diagonals
    explore_direction(p, square, board, moves, 9);
    explore_direction(p, square, board, moves, -9);
    explore_direction(p, square, board, moves, 7);
    explore_direction(p, square, board, moves, -7);
}

fn generate_queen_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    // The queen moves like a rook and a bishop
    generate_rook_moves(p, square, board, moves);
    generate_bishop_moves(p, square, board, moves);
}

fn generate_king_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    // The king can move one square in any direction
    let file = square % 8;

    for offset in [8, -8, 1, -1, 9, -9, 7, -7] {
        let target_square = square + offset;

        // Skip squares that are not on the board
        if target_square < 0 || target_square >= 64 {
            continue;
        }

        // Skip squares that wrap around the files
        let target_file = target_square % 8;
        if (file == 0 && target_file == 7) || (file == 7 && target_file == 0) {
            continue;
        }

        if let Some(target_piece) = board.pieces[target_square as usize] {
            // Skip if the piece is of the same color
            if target_piece.color == p.color {
                continue;
            }
            // Create a capture move
            moves.push(Move::new(square, target_square));
        } else {
            // The square is free, the king can go there
            moves.push(Move::new(square, target_square));
        }
    }

    generate_castling_moves(p, square, board, moves);
}

fn generate_castling_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    // Castling rights and starting squares depend on the color
    let (castling_rights, king_square, short_rook_square, long_rook_square) = match p.color {
        Color::White => (&board.white_castling_rights, 4, 7, 0),
        Color::Black => (&board.black_castling_rights, 60, 63, 56),
    };

    // Castling is only possible when the king is on its starting square
    if square != king_square {
        return;
    }

    // Short side: the squares between the king and the rook must be empty
    // and the rook must still be on its starting square
    if castling_rights.short_side
        && board.pieces[(king_square + 1) as usize].is_none()
        && board.pieces[(king_square + 2) as usize].is_none()
        && is_rook_of_color(board, short_rook_square, p.color)
    {
        moves.push(Move::new(square, king_square + 2));
    }

    // Long side: same as short side with one more square to clear
    if castling_rights.long_side
        && board.pieces[(king_square - 1) as usize].is_none()
        && board.pieces[(king_square - 2) as usize].is_none()
        && board.pieces[(king_square - 3) as usize].is_none()
        && is_rook_of_color(board, long_rook_square, p.color)
    {
        moves.push(Move::new(square, king_square - 2));
    }
}

fn is_rook_of_color(board: &Board, square: i32, color: Color) -> bool {
    match board.pieces[square as usize] {
        Some(Piece {
            kind: Kind::Rook,
            color: c,
        }) => c == color,
        _ => false,
    }
}
