use crate::board::Move;
use crate::Board;

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum Kind {
    Pawn,
    Knight,
    Bishop,
    Rook,
    Queen,
    King,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum Color {
    White,
    Black,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub struct Piece {
    pub kind: Kind,
    pub color: Color,
}

impl Piece {
    pub fn new(color: Color, kind: Kind) -> Self {
        Piece { color, kind }
    }
}

impl Color {
    pub fn opposite(self) -> Self {
        match self {
            Color::White => Color::Black,
            Color::Black => Color::White,
        }
    }

    // The square offset of moving one rank forward (+8 for White, -8 for Black)
    pub fn forward_offset(self) -> i32 {
        match self {
            Color::White => 8,
            Color::Black => -8,
        }
    }

    // The rank index pawns of this color start on
    pub fn pawn_start_rank(self) -> i32 {
        match self {
            Color::White => 1,
            Color::Black => 6,
        }
    }

    // The rank index pawns of this color promote on
    pub fn pawn_promotion_rank(self) -> i32 {
        match self {
            Color::White => 6,
            Color::Black => 1,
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
    let promotion_rank = p.color.pawn_promotion_rank();
    let start_rank = p.color.pawn_start_rank();
    let direction_offset = p.color.forward_offset();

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
        for kind in [Kind::Queen, Kind::Rook, Kind::Bishop, Kind::Knight] {
            moves.push(Move::with_promotion(square, target_square, kind));
        }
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

    for &offset in current_moves {
        let target_square = square + offset;

        // Skip squares that are not on the board
        if target_square < 0 || target_square >= 64 {
            continue;
        }

        match board.pieces[target_square as usize] {
            // Skip if the piece is of the same color
            Some(target_piece) if target_piece.color == p.color => continue,
            // The square is free or holds an enemy piece: capture
            _ => moves.push(Move::new(square, target_square)),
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
    // Exploring files and ranks
    for step in [8, -8, -1, 1] {
        explore_direction(p, square, board, moves, step);
    }
}

fn generate_bishop_moves(p: &Piece, square: i32, board: &Board, moves: &mut Vec<Move>) {
    // Exploring the diagonals
    for step in [9, -9, 7, -7] {
        explore_direction(p, square, board, moves, step);
    }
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

        match board.pieces[target_square as usize] {
            // Skip if the piece is of the same color
            Some(target_piece) if target_piece.color == p.color => continue,
            // The square is free or holds an enemy piece: capture
            _ => moves.push(Move::new(square, target_square)),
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
