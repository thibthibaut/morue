mod moves;
mod piece;
pub(crate) mod zobrist;

pub use moves::Move;
pub use piece::{Color, Kind, Piece};
use piece::generate_piece_moves;
use zobrist::{castling_key, compute_key, ep_key, piece_key, SIDE_KEY};

// The standard starting position, shared by the UCI layer and the demo
pub(crate) const STARTPOS_FEN: &str =
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct CastlingRights {
    long_side: bool,
    short_side: bool,
}

// Undo information for make_move_inplace/unmake_move: everything the
// move changed, saved before the mutation so unmake_move restores the
// exact prior state (pieces, key, rights, counters, turn) with plain
// writes. `moved == None` marks the no-op case (no piece on the start
// square), where the board is left unchanged.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Undo {
    moved: Option<Piece>,
    captured: Option<Piece>,
    // En passant: square of the removed pawn and what stood there
    ep_square: i32,
    ep_piece: Option<Piece>,
    // Castling: rook movement and what stood on both rook squares
    rook_from: i32,
    rook_to: i32,
    rook_from_piece: Option<Piece>,
    rook_to_piece: Option<Piece>,
    white_castling_rights: CastlingRights,
    black_castling_rights: CastlingRights,
    en_passant: Option<i32>,
    halfmove_clock: u32,
    fullmove_number: u32,
    key: u64,
    turn: Color,
}

#[derive(Clone, Debug)]
pub struct Board {
    // The board is 64 squares containing a piece or not
    pub(crate) pieces: [Option<Piece>; 64],

    turn: Color,
    white_castling_rights: CastlingRights,
    black_castling_rights: CastlingRights,
    en_passant: Option<i32>,

    // Number of halfmoves since the last pawn move or capture,
    // and the fullmove number (incremented after each black move)
    halfmove_clock: u32,
    fullmove_number: u32,

    // Zobrist position key, maintained incrementally by make_move
    key: u64,
}

impl Board {
    pub fn from_fen(fen_string: &str) -> Result<Self, &'static str> {
        let splits: Vec<&str> = fen_string.split_whitespace().collect();

        if splits.len() != 6 {
            return Err("Invalid FEN string: expected 6 fields");
        }

        let ranks: Vec<&str> = splits[0].split('/').collect();

        if ranks.len() != 8 {
            return Err("Invalid FEN string: expected 8 ranks");
        }

        let mut pieces = [None; 64];

        for (rank, rank_str) in ranks.iter().enumerate() {
            let rank = 7 - rank;
            let mut file: usize = 0;
            for c in rank_str.chars() {
                let piece = match c {
                    'p' => Some(Piece::new(Color::Black, Kind::Pawn)),
                    'n' => Some(Piece::new(Color::Black, Kind::Knight)),
                    'b' => Some(Piece::new(Color::Black, Kind::Bishop)),
                    'r' => Some(Piece::new(Color::Black, Kind::Rook)),
                    'k' => Some(Piece::new(Color::Black, Kind::King)),
                    'q' => Some(Piece::new(Color::Black, Kind::Queen)),
                    'P' => Some(Piece::new(Color::White, Kind::Pawn)),
                    'N' => Some(Piece::new(Color::White, Kind::Knight)),
                    'B' => Some(Piece::new(Color::White, Kind::Bishop)),
                    'R' => Some(Piece::new(Color::White, Kind::Rook)),
                    'K' => Some(Piece::new(Color::White, Kind::King)),
                    'Q' => Some(Piece::new(Color::White, Kind::Queen)),
                    x => {
                        // Blank squares: a digit from 1 to 8
                        match x.to_digit(10) {
                            Some(n) if (1..=8).contains(&n) => {
                                file += n as usize;
                                continue;
                            }
                            _ => return Err("Invalid FEN string: invalid character in rank"),
                        }
                    }
                };
                if file >= 8 {
                    return Err("Invalid FEN string: too many squares in rank");
                }
                pieces[rank * 8 + file] = piece;
                file += 1;
            }
            if file != 8 {
                return Err("Invalid FEN string: rank does not contain 8 squares");
            }
        }

        // Parse side to play
        let turn = match splits[1] {
            "w" => Color::White,
            "b" => Color::Black,
            _ => return Err("Invalid FEN string: invalid active color, expecting w or b"),
        };

        // Parse castling availability
        let mut white_castling_rights = CastlingRights::default();
        let mut black_castling_rights = CastlingRights::default();

        for castle_char in splits[2].chars() {
            match castle_char {
                'K' => white_castling_rights.short_side = true,
                'Q' => white_castling_rights.long_side = true,
                'k' => black_castling_rights.short_side = true,
                'q' => black_castling_rights.long_side = true,
                '-' => {}
                _ => return Err("Invalid FEN string: invalid castling rights"),
            }
        }

        // Parse en passant possibility
        let en_passant: Option<i32> = match splits[3] {
            "-" => None,
            x => Some(
                square_from_algebraic(x)
                    .map_err(|_| "Invalid FEN string: invalid en passant square")?,
            ),
        };

        // Parse the move counters
        let halfmove_clock = splits[4]
            .parse::<u32>()
            .map_err(|_| "Invalid FEN string: invalid halfmove clock")?;
        let fullmove_number = splits[5]
            .parse::<u32>()
            .map_err(|_| "Invalid FEN string: invalid fullmove number")?;

        let mut board = Board {
            pieces,
            turn,
            white_castling_rights,
            black_castling_rights,
            en_passant,
            halfmove_clock,
            fullmove_number,
            key: 0,
        };
        board.key = compute_key(&board);
        Ok(board)
    }

    // Generates pseudo-legal moves: moves leaving the king in check are
    // not filtered out
    pub fn generate_pseudo_legal_moves(&self) -> Vec<Move> {
        let mut moves: Vec<Move> = Vec::new();

        // Loop over pieces (TODO: Optimize this !)
        for (square, piece) in self.pieces.iter().enumerate() {
            if let Some(p) = piece {
                if p.color == self.turn {
                    generate_piece_moves(p, square as i32, self, &mut moves);
                }
            }
        } // End loop over pieces

        moves
    }

    // Generate the legal moves: the pseudo-legal moves that do not leave
    // the king in check. The board must have a king for each side.
    // Thin wrapper over the in-place implementation (one scratch clone
    // per call, for callers holding an immutable board).
    pub fn generate_legal_moves(&self) -> Vec<Move> {
        let mut scratch = self.clone();
        scratch.generate_legal_moves_inplace()
    }

    // In-place legal move generation: legality is checked on this board
    // itself, making and unmaking each pseudo-legal move with undo info
    // instead of cloning the board per move. The board is restored to
    // its exact prior state before returning.
    pub(crate) fn generate_legal_moves_inplace(&mut self) -> Vec<Move> {
        let pseudo = self.generate_pseudo_legal_moves();
        if pseudo.is_empty() {
            return pseudo;
        }
        let mover = self.turn;
        // The mover's king square on the current board, computed once
        // per call instead of per move. Only a king move changes it
        // (to the target square); king moves re-scan on the post-move
        // board to keep king_square's exact scan-order semantics.
        let king = self.king_square(mover);
        pseudo
            .into_iter()
            .filter(|m| self.is_legal_move_inplace(m, mover, king))
            .collect()
    }

    // FIX EXPERIMENT: legal captures and promotions only, legality-checked
    // only for those. What quiescence needs when not in check.
    pub fn generate_legal_captures(&self) -> Vec<Move> {
        let mut scratch = self.clone();
        scratch.generate_legal_captures_inplace()
    }

    // In-place variant of generate_legal_captures (see
    // generate_legal_moves_inplace); the board is restored before
    // returning.
    pub(crate) fn generate_legal_captures_inplace(&mut self) -> Vec<Move> {
        let pseudo: Vec<Move> = self
            .generate_pseudo_legal_moves()
            .into_iter()
            .filter(|m| self.is_capture(m) || m.promotion().is_some())
            .collect();
        if pseudo.is_empty() {
            return pseudo;
        }
        let mover = self.turn;
        let king = self.king_square(mover);
        pseudo
            .into_iter()
            .filter(|m| self.is_legal_move_inplace(m, mover, king))
            .collect()
    }

    // Check whether a pseudo-legal move is legal, i.e. does not leave
    // the king in check. In-place: the move is made on this board and
    // unmade before returning, so no board clone is needed. `mover` is
    // the side to move and `king` its king square on the current board
    // (both computed once per generation call by the caller).
    fn is_legal_move_inplace(&mut self, m: &Move, mover: Color, king: Option<i32>) -> bool {
        if self.is_castling(m) {
            // Castling: the king may not be in check, nor pass through
            // an attacked square. The destination square is checked on
            // the resulting board, like for any other move.
            let step = if m.target() > m.start() { 1 } else { -1 };
            if self.is_square_attacked(m.start(), mover.opposite())
                || self.is_square_attacked(m.start() + step, mover.opposite())
            {
                return false;
            }
        }

        // A king move changes the mover's king square; re-scan on the
        // post-move board like the clone-based check did. Any other
        // move leaves the mover's king set untouched (it cannot capture
        // its own king), so the cached square is exact.
        let king_move = matches!(
            self.pieces[m.start() as usize],
            Some(Piece {
                kind: Kind::King,
                ..
            })
        );
        // Pieces-only make: the king-safety check below reads nothing
        // but piece placement, so the key, rights and counter updates
        // of a full make would be wasted work here.
        let undo = self.make_move_inplace::<false>(m);
        let legal = match if king_move {
            self.king_square(mover)
        } else {
            king
        } {
            Some(king_square) => !self.is_square_attacked(king_square, mover.opposite()),
            // A position without a king is invalid: no move is legal
            None => false,
        };
        self.unmake_move::<false>(m, &undo);
        legal
    }

    // The color of the side to move
    pub fn turn(&self) -> Color {
        self.turn
    }

    // Find the square of the king of the given color, if present
    pub fn king_square(&self, color: Color) -> Option<i32> {
        for (square, piece) in self.pieces.iter().enumerate() {
            if let Some(p) = piece {
                if p.color == color && p.kind == Kind::King {
                    return Some(square as i32);
                }
            }
        }
        None
    }

    // Check whether a square is attacked by any piece of the given color.
    // attackers_to is the single implementation of attack detection
    pub fn is_square_attacked(&self, square: i32, by_color: Color) -> bool {
        !self.attackers_to(square, by_color).is_empty()
    }

    // Walk along a ray from `square` and return the first piece
    // encountered, if any
    fn first_piece_on_ray(&self, square: i32, step: i32) -> Option<(i32, Piece)> {
        let mut target = square + step;
        let mut previous_file = square % 8;

        while (0..64).contains(&target) {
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

        // Pawn attacks: a pawn attacks one rank ahead of it, so look one
        // rank behind the square for attacking pawns
        let pawn_rank = rank - by_color.forward_offset() / 8;
        if (0..8).contains(&pawn_rank) {
            for pawn_file in [file - 1, file + 1] {
                if (0..8).contains(&pawn_file) {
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
            if (0..8).contains(&f) && (0..8).contains(&r) {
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
                if (0..8).contains(&f) && (0..8).contains(&r) {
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
    // diagonally to the en passant square, with an enemy pawn just
    // behind it
    pub fn is_en_passant(&self, m: &Move) -> bool {
        let Some(piece) = self.pieces[m.start() as usize] else {
            return false;
        };
        if piece.kind != Kind::Pawn
            || self.pieces[m.target() as usize].is_some()
            || (m.start() % 8) == (m.target() % 8)
            || self.en_passant != Some(m.target())
        {
            return false;
        }

        // The captured pawn must sit just behind the target square
        let captured_square = m.target() - piece.color.forward_offset();
        if !(0..64).contains(&captured_square) {
            return false;
        }
        match self.pieces[captured_square as usize] {
            Some(p) => p.color != piece.color && p.kind == Kind::Pawn,
            None => false,
        }
    }

    // Check whether a move captures a piece, including en passant captures
    pub fn is_capture(&self, m: &Move) -> bool {
        self.pieces[m.target() as usize].is_some() || self.is_en_passant(m)
    }

    // Check whether a move is a castling move: the king moving two squares
    pub fn is_castling(&self, m: &Move) -> bool {
        let Some(piece) = self.pieces[m.start() as usize] else {
            return false;
        };
        piece.kind == Kind::King && (m.target() - m.start()).abs() == 2
    }

    // Return a new board with the move applied, leaving this board
    // unchanged. The move must come from generate_pseudo_legal_moves.
    // Thin wrapper over the in-place implementation: one implementation
    // of move application, shared by the clone-based and make/unmake
    // paths.
    pub fn make_move(&self, m: &Move) -> Self {
        let mut board = self.clone();
        board.make_move_inplace::<true>(m);
        board
    }

    // Apply the move to this board in place, returning the undo
    // information needed to restore the exact prior state with
    // unmake_move. Same semantics as make_move (including the no-op
    // case of a move with no piece on its start square), without the
    // full Board clone.
    //
    // FULL selects how much state the move updates: with FULL=true
    // everything make_move updates (pieces, Zobrist key, castling
    // rights, en passant field, counters, turn); with FULL=false only
    // the piece placement, for callers like the legality check that
    // inspect nothing but the pieces afterwards. The monomorphized
    // const keeps both paths on one shared implementation.
    pub(crate) fn make_move_inplace<const FULL: bool>(&mut self, m: &Move) -> Undo {
        let start = m.start();
        let target = m.target();

        let mut undo = Undo {
            moved: None,
            captured: None,
            ep_square: -1,
            ep_piece: None,
            rook_from: -1,
            rook_to: -1,
            rook_from_piece: None,
            rook_to_piece: None,
            white_castling_rights: self.white_castling_rights,
            black_castling_rights: self.black_castling_rights,
            en_passant: self.en_passant,
            halfmove_clock: self.halfmove_clock,
            fullmove_number: self.fullmove_number,
            key: self.key,
            turn: self.turn,
        };

        let Some(piece) = self.pieces[start as usize] else {
            // Invalid move: no piece on the start square, board unchanged
            return undo;
        };
        undo.moved = Some(piece);
        let captured_piece = self.pieces[target as usize];
        undo.captured = captured_piece;

        // Key updates: XOR out the old state here, XOR in the new state
        // as the board is mutated below (XOR is order-independent)
        if FULL {
            self.key ^= piece_key(piece, start);
            self.key ^= castling_key(self.white_castling_rights, self.black_castling_rights);
            self.key ^= ep_key(self.en_passant);
            if let Some(captured) = captured_piece {
                self.key ^= piece_key(captured, target);
            }
        }

        let castling = self.is_castling(m);
        let en_passant_capture = self.is_en_passant(m);

        // Move the piece, promoting it if needed
        let placed = match m.promotion() {
            Some(kind) => Piece::new(piece.color, kind),
            None => piece,
        };
        self.pieces[target as usize] = Some(placed);
        self.pieces[start as usize] = None;
        if FULL {
            self.key ^= piece_key(placed, target);
        }

        if en_passant_capture {
            // Remove the captured pawn, which is behind the target square
            let captured_square = target - piece.color.forward_offset();
            undo.ep_square = captured_square;
            undo.ep_piece = self.pieces[captured_square as usize];
            self.pieces[captured_square as usize] = None;
            if FULL {
                self.key ^=
                    piece_key(Piece::new(piece.color.opposite(), Kind::Pawn), captured_square);
            }
        }

        if castling {
            // Move the rook alongside the king
            let (rook_start, rook_target) = if target > start {
                (start + 3, start + 1) // Short side
            } else {
                (start - 4, start - 1) // Long side
            };
            assert!(
                (0..64).contains(&rook_start) && (0..64).contains(&rook_target),
                "Invalid castling move"
            );
            undo.rook_from = rook_start;
            undo.rook_to = rook_target;
            undo.rook_from_piece = self.pieces[rook_start as usize];
            undo.rook_to_piece = self.pieces[rook_target as usize];
            // The move generator only emits castling when the rook is on
            // its starting square, so this always succeeds for real moves
            if let Some(rook) = self.pieces[rook_start as usize] {
                assert!(
                    rook.kind == Kind::Rook && rook.color == piece.color,
                    "Castling square does not hold a friendly rook"
                );
                self.pieces[rook_target as usize] = Some(rook);
                self.pieces[rook_start as usize] = None;
                if FULL {
                    self.key ^= piece_key(rook, rook_start);
                    self.key ^= piece_key(rook, rook_target);
                }
            }
        }

        if FULL {
            // Update the castling rights
            if piece.kind == Kind::King {
                clear_castling_rights(self, piece.color);
            }
            if piece.kind == Kind::Rook {
                clear_rook_castling_right(self, start, piece.color);
            }
            if let Some(Piece {
                kind: Kind::Rook,
                color,
            }) = captured_piece
            {
                clear_rook_castling_right(self, target, color);
            }
            self.key ^= castling_key(self.white_castling_rights, self.black_castling_rights);

            // A double pawn push creates an en passant possibility,
            // any other move clears it
            let is_pawn = piece.kind == Kind::Pawn;
            let is_double_push = is_pawn && (target - start).abs() == 16;
            let capture = captured_piece.is_some() || en_passant_capture;
            self.en_passant = is_double_push.then_some((start + target) / 2);
            self.key ^= ep_key(self.en_passant);

            // Update the move counters (saturating: an absurd FEN counter
            // must not overflow and panic the main thread)
            self.halfmove_clock = if is_pawn || capture {
                0
            } else {
                self.halfmove_clock.saturating_add(1)
            };
            if self.turn == Color::Black {
                self.fullmove_number = self.fullmove_number.saturating_add(1);
            }

            self.turn = self.turn.opposite();
            self.key ^= SIDE_KEY;
        }

        undo
    }

    // Restore the exact prior state saved by make_move_inplace. Must be
    // called with the same move and the same FULL as the make; pieces
    // are restored in the reverse order they were written so the
    // restoration is exact.
    pub(crate) fn unmake_move<const FULL: bool>(&mut self, m: &Move, undo: &Undo) {
        if undo.moved.is_none() {
            // No-op move: the board was left unchanged
            return;
        }
        let start = m.start();
        let target = m.target();

        if undo.rook_from >= 0 {
            self.pieces[undo.rook_from as usize] = undo.rook_from_piece;
            self.pieces[undo.rook_to as usize] = undo.rook_to_piece;
        }
        if undo.ep_square >= 0 {
            self.pieces[undo.ep_square as usize] = undo.ep_piece;
        }
        self.pieces[start as usize] = undo.moved;
        self.pieces[target as usize] = undo.captured;

        if FULL {
            self.white_castling_rights = undo.white_castling_rights;
            self.black_castling_rights = undo.black_castling_rights;
            self.en_passant = undo.en_passant;
            self.halfmove_clock = undo.halfmove_clock;
            self.fullmove_number = undo.fullmove_number;
            self.key = undo.key;
            self.turn = undo.turn;
        }
    }

    // Return a new board with the turn passed (a "null move"): the side
    // to move flips, the en passant square is cleared and the counters
    // advance. Used by null-move pruning, which only calls it when the
    // side to move is not in check.
    pub fn make_null_move(&self) -> Self {
        let mut board = self.clone();
        board.key ^= ep_key(self.en_passant);
        board.en_passant = None;
        board.key ^= SIDE_KEY;
        board.turn = self.turn.opposite();
        board.halfmove_clock = board.halfmove_clock.saturating_add(1);
        if self.turn == Color::Black {
            board.fullmove_number = board.fullmove_number.saturating_add(1);
        }
        board
    }

    // The Zobrist key of the position
    pub(crate) fn key(&self) -> u64 {
        self.key
    }

    // Halfmoves since the last pawn move or capture (50-move rule)
    pub(crate) fn halfmove_clock(&self) -> u32 {
        self.halfmove_clock
    }

    // Does the given side have any piece besides pawns and the king?
    // Guards null-move pruning against zugzwang endgames.
    pub(crate) fn has_non_pawn_material(&self, color: Color) -> bool {
        self.pieces
            .iter()
            .flatten()
            .any(|p| p.color == color && p.kind != Kind::Pawn && p.kind != Kind::King)
    }

    // Is the material insufficient to mate (a dead position)? True for
    // K vs K, K+B vs K and K+N vs K. Richer cases (K+B vs K+B, K+N vs
    // K+N) are left to the referee. Used by the search's draw knowledge.
    pub(crate) fn has_insufficient_material(&self) -> bool {
        let mut minors = 0;
        for piece in self.pieces.iter().flatten() {
            match piece.kind {
                Kind::Pawn | Kind::Rook | Kind::Queen => return false,
                Kind::Bishop | Kind::Knight => minors += 1,
                Kind::King => {}
            }
        }
        minors <= 1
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

        let en_passant = self
            .en_passant
            .map_or_else(|| String::from("-"), square_to_algebraic);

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
                } else {
                    print!(" {square} │");
                }
            } // end iteration thru files
            if rank > 0 {
                println!("\n ├───┼───┼───┼───┼───┼───┼───┼───┤");
            } else {
                println!(); // line break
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

// Inverse of square_from_algebraic
pub(crate) fn square_to_algebraic(square: i32) -> String {
    let file = (b'a' + (square % 8) as u8) as char;
    let rank = square / 8 + 1;
    format!("{file}{rank}")
}

pub(crate) fn square_from_algebraic(algebraic: &str) -> Result<i32, &'static str> {
    let bytes = algebraic.as_bytes();
    if bytes.len() != 2 {
        return Err("Algebraic notation does not contain 2 characters");
    }
    if !(b'a'..=b'h').contains(&bytes[0]) {
        return Err("File value is invalid");
    }
    if !(b'1'..=b'8').contains(&bytes[1]) {
        return Err("Rank value is invalid");
    }

    // Files are a-h (0-7), ranks are 1-8 in algebraic notation and
    // 0-7 on the board
    Ok((bytes[1] - b'1') as i32 * 8 + (bytes[0] - b'a') as i32)
}
