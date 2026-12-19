mod moves;
mod piece;

pub use moves::Move;
pub use piece::{Color, Kind, Piece};
use piece::{generate_moves, make_piece};

#[derive(Clone)]
struct CastlingRights {
    long_side: bool,
    short_side: bool,
}

#[derive(Clone)]
pub struct Board {
    // The board is 64 squares containing a piece or not
    pieces: [Option<Piece>; 64],

    // Store positions of whites pieces and black pieces for fast lookup
    // whitePiecesPos: Vec<i32>,
    // blackPiecesPos: Vec<i32>,
    turn: Color,
    white_castling_rights: CastlingRights,
    black_castling_rights: CastlingRights,
    en_passant: Option<i32>,

    // Number of halfmoves since the last pawn move or capture,
    // and the fullmove number (incremented after each black move)
    halfmove_clock: u32,
    fullmove_number: u32,
}

impl Board {
    // pub fn new() -> Self {
    //     let first_rank = [
    //         Kind::Rook,
    //         Kind::Knight,
    //         Kind::Bishop,
    //         Kind::Queen,
    //         Kind::King,
    //         Kind::Bishop,
    //         Kind::Knight,
    //         Kind::Rook,
    //     ];

    //     let mut init_pieces = [None; 64];

    //     // Initial position
    //     for i in 0..8 {
    //         init_pieces[i] = make_piece(Color::White, first_rank[i]);
    //         init_pieces[i + 7 * 8] = make_piece(Color::Black, first_rank[i]);
    //         init_pieces[i + 8] = make_piece(Color::White, Kind::Pawn);
    //         init_pieces[i + 6 * 8] = make_piece(Color::Black, Kind::Pawn);
    //     }

    //     let board: Board = Board {
    //         pieces: init_pieces,
    //         turn: Color::White,
    //     };

    //     return board;
    // }

    // TODO: Why not using From::String implementation to use casting
    pub fn from_fen(fen_string: &String) -> Result<Self, &'static str> {
        let splits: Vec<&str> = fen_string.split(' ').collect();

        if splits.len() != 6 {
            return Err("Invalid FEN string");
        }

        let ranks: Vec<&str> = splits[0].split('/').collect();

        if ranks.len() != 8 {
            return Err("Invalid FEN string");
        }

        let mut pieces = [None; 64];

        for (rank, rank_str) in ranks.iter().enumerate() {
            let rank = 7 - rank;
            let mut file: usize = 0;
            for c in rank_str.chars() {
                let piece = match c {
                    'p' => make_piece(Color::Black, Kind::Pawn),
                    'n' => make_piece(Color::Black, Kind::Knight),
                    'b' => make_piece(Color::Black, Kind::Bishop),
                    'r' => make_piece(Color::Black, Kind::Rook),
                    'k' => make_piece(Color::Black, Kind::King),
                    'q' => make_piece(Color::Black, Kind::Queen),
                    'P' => make_piece(Color::White, Kind::Pawn),
                    'N' => make_piece(Color::White, Kind::Knight),
                    'B' => make_piece(Color::White, Kind::Bishop),
                    'R' => make_piece(Color::White, Kind::Rook),
                    'K' => make_piece(Color::White, Kind::King),
                    'Q' => make_piece(Color::White, Kind::Queen),
                    x => {
                        let num_blanks = x.to_digit(10).unwrap();
                        file += (num_blanks - 1) as usize;
                        None
                    }
                };
                pieces[rank * 8 + file] = piece;
                file += 1;
            }
        }

        // Parse side to play
        let turn = match splits[1] {
            "w" => Color::White,
            "b" => Color::Black,
            _ => return Err("Invalid FEN string: invalid active color, expecting w or b"),
        };

        // Parse castling availability
        let mut white_castling_rights = CastlingRights {
            long_side: false,
            short_side: false,
        };
        let mut black_castling_rights = CastlingRights {
            long_side: false,
            short_side: false,
        };

        for castle_char in splits[2].chars() {
            // println!("{}", castle_char);
            match castle_char {
                'K' => white_castling_rights.short_side = true,
                'Q' => white_castling_rights.long_side = true,
                'k' => black_castling_rights.short_side = true,
                'q' => black_castling_rights.long_side = true,
                '-' => {}
                _ => return Err("Invalid FEN string: invalid catling rights"),
            }
        }

        // Parse en passant possibility
        let en_passant: Option<i32> = match splits[3] {
            "-" => None,
            x => {
                match square_from_algebric(&String::from(x)) {
                    Ok(x) => Some(x),
                    Err(_) => return Err("Invalid FEN string: invalid en passant string"),
                }
                // x.parse().unwrap_or(None);
            }
        };

        // Parse the move counters
        let halfmove_clock = match splits[4].parse::<u32>() {
            Ok(x) => x,
            Err(_) => return Err("Invalid FEN string: invalid halfmove clock"),
        };
        let fullmove_number = match splits[5].parse::<u32>() {
            Ok(x) => x,
            Err(_) => return Err("Invalid FEN string: invalid fullmove number"),
        };

        Ok(Board {
            pieces,
            turn,
            white_castling_rights,
            black_castling_rights,
            en_passant,
            halfmove_clock,
            fullmove_number,
        })
    }

    // Generates pseudo-legal moves: moves leaving the king in check are
    // not filtered out
    pub fn generate_pseudo_legal_moves(&self) -> Vec<Move> {
        let mut moves: Vec<Move> = Vec::new();

        // Loop over pieces (TODO: Optimize this !)
        for (square, piece) in self.pieces.iter().enumerate() {
            if let Some(p) = piece {
                if p.color == self.turn {
                    generate_moves(p, square as i32, self, &mut moves);
                }
            }
        } // End loop over pieces

        return moves;
    }

    // Generate the legal moves: the pseudo-legal moves that do not leave
    // the king in check. The board must have a king for each side.
    pub fn generate_legal_moves(&self) -> Vec<Move> {
        self.generate_pseudo_legal_moves()
            .into_iter()
            .filter(|m| self.is_legal_move(m))
            .collect()
    }

    // Check whether a pseudo-legal move is legal, i.e. does not leave
    // the king in check
    fn is_legal_move(&self, m: &Move) -> bool {
        if self.is_castling(m) {
            // Castling: the king may not be in check, nor pass through
            // an attacked square. The destination square is checked on
            // the resulting board, like for any other move.
            let step = if m.target() > m.start() { 1 } else { -1 };
            if self.is_square_attacked(m.start(), self.turn.opposite())
                || self.is_square_attacked(m.start() + step, self.turn.opposite())
            {
                return false;
            }
        }

        let new_board = self.make_move(m);
        let king_square = new_board.king_square(self.turn);
        !new_board.is_square_attacked(king_square, self.turn.opposite())
    }

    // The color of the side to move
    pub fn turn(&self) -> Color {
        self.turn
    }

    // Find the square of the king of the given color
    pub fn king_square(&self, color: Color) -> i32 {
        for (square, piece) in self.pieces.iter().enumerate() {
            if let Some(p) = piece {
                if p.color == color && p.kind == Kind::King {
                    return square as i32;
                }
            }
        }
        panic!(
            "No {} king on the board",
            if color == Color::White { "white" } else { "black" }
        );
    }

    // Check whether a square is attacked by any piece of the given color
    pub fn is_square_attacked(&self, square: i32, by_color: Color) -> bool {
        let file = square % 8;
        let rank = square / 8;

        // Pawn attacks: a pawn attacks one rank ahead of it, so look one
        // rank behind the square for attacking pawns
        let pawn_rank = if by_color == Color::White {
            rank - 1
        } else {
            rank + 1
        };
        if pawn_rank >= 0 && pawn_rank < 8 {
            for pawn_file in [file - 1, file + 1] {
                if pawn_file >= 0 && pawn_file < 8 {
                    if let Some(p) = self.pieces[(pawn_rank * 8 + pawn_file) as usize] {
                        if p.color == by_color && p.kind == Kind::Pawn {
                            return true;
                        }
                    }
                }
            }
        }

        // Knight attacks
        for (df, dr) in [
            (1, 2),
            (2, 1),
            (2, -1),
            (1, -2),
            (-1, -2),
            (-2, -1),
            (-2, 1),
            (-1, 2),
        ] {
            let f = file + df;
            let r = rank + dr;
            if f >= 0 && f < 8 && r >= 0 && r < 8 {
                if let Some(p) = self.pieces[(r * 8 + f) as usize] {
                    if p.color == by_color && p.kind == Kind::Knight {
                        return true;
                    }
                }
            }
        }

        // King attacks
        for df in [-1, 0, 1] {
            for dr in [-1, 0, 1] {
                if df == 0 && dr == 0 {
                    continue;
                }
                let f = file + df;
                let r = rank + dr;
                if f >= 0 && f < 8 && r >= 0 && r < 8 {
                    if let Some(p) = self.pieces[(r * 8 + f) as usize] {
                        if p.color == by_color && p.kind == Kind::King {
                            return true;
                        }
                    }
                }
            }
        }

        // Sliding attacks: walk along each ray and check the first piece
        // encountered. Rooks and queens attack along files and ranks,
        // bishops and queens along diagonals.
        for step in [8, -8, 1, -1] {
            if self.ray_attacked(square, step, by_color, &[Kind::Rook, Kind::Queen]) {
                return true;
            }
        }
        for step in [9, -9, 7, -7] {
            if self.ray_attacked(square, step, by_color, &[Kind::Bishop, Kind::Queen]) {
                return true;
            }
        }

        false
    }

    // Walk along a ray from `square` and check whether the first piece
    // encountered is an attacker of the given color and kind
    fn ray_attacked(&self, square: i32, step: i32, by_color: Color, kinds: &[Kind]) -> bool {
        match self.first_piece_on_ray(square, step) {
            Some((_, p)) => p.color == by_color && kinds.contains(&p.kind),
            None => false,
        }
    }

    // Walk along a ray from `square` and return the first piece
    // encountered, if any
    fn first_piece_on_ray(&self, square: i32, step: i32) -> Option<(i32, Piece)> {
        let mut target = square + step;
        let mut previous_file = square % 8;

        while target >= 0 && target < 64 {
            // Stop when we wrap around the files
            if (previous_file == 0 && target % 8 == 7)
                || (previous_file == 7 && target % 8 == 0)
            {
                break;
            }
            previous_file = target % 8;

            if let Some(p) = self.pieces[target as usize] {
                return Some((target, p));
            }
            target += step;
        }

        None
    }

    // List the squares of the pieces of the given color that attack a square
    pub fn attackers_to(&self, square: i32, by_color: Color) -> Vec<i32> {
        let mut attackers = Vec::new();
        let file = square % 8;
        let rank = square / 8;

        // Pawn attacks
        let pawn_rank = if by_color == Color::White {
            rank - 1
        } else {
            rank + 1
        };
        if pawn_rank >= 0 && pawn_rank < 8 {
            for pawn_file in [file - 1, file + 1] {
                if pawn_file >= 0 && pawn_file < 8 {
                    let s = pawn_rank * 8 + pawn_file;
                    if let Some(p) = self.pieces[s as usize] {
                        if p.color == by_color && p.kind == Kind::Pawn {
                            attackers.push(s);
                        }
                    }
                }
            }
        }

        // Knight attacks
        for (df, dr) in [
            (1, 2),
            (2, 1),
            (2, -1),
            (1, -2),
            (-1, -2),
            (-2, -1),
            (-2, 1),
            (-1, 2),
        ] {
            let f = file + df;
            let r = rank + dr;
            if f >= 0 && f < 8 && r >= 0 && r < 8 {
                let s = r * 8 + f;
                if let Some(p) = self.pieces[s as usize] {
                    if p.color == by_color && p.kind == Kind::Knight {
                        attackers.push(s);
                    }
                }
            }
        }

        // King attacks
        for df in [-1, 0, 1] {
            for dr in [-1, 0, 1] {
                if df == 0 && dr == 0 {
                    continue;
                }
                let f = file + df;
                let r = rank + dr;
                if f >= 0 && f < 8 && r >= 0 && r < 8 {
                    let s = r * 8 + f;
                    if let Some(p) = self.pieces[s as usize] {
                        if p.color == by_color && p.kind == Kind::King {
                            attackers.push(s);
                        }
                    }
                }
            }
        }

        // Sliding attacks: at most one attacker per ray
        for step in [8, -8, 1, -1] {
            if let Some((s, p)) = self.first_piece_on_ray(square, step) {
                if p.color == by_color && (p.kind == Kind::Rook || p.kind == Kind::Queen) {
                    attackers.push(s);
                }
            }
        }
        for step in [9, -9, 7, -7] {
            if let Some((s, p)) = self.first_piece_on_ray(square, step) {
                if p.color == by_color && (p.kind == Kind::Bishop || p.kind == Kind::Queen) {
                    attackers.push(s);
                }
            }
        }

        attackers
    }

    // Check whether a move is an en passant capture: a pawn moving
    // diagonally to an empty square
    pub fn is_en_passant(&self, m: &Move) -> bool {
        let piece = self.pieces[m.start() as usize].expect("No piece on the start square");
        piece.kind == Kind::Pawn
            && self.pieces[m.target() as usize].is_none()
            && (m.start() % 8) != (m.target() % 8)
    }

    // Check whether a move captures a piece, including en passant captures
    pub fn is_capture(&self, m: &Move) -> bool {
        self.pieces[m.target() as usize].is_some() || self.is_en_passant(m)
    }

    // Check whether a move is a castling move: the king moving two squares
    pub fn is_castling(&self, m: &Move) -> bool {
        let piece = self.pieces[m.start() as usize].expect("No piece on the start square");
        piece.kind == Kind::King && (m.target() - m.start()).abs() == 2
    }

    // Return a new board with the move applied, leaving this board
    // unchanged. The move must come from generate_pseudo_legal_moves.
    pub fn make_move(&self, m: &Move) -> Self {
        let mut board = self.clone();

        let start = m.start();
        let target = m.target();

        let piece = board.pieces[start as usize].expect("No piece on the start square");
        let captured_piece = board.pieces[target as usize];

        let is_pawn = piece.kind == Kind::Pawn;
        let is_castle = self.is_castling(m);
        let is_en_passant = self.is_en_passant(m);
        let is_double_push = is_pawn && (target - start).abs() == 16;
        let is_capture = captured_piece.is_some() || is_en_passant;

        // Move the piece, promoting it if needed
        board.pieces[target as usize] = match m.promotion() {
            Some(kind) => make_piece(piece.color, kind),
            None => Some(piece),
        };
        board.pieces[start as usize] = None;

        if is_en_passant {
            // Remove the captured pawn, which is behind the target square
            let captured_square = if piece.color == Color::White {
                target - 8
            } else {
                target + 8
            };
            board.pieces[captured_square as usize] = None;
        }

        if is_castle {
            // Move the rook alongside the king
            let (rook_start, rook_target) = if target > start {
                (start + 3, start + 1) // Short side
            } else {
                (start - 4, start - 1) // Long side
            };
            board.pieces[rook_target as usize] = board.pieces[rook_start as usize];
            board.pieces[rook_start as usize] = None;
        }

        // Update the castling rights
        if piece.kind == Kind::King {
            clear_castling_rights(&mut board, piece.color);
        }
        if piece.kind == Kind::Rook {
            clear_rook_castling_right(&mut board, start, piece.color);
        }
        if let Some(captured) = captured_piece {
            if captured.kind == Kind::Rook {
                clear_rook_castling_right(&mut board, target, captured.color);
            }
        }

        // A double pawn push creates an en passant possibility,
        // any other move clears it
        board.en_passant = if is_double_push {
            Some((start + target) / 2)
        } else {
            None
        };

        // Update the move counters
        board.halfmove_clock = if is_pawn || is_capture {
            0
        } else {
            board.halfmove_clock + 1
        };
        if self.turn == Color::Black {
            board.fullmove_number += 1;
        }

        board.turn = self.turn.opposite();

        board
    }

    // Convert the board to a FEN string
    pub fn to_fen(&self) -> String {
        let mut ranks: Vec<String> = Vec::new();

        for rank in (0..8).rev() {
            let mut rank_str = String::new();
            let mut empty_squares = 0;

            for file in 0..8 {
                match self.pieces[file + 8 * rank] {
                    None => empty_squares += 1,
                    Some(piece) => {
                        if empty_squares > 0 {
                            rank_str.push_str(&empty_squares.to_string());
                            empty_squares = 0;
                        }
                        rank_str.push(piece_to_char(piece));
                    }
                }
            }
            if empty_squares > 0 {
                rank_str.push_str(&empty_squares.to_string());
            }
            ranks.push(rank_str);
        }

        let turn = if self.turn == Color::White { "w" } else { "b" };

        let mut castling = String::new();
        if self.white_castling_rights.short_side {
            castling.push('K');
        }
        if self.white_castling_rights.long_side {
            castling.push('Q');
        }
        if self.black_castling_rights.short_side {
            castling.push('k');
        }
        if self.black_castling_rights.long_side {
            castling.push('q');
        }
        if castling.is_empty() {
            castling.push('-');
        }

        let en_passant = match self.en_passant {
            Some(square) => square_to_algebric(square),
            None => String::from("-"),
        };

        format!(
            "{} {} {} {} {} {}",
            ranks.join("/"),
            turn,
            castling,
            en_passant,
            self.halfmove_clock,
            self.fullmove_number
        )
    }

    pub fn display(&self) {
        println!(" ╭───┬───┬───┬───┬───┬───┬───┬───╮"); // Top border

        // we start displaying the last rank
        for rank in (0..8).rev() {
            print!("{}│", rank + 1); // Display rank number

            for file in 0..8 {
                let square = match self.pieces[file + 8 * rank] {
                    // If there is no piece here
                    None => " ",

                    // If it's some white piece
                    Some(Piece {
                        color: Color::White,
                        kind: k,
                    }) => match k {
                        Kind::Pawn => "♙",
                        Kind::Knight => "♘",
                        Kind::Bishop => "♗",
                        Kind::Rook => "♖",
                        Kind::King => "♔",
                        Kind::Queen => "♕",
                    },

                    // If it's some black piece
                    Some(Piece {
                        color: Color::Black,
                        kind: k,
                    }) => match k {
                        Kind::Pawn => "♟",
                        Kind::Knight => "♞",
                        Kind::Bishop => "♝",
                        Kind::Rook => "♜",
                        Kind::King => "♚",
                        Kind::Queen => "♛",
                    },
                };
                if square == " " {
                    print!("{:^3}│", file + 8 * rank);
                    //print!("   |");
                } else {
                    print!(" {} │", square);
                }
            } // end iteration trhu files
            if rank > 0 {
                println!("\n ├───┼───┼───┼───┼───┼───┼───┼───┤");
            } else {
                println!(""); // line break
            }
        }

        println!(" ╰───┴───┴───┴───┴───┴───┴───┴───╯"); // Top border
        println!("   a   b   c   d   e   f   g   h");
    }
}

fn clear_castling_rights(board: &mut Board, color: Color) {
    match color {
        Color::White => {
            board.white_castling_rights.long_side = false;
            board.white_castling_rights.short_side = false;
        }
        Color::Black => {
            board.black_castling_rights.long_side = false;
            board.black_castling_rights.short_side = false;
        }
    }
}

// Clear the castling right associated with a rook on its starting
// square, whether the rook moved away or was captured there
fn clear_rook_castling_right(board: &mut Board, square: i32, color: Color) {
    match (square, color) {
        (0, Color::White) => board.white_castling_rights.long_side = false,
        (7, Color::White) => board.white_castling_rights.short_side = false,
        (56, Color::Black) => board.black_castling_rights.long_side = false,
        (63, Color::Black) => board.black_castling_rights.short_side = false,
        _ => {}
    }
}

fn piece_to_char(piece: Piece) -> char {
    let c = match piece.kind {
        Kind::Pawn => 'p',
        Kind::Knight => 'n',
        Kind::Bishop => 'b',
        Kind::Rook => 'r',
        Kind::Queen => 'q',
        Kind::King => 'k',
    };
    if piece.color == Color::White {
        c.to_ascii_uppercase()
    } else {
        c
    }
}

// Inverse of square_from_algebric
fn square_to_algebric(square: i32) -> String {
    let file = (b'a' + (square % 8) as u8) as char;
    let rank = square / 8 + 1;
    format!("{}{}", file, rank)
}

fn square_from_algebric(algebric: &String) -> Result<i32, &'static str> {
    // TODO: Refactor this
    if algebric.len() != 2 {
        return Err("Algebric notation does not contain 2 characters");
    }

    let square: i32;
    let values: Vec<char> = algebric.chars().collect();
    let file = values[0].to_digit(18);

    if let Some(f) = file {
        if f < 10 {
            return Err("File falue is invalid");
        }
        square = (f as i32) - 10;
    } else {
        return Err("File falue is invalid");
    }

    let rank = values[1].to_digit(10);

    match rank {
        // Ranks are 1-indexed in algebraic notation, 0-indexed on the board
        Some(r) if r >= 1 && r <= 8 => Ok((((r - 1) * 8) as i32) + square),
        _ => Err("Rank falue is invalid"),
    }
}
