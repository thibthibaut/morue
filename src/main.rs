mod board;
mod eval;
mod search;
mod tt;
mod uci;

use std::sync::Arc;

use board::*;
use eval::*;
use search::*;

// Count the leaf nodes in the move tree at the given depth.
// Used to validate the move generator against known perft values.
fn perft(board: &Board, depth: u32) -> u64 {
    if depth == 0 {
        return 1;
    }

    let moves = board.generate_legal_moves();
    if depth == 1 {
        return moves.len() as u64;
    }

    moves
        .iter()
        .map(|m| perft(&board.make_move(m), depth - 1))
        .sum()
}

// Statistics about the moves at the leaf depth of the move tree,
// matching the columns of the Chess Programming Wiki perft tables:
// captures include en passant captures, and checks include discovery
// checks, double checks and checkmates
#[derive(Default, Debug, PartialEq)]
struct PerftStats {
    nodes: u64,
    captures: u64,
    en_passant: u64,
    castles: u64,
    promotions: u64,
    checks: u64,
    discovery_checks: u64,
    double_checks: u64,
    checkmates: u64,
}

impl PerftStats {
    fn add(&mut self, other: &PerftStats) {
        self.nodes += other.nodes;
        self.captures += other.captures;
        self.en_passant += other.en_passant;
        self.castles += other.castles;
        self.promotions += other.promotions;
        self.checks += other.checks;
        self.discovery_checks += other.discovery_checks;
        self.double_checks += other.double_checks;
        self.checkmates += other.checkmates;
    }
}

fn perft_stats(board: &Board, depth: u32) -> PerftStats {
    if depth == 0 {
        return PerftStats {
            nodes: 1,
            ..Default::default()
        };
    }

    let moves = board.generate_legal_moves();

    if depth == 1 {
        let mut stats = PerftStats {
            nodes: moves.len() as u64,
            ..Default::default()
        };
        for m in &moves {
            if board.is_capture(m) {
                stats.captures += 1;
            }
            if board.is_en_passant(m) {
                stats.en_passant += 1;
            }
            if board.is_castling(m) {
                stats.castles += 1;
            }
            if m.promotion().is_some() {
                stats.promotions += 1;
            }

            // Check statistics on the resulting board
            let new_board = board.make_move(m);
            if let Some(king_square) = new_board.king_square(new_board.turn()) {
                let attackers = new_board.attackers_to(king_square, board.turn());
                if !attackers.is_empty() {
                    stats.checks += 1;
                    // A discovery check is delivered by a piece other than
                    // the one that moved
                    if !attackers.contains(&m.target()) {
                        stats.discovery_checks += 1;
                    }
                    if attackers.len() >= 2 {
                        stats.double_checks += 1;
                    }
                    if new_board.generate_legal_moves().is_empty() {
                        stats.checkmates += 1;
                    }
                }
            }
        }
        return stats;
    }

    let mut total = PerftStats::default();
    for m in &moves {
        let child = perft_stats(&board.make_move(m), depth - 1);
        total.add(&child);
    }
    total
}

fn main() {
    match std::env::args().nth(1).as_deref() {
        Some("--demo") => demo(),
        Some("--eval") => eval_batch(),
        _ => uci::run(Arc::new(BasicEval)),
    }
}

// Batch evaluation mode (`moruesec --eval`): read FEN lines from stdin
// (4 or 6 fields; 4-field FENs get " 0 1" appended) and print the
// BasicEval score in centipawns, one per line, or "ERROR" for invalid
// input. Used by the heuristic-learning measurement loop to score
// positions in bulk.
fn eval_batch() {
    use std::io::BufRead;
    let stdin = std::io::stdin();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        let fen = line.trim();
        if fen.is_empty() {
            continue;
        }
        let fen = if fen.split_whitespace().count() == 4 {
            format!("{fen} 0 1")
        } else {
            fen.to_string()
        };
        match Board::from_fen(&fen) {
            Ok(board) => {
                let score = BasicEval.evaluate(&board);
                println!("{score}");
            }
            Err(_) => println!("ERROR"),
        }
    }
}

// Demo mode (`cargo run -- --demo`): print moves, eval, a search and
// perft for the starting position, then play the first move.
fn demo() {
    let board = match Board::from_fen(STARTPOS_FEN) {
        Ok(board) => board,
        Err(e) => {
            eprintln!("Invalid FEN: {e}");
            return;
        }
    };

    let moves = board.generate_legal_moves();
    for m in &moves {
        println!("{m:#?}");
    }
    println!("{} legal moves", moves.len());

    board.display();

    println!("static eval: {}", BasicEval.evaluate(&board));

    let result = search(&board, &BasicEval, 3, None, None);
    println!(
        "search: depth {} score {} nodes {} best {:?}",
        result.depth, result.score, result.nodes, result.best_move
    );

    println!("perft(3): {}", perft(&board, 3));

    let stats = perft_stats(&board, 3);
    println!(
        "perft(3) stats: {} nodes, {} captures, {} checks, {} checkmates",
        stats.nodes, stats.captures, stats.checks, stats.checkmates
    );

    // Play the first generated move and show the resulting position
    if let Some(m) = moves.first() {
        let new_board = board.make_move(m);
        println!("{}", new_board.to_fen());
        new_board.display();
    }
}

#[cfg(test)]
mod tests {
    use super::*; // Import everything from the outer module
    use std::sync::atomic::AtomicBool;
    use std::time::{Duration, Instant};

    fn swap_case(c: char) -> char {
        if c.is_ascii_uppercase() {
            c.to_ascii_lowercase()
        } else {
            c.to_ascii_uppercase()
        }
    }

    // Mirror a position vertically (rank 1 <-> rank 8) and swap the colors.
    // A color-symmetric move generator must produce the same number of
    // pseudo-legal moves for the mirrored position.
    fn mirror_fen(fen: &str) -> String {
        let parts: Vec<&str> = fen.split_whitespace().collect();
        assert_eq!(parts.len(), 6, "Invalid FEN: {fen}");

        let pieces = parts[0]
            .split('/')
            .rev()
            .map(|rank| rank.chars().map(swap_case).collect::<String>())
            .collect::<Vec<String>>()
            .join("/");

        let turn = if parts[1] == "w" { "b" } else { "w" };

        let castling = if parts[2] == "-" {
            String::from("-")
        } else {
            parts[2].chars().map(swap_case).collect()
        };

        let en_passant = if parts[3] == "-" {
            String::from("-")
        } else {
            let mut chars = parts[3].chars();
            let file = chars.next().unwrap();
            let rank = chars.next().unwrap().to_digit(10).unwrap();
            format!("{}{}", file, 9 - rank)
        };

        format!(
            "{} {} {} {} {} {}",
            pieces, turn, castling, en_passant, parts[4], parts[5]
        )
    }

    // Mirror a position horizontally (file a <-> h), swapping the
    // castling sides. Castling itself is anchored to fixed files, so
    // only positions without castling rights are symmetric under this
    // transform
    fn mirror_fen_horizontal(fen: &str) -> String {
        let parts: Vec<&str> = fen.split_whitespace().collect();
        assert_eq!(parts.len(), 6, "Invalid FEN: {fen}");

        let pieces = parts[0]
            .split('/')
            .map(|rank| rank.chars().rev().collect::<String>())
            .collect::<Vec<String>>()
            .join("/");

        let castling = parts[2]
            .chars()
            .map(|c| match c {
                'K' => 'Q',
                'Q' => 'K',
                'k' => 'q',
                'q' => 'k',
                other => other,
            })
            .collect::<String>();

        let en_passant = if parts[3] == "-" {
            String::from("-")
        } else {
            let mut chars = parts[3].chars();
            let file = chars.next().unwrap();
            let rank = chars.next().unwrap();
            let mirrored_file = (b'h' - (file as u8 - b'a')) as char;
            format!("{mirrored_file}{rank}")
        };

        format!(
            "{} {} {} {} {} {}",
            pieces, parts[1], castling, en_passant, parts[4], parts[5]
        )
    }

    // Find a move produced by the generator from its start and target
    // squares (a1 = 0, h1 = 7, a8 = 56, h8 = 63), so tests apply real
    // generated moves
    fn find_move(board: &Board, start: i32, target: i32, promotion: Option<Kind>) -> Move {
        board
            .generate_pseudo_legal_moves()
            .into_iter()
            .find(|m| m.start() == start && m.target() == target && m.promotion() == promotion)
            .unwrap_or_else(|| {
                panic!(
                    "Move {start} -> {target} (promotion {promotion:?}) not found in the generated moves"
                )
            })
    }

    fn check_stats(fen: &str, depth: u32, expected: PerftStats) {
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(
            perft_stats(&board, depth),
            expected,
            "perft stats mismatch for {fen} at depth {depth}"
        );
    }


    // Tests calling generate_pseudo_legal_moves assert pseudo-legal move
    // counts (king safety not filtered); tests calling generate_legal_moves
    // assert fully legal counts

    #[test]
    fn test_starting_pos() {
        let fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();

        // Check if the number of generated moves is 20
        assert_eq!(moves.len(), 20, "The number of moves should be 20");
    }

    #[test]
    fn test_knight_moves() {
        let fen = "N6N/8/6r1/N2N4/5N2/8/8/N6N w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 26, "The number of knight moves should be 26");
    }
    #[test]
    fn test_rook_moves_blocked() {
        let fen =
            "RPNNNNPR/PNNNNNNP/NNNNNNNN/NNNNNNNN/NNNNNNNN/NNNNNNNN/NNNNNNNN/RNNNNNNR w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        // Every piece is surrounded by own pieces: no moves at all
        assert!(moves.is_empty(), "No moves should be generated");
    }

    #[test]
    fn test_one_rook_moves() {
        let fen = "8/8/8/8/8/8/8/7R w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 14, "The number of rook moves should be 14");
    }
    #[test]
    fn test_rook_capture_moves() {
        let fen = "8/8/3n4/8/1n1R1n2/8/3n4/8 w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 8, "The number of rook moves should be 8");
    }

    #[test]
    fn test_bishop_moves() {
        let fen = "8/8/8/8/3B4/8/8/8 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 13, "The number of bishop moves should be 13");
    }

    #[test]
    fn test_queen_moves() {
        let fen = "8/8/8/8/3Q4/8/8/8 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 27, "The number of queen moves should be 27");
    }

    #[test]
    fn test_king_moves() {
        let fen = "8/8/8/8/3K4/8/8/8 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 8, "The number of king moves should be 8");
    }

    #[test]
    fn test_king_moves_corner() {
        // Also checks that the king does not wrap around the board files
        let fen = "8/8/8/8/8/8/8/K7 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 3, "The number of king moves should be 3");
    }

    #[test]
    fn test_castling_moves() {
        let fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 26, "The number of moves should be 26");
    }

    #[test]
    fn test_castling_no_rights() {
        let fen = "r3k2r/8/8/8/8/8/8/R3K2R w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 24, "The number of moves should be 24");
    }

    #[test]
    fn test_en_passant() {
        let fen = "8/8/8/3pP3/8/8/8/8 w - d6 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 2, "The number of moves should be 2");
    }

    #[test]
    fn test_en_passant_black() {
        let fen = "8/8/8/8/3pP3/8/8/8 b - e3 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 2, "The number of moves should be 2");
    }

    #[test]
    fn test_pawn_capture_promotions() {
        let fen = "n1n5/1P6/8/8/8/8/8/8 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 12, "The number of moves should be 12");
    }

    #[test]
    fn test_pawn_on_last_rank_no_moves() {
        // A black pawn on the first rank must not panic nor generate moves
        let fen = "8/8/8/8/8/8/8/p7 b - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert!(moves.is_empty(), "A pawn on the last rank should have no moves");
    }

    // ---- Pawns ----

    #[test]
    fn test_pawn_double_push_blocked() {
        // The black pawn on e4 blocks the double push, but e3 is free
        let fen = "4k3/8/8/8/4p3/8/4P3/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 5, "Only the single push and the king moves");
    }

    #[test]
    fn test_pawn_blocked() {
        // The black pawn on e3 blocks the white pawn completely
        let fen = "4k3/8/8/8/8/4p3/4P3/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 4, "Only the king moves should be generated");
    }

    #[test]
    fn test_pawn_cannot_capture_own_piece() {
        // The white knight on d5 cannot be captured by the e4 pawn
        let fen = "4k3/8/8/3N4/4P3/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 14, "Pawn push, 8 knight moves and 5 king moves");
    }

    #[test]
    fn test_pawn_no_wrap_capture_a_file() {
        // The knight on h5 must not be capturable by the a5 pawn:
        // captures never wrap around the files
        let fen = "4k3/8/8/P6n/8/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 6, "Pawn push and 5 king moves only");
    }

    #[test]
    fn test_pawn_no_wrap_capture_h_file() {
        // The knight on a6 must not be capturable by the h5 pawn
        let fen = "4k3/n7/7P/8/8/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 6, "Pawn push and 5 king moves only");
    }

    #[test]
    fn test_pawn_push_promotion() {
        // 4 promotions on c8 plus 3 king moves
        let fen = "8/2P5/8/8/8/8/8/k6K w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 7, "4 promotions and 3 king moves");
    }

    #[test]
    fn test_pawn_black_promotion() {
        let fen = "K6k/8/8/8/8/8/2p5/8 b - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 7, "4 promotions and 3 king moves");
    }

    #[test]
    fn test_pawn_black_capture_promotion() {
        // Push on c1 and capture on b1, both with 4 promotions
        let fen = "7k/8/8/8/8/8/2p5/KN6 b - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 11, "8 promotions and 3 king moves");
    }

    #[test]
    fn test_en_passant_without_pawn() {
        // The en passant square is set but no pawn can capture on it
        let fen = "8/8/8/8/8/8/8/K6k w - d6 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 3, "Only the 3 king moves should be generated");
    }

    // ---- Knights ----

    #[test]
    fn test_knight_corner() {
        let fen = "4k3/8/8/8/8/8/8/N6K w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 5, "2 knight moves and 3 king moves");
    }

    #[test]
    fn test_knight_center() {
        let fen = "4k3/8/8/8/3N4/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 13, "8 knight moves and 5 king moves");
    }

    #[test]
    fn test_knight_capture_and_own_piece_block() {
        // The knight captures the black pawn on c6 but cannot go to e6
        // which is occupied by a white pawn
        let fen = "4k3/8/2p1P3/8/3N4/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 13, "7 knight moves, 1 pawn push and 5 king moves");
    }

    // ---- Sliding pieces ----

    #[test]
    fn test_bishop_blocked_and_capture() {
        // The bishop is blocked by its own pawn on e5 and captures the
        // black pawn on c5
        let fen = "4k3/8/8/2p1P3/3B4/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 13, "7 bishop moves, 1 pawn push and 5 king moves");
    }

    #[test]
    fn test_queen_blocked_and_capture() {
        // The queen is blocked upwards by its own rook and captures the
        // black knight on b4
        let fen = "4k3/8/3R4/8/1n1Q4/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 38, "23 queen moves, 10 rook moves and 5 king moves");
    }

    #[test]
    fn test_queen_corner_a1() {
        let fen = "1k6/8/8/8/8/8/8/Q6K w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 23, "20 queen moves and 3 king moves");
    }

    #[test]
    fn test_queen_corner_h1() {
        let fen = "1k6/8/8/8/8/8/8/K6Q w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 23, "20 queen moves and 3 king moves");
    }

    // ---- King ----

    #[test]
    fn test_king_edge() {
        let fen = "4k3/8/8/8/8/8/8/3K4 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 5, "The king on d1 has 5 moves");
    }

    #[test]
    fn test_king_edge_left_file() {
        let fen = "4k3/8/8/8/8/K7/8/8 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 5, "The king on a3 has 5 moves");
    }

    #[test]
    fn test_king_corner_h1() {
        let fen = "4k3/8/8/8/8/8/8/7K w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 3, "The king on h1 has 3 moves");
    }

    // ---- Castling ----

    #[test]
    fn test_castling_short_side_only() {
        let fen = "4k3/8/8/8/8/8/8/R3K2R w K - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 25, "Only the short castle should be added");
    }

    #[test]
    fn test_castling_long_side_only() {
        let fen = "4k3/8/8/8/8/8/8/R3K2R w Q - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 25, "Only the long castle should be added");
    }

    #[test]
    fn test_castling_rights_without_rooks() {
        // Castling rights but no rooks on the board: no castles
        let fen = "4k3/8/8/8/8/8/8/4K3 w KQ - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 5, "Only the 5 king moves should be generated");
    }

    #[test]
    fn test_castling_king_not_on_start_square() {
        // The king on e2 has castling rights but cannot castle
        let fen = "4k3/8/8/8/8/8/4K3/R6R w KQ - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 34, "8 king moves and 13 moves per rook");
    }

    #[test]
    fn test_castling_blocked_by_pieces() {
        // The knights on b1 and g1 block both castles
        let fen = "4k3/8/8/8/8/8/8/RN2K1NR w KQ - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 25, "No castles should be generated");
    }

    #[test]
    fn test_castling_black() {
        let fen = "r3k2r/8/8/8/8/8/8/4K3 b kq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 26, "Black should have both castles available");
    }

    #[test]
    fn test_castling_while_in_check_is_pseudo_legal() {
        // Pseudo-legal generation does not check whether the king is in
        // check or passes through an attacked square: both castles are
        // generated even though the black rook on e2 gives check.
        // Filtering these out is the job of a future legal move generator.
        let fen = "1k6/8/8/8/8/8/4r3/R3K2R w KQ - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 26, "Both castles are pseudo-legal here");
    }

    // ---- Pseudo-legal semantics ----

    #[test]
    fn test_pinned_piece_still_generates_moves() {
        // The white rook on e2 is pinned by the black rook on e8, but
        // pseudo-legal generation ignores pins: all 13 rook moves are
        // generated
        let fen = "k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 17, "13 rook moves and 4 king moves");
    }

    #[test]
    fn test_king_in_check_still_generates_moves() {
        // The king is in check from the rook on e8, but pseudo-legal
        // generation still produces all its moves
        let fen = "k3r3/8/8/8/8/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let moves = board.generate_pseudo_legal_moves();
        assert_eq!(moves.len(), 5, "All 5 king moves are pseudo-legal");
    }

    // ---- Color symmetry ----

    #[test]
    fn test_color_mirror_symmetry() {
        let fens = [
            "4k3/8/8/3N4/4P3/8/8/4K3 w - - 0 1",
            "8/8/8/3pP3/8/8/8/K6k w - d6 0 1",
            "4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1",
            "1n6/2P5/8/8/8/8/8/k6K w - - 0 1",
        ];

        for fen in fens {
            let board = Board::from_fen(fen).unwrap();
            let mirrored = Board::from_fen(&mirror_fen(fen)).unwrap();
            assert_eq!(
                board.generate_pseudo_legal_moves().len(),
                mirrored.generate_pseudo_legal_moves().len(),
                "The mirrored position should generate the same moves: {fen}"
            );
            assert_eq!(
                board.generate_legal_moves().len(),
                mirrored.generate_legal_moves().len(),
                "The mirrored position should generate the same legal moves: {fen}"
            );
        }
    }

    // ---- Making moves and FEN output ----

    #[test]
    fn test_to_fen_round_trip() {
        let fens = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "8/8/8/3pP3/8/8/8/K6k w - d6 0 1",
            "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2",
            "4k3/8/8/8/8/8/8/4K2R w K - 3 17",
        ];

        for fen in fens {
            let board = Board::from_fen(fen).unwrap();
            assert_eq!(board.to_fen(), fen, "FEN round trip failed");
        }
    }

    #[test]
    fn test_make_move_double_push() {
        let fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let m = find_move(&board, 12, 28, None); // e2e4
        let new_board = board.make_move(&m);

        assert_eq!(
            new_board.to_fen(),
            "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
        );
        // make_move returns a new board, the original is unchanged
        assert_eq!(board.to_fen(), fen);
    }

    #[test]
    fn test_make_move_black_double_push() {
        let board = Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 12, 28, None)); // e2e4
        let board = board.make_move(&find_move(&board, 52, 36, None)); // e7e5

        assert_eq!(
            board.to_fen(),
            "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2"
        );
    }

    #[test]
    fn test_make_move_quiet_moves_counters() {
        // Quiet moves increment the halfmove clock, and the fullmove
        // number increases after each black move
        let board = Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 6, 21, None)); // g1f3
        let board = board.make_move(&find_move(&board, 62, 45, None)); // g8f6

        assert_eq!(
            board.to_fen(),
            "rnbqkb1r/pppppppp/5n2/8/8/5N2/PPPPPPPP/RNBQKB1R w KQkq - 2 2"
        );
    }

    #[test]
    fn test_make_move_capture() {
        let board = Board::from_fen("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 28, 35, None)); // e4d5

        assert_eq!(board.to_fen(), "4k3/8/8/3P4/8/8/8/4K3 b - - 0 1");
    }

    #[test]
    fn test_make_move_en_passant() {
        let board =
            Board::from_fen("8/8/8/3pP3/8/8/8/K6k w - d6 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 36, 43, None)); // e5d6

        // The captured pawn on d5 is removed
        assert_eq!(board.to_fen(), "8/8/3P4/8/8/8/8/K6k b - - 0 1");
    }

    #[test]
    fn test_make_move_en_passant_black() {
        let board =
            Board::from_fen("K6k/8/8/8/3pP3/8/8/8 b - e3 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 27, 20, None)); // d4e3

        // The captured pawn on e4 is removed
        assert_eq!(board.to_fen(), "K6k/8/8/8/8/4p3/8/8 w - - 0 2");
    }

    #[test]
    fn test_make_move_clears_en_passant() {
        // Any move other than a double push clears the en passant square
        let board =
            Board::from_fen("8/8/8/3pP3/8/8/8/K6k w - d6 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 0, 8, None)); // a1a2

        assert_eq!(board.to_fen(), "8/8/8/3pP3/8/8/K7/7k b - - 1 1");
    }

    #[test]
    fn test_make_move_castling_short() {
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 4, 6, None)); // e1g1

        // The rook moves from h1 to f1 and white loses both castling rights
        assert_eq!(
            board.to_fen(),
            "r3k2r/8/8/8/8/8/8/R4RK1 b kq - 1 1"
        );
    }

    #[test]
    fn test_make_move_castling_long_black() {
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 60, 58, None)); // e8c8

        // The rook moves from a8 to d8 and black loses both castling rights
        assert_eq!(
            board.to_fen(),
            "2kr3r/8/8/8/8/8/8/R3K2R w KQ - 1 2"
        );
    }

    #[test]
    fn test_make_move_rook_clears_castling_right() {
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 0, 8, None)); // a1a2

        // Moving the rook from a1 only clears the long side right
        assert_eq!(
            board.to_fen(),
            "r3k2r/8/8/8/8/8/R7/4K2R b Kkq - 1 1"
        );
    }

    #[test]
    fn test_make_move_rook_capture_clears_castling_rights() {
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 0, 56, None)); // a1a8

        // The white rook leaving a1 clears white's long side right,
        // and capturing the rook on a8 clears black's long side right
        assert_eq!(
            board.to_fen(),
            "R3k2r/8/8/8/8/8/8/4K2R b Kk - 0 1"
        );
    }

    #[test]
    fn test_make_move_king_clears_castling_rights() {
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 4, 12, None)); // e1e2

        assert_eq!(
            board.to_fen(),
            "r3k2r/8/8/8/8/8/4K3/R6R b kq - 1 1"
        );
    }

    #[test]
    fn test_make_move_promotion() {
        let fen = "8/2P5/8/8/8/8/8/k6K w - - 0 1";
        let board = Board::from_fen(fen).unwrap();

        let queen = board.make_move(&find_move(&board, 50, 58, Some(Kind::Queen))); // c7c8q
        assert_eq!(queen.to_fen(), "2Q5/8/8/8/8/8/8/k6K b - - 0 1");

        let rook = board.make_move(&find_move(&board, 50, 58, Some(Kind::Rook))); // c7c8r
        assert_eq!(rook.to_fen(), "2R5/8/8/8/8/8/8/k6K b - - 0 1");

        let bishop = board.make_move(&find_move(&board, 50, 58, Some(Kind::Bishop))); // c7c8b
        assert_eq!(bishop.to_fen(), "2B5/8/8/8/8/8/8/k6K b - - 0 1");

        let knight = board.make_move(&find_move(&board, 50, 58, Some(Kind::Knight))); // c7c8n
        assert_eq!(knight.to_fen(), "2N5/8/8/8/8/8/8/k6K b - - 0 1");
    }

    #[test]
    fn test_make_move_castling_long_white() {
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 4, 2, None)); // e1c1

        // The rook moves from a1 to d1 and white loses both castling rights
        assert_eq!(board.to_fen(), "r3k2r/8/8/8/8/8/8/2KR3R b kq - 1 1");
    }

    #[test]
    fn test_make_move_castling_short_black() {
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 60, 62, None)); // e8g8

        // The rook moves from h8 to f8 and black loses both castling rights
        assert_eq!(board.to_fen(), "r4rk1/8/8/8/8/8/8/R3K2R w KQ - 1 2");
    }

    #[test]
    fn test_make_move_capture_resets_halfmove_clock() {
        // A capture resets the halfmove clock even when it is not zero
        let board =
            Board::from_fen("4k3/8/8/3p4/4P3/8/8/4K3 w - - 5 12").unwrap();
        let board = board.make_move(&find_move(&board, 28, 35, None)); // e4d5

        assert_eq!(board.to_fen(), "4k3/8/8/3P4/8/8/8/4K3 b - - 0 12");
    }

    #[test]
    fn test_make_move_non_rook_on_corner_keeps_rights() {
        // Only rooks and kings affect castling rights: a knight leaving
        // a1 keeps them
        let board = Board::from_fen("4k3/8/8/8/8/8/8/N3K2R w KQ - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 0, 10, None)); // a1c2

        assert_eq!(board.to_fen(), "4k3/8/8/8/8/8/2N5/4K2R b KQ - 1 1");
    }

    #[test]
    fn test_make_move_rook_captured_by_non_rook() {
        // A bishop capturing the rook on a8 clears black's long side right
        let board = Board::from_fen("r3k3/1B6/8/8/8/8/8/4K3 w q - 0 1").unwrap();
        let board = board.make_move(&find_move(&board, 49, 56, None)); // b7a8

        assert_eq!(board.to_fen(), "B3k3/8/8/8/8/8/8/4K3 b - - 0 1");
    }

    // ---- Legal move generation ----

    #[test]
    fn test_legal_moves_starting_pos() {
        let fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_legal_moves().len(), 20);
    }

    #[test]
    fn test_legal_moves_castling_normal() {
        // No check involved: all pseudo-legal moves are legal
        let fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_legal_moves().len(), 26);
    }

    #[test]
    fn test_legal_moves_pinned_piece() {
        // The rook on e2 is pinned: only the moves along the e-file
        // keep the king safe
        let fen = "k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_pseudo_legal_moves().len(), 17);
        assert_eq!(board.generate_legal_moves().len(), 10);
    }

    #[test]
    fn test_legal_moves_king_in_check() {
        // The king must get out of check: e2 stays on the attacked
        // e-file and is excluded
        let fen = "k3r3/8/8/8/8/8/8/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_pseudo_legal_moves().len(), 5);
        assert_eq!(board.generate_legal_moves().len(), 4);
    }

    #[test]
    fn test_legal_moves_castling_out_of_check() {
        // The king is in check from the rook on e2: no castling, and
        // only the king moves that resolve the check are legal
        let fen = "1k6/8/8/8/8/8/4r3/R3K2R w KQ - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_legal_moves().len(), 3);
    }

    #[test]
    fn test_legal_moves_castling_through_check() {
        // The rook on f2 attacks f1, the transit square of the short
        // castle: only the long castle is legal
        let fen = "1k6/8/8/8/8/8/5r2/R3K2R w KQ - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_legal_moves().len(), 22);
    }

    #[test]
    fn test_legal_moves_castling_into_check() {
        // The rook on g2 attacks g1, the destination of the short
        // castle: only the long castle is legal
        let fen = "1k6/8/8/8/8/8/6r1/R3K2R w KQ - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_legal_moves().len(), 22);
    }

    #[test]
    fn test_legal_moves_en_passant_pin() {
        // Capturing en passant would remove both pawns from the 5th
        // rank and expose the king on a5 to the rook on h5
        let fen = "8/8/8/KPp4r/8/8/8/7k w - c6 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_pseudo_legal_moves().len(), 6);
        assert_eq!(board.generate_legal_moves().len(), 4);
    }

    #[test]
    fn test_legal_moves_double_check() {
        // Two rooks give check: only king moves can resolve it
        let fen = "k3r3/8/8/8/8/8/8/R2rK2R w KQ - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_legal_moves().len(), 2);
    }

    #[test]
    fn test_legal_moves_king_cannot_move_into_check() {
        // The rook on g2 attacks the second rank
        let fen = "k7/8/8/8/8/8/6r1/4K3 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_pseudo_legal_moves().len(), 5);
        assert_eq!(board.generate_legal_moves().len(), 2);
    }

    #[test]
    fn test_legal_moves_checkmate() {
        // Ladder mate: no legal moves, but pseudo-legal generation
        // still produces king moves
        let fen = "1R3k2/2R5/8/8/8/1K6/8/8 b - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_pseudo_legal_moves().len(), 5);
        assert_eq!(board.generate_legal_moves().len(), 0);
    }

    #[test]
    fn test_legal_moves_stalemate() {
        // The king is not in check but has no legal move
        let fen = "k7/1R6/2K5/8/8/8/8/8 b - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(board.generate_pseudo_legal_moves().len(), 3);
        assert_eq!(board.generate_legal_moves().len(), 0);
    }

    #[test]
    fn test_is_square_attacked() {
        // Pawns, knights and king attacks from the starting position
        let board = Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        assert!(board.is_square_attacked(20, Color::White)); // e3, by the d2 and f2 pawns
        assert!(!board.is_square_attacked(20, Color::Black));
        assert!(!board.is_square_attacked(28, Color::White)); // e4
        assert!(board.is_square_attacked(21, Color::White)); // f3, by the g1 knight and the e2 and g2 pawns

        // Knight attacks and king attacks
        let board = Board::from_fen("4k3/8/8/8/3N4/8/8/4K3 w - - 0 1").unwrap();
        assert!(board.is_square_attacked(44, Color::White)); // e6, by the d4 knight
        assert!(!board.is_square_attacked(45, Color::White)); // f6
        assert!(board.is_square_attacked(11, Color::White)); // d2, by the e1 king

        // Sliding attacks: the rook attacks along the e-file but not
        // its own square
        let board = Board::from_fen("4k3/8/8/8/8/8/4R3/8 w - - 0 1").unwrap();
        assert!(board.is_square_attacked(52, Color::White)); // e7
        assert!(!board.is_square_attacked(12, Color::White)); // e2

        // Queen attacks along the diagonal and the file
        let board = Board::from_fen("4k3/8/8/8/3Q4/8/8/4K3 w - - 0 1").unwrap();
        assert!(board.is_square_attacked(63, Color::White)); // h8
        assert!(board.is_square_attacked(59, Color::White)); // d8

        // Black pawns attack downwards
        let board = Board::from_fen("4k3/8/8/3p4/8/8/8/4K3 b - - 0 1").unwrap();
        assert!(board.is_square_attacked(28, Color::Black)); // e4
        assert!(!board.is_square_attacked(28, Color::White));
        assert!(!board.is_square_attacked(36, Color::Black)); // e6

        // Attacks never wrap around the files
        let board = Board::from_fen("4k3/8/8/8/8/8/P7/4K3 w - - 0 1").unwrap();
        assert!(board.is_square_attacked(17, Color::White)); // b3, by the a2 pawn
        assert!(!board.is_square_attacked(31, Color::White)); // h3

        let board = Board::from_fen("4k3/8/8/8/8/8/8/N3K3 w - - 0 1").unwrap();
        assert!(board.is_square_attacked(10, Color::White)); // c2, by the a1 knight
        assert!(!board.is_square_attacked(15, Color::White)); // h2

        let board = Board::from_fen("4k3/8/8/8/8/8/8/R3K3 w - - 0 1").unwrap();
        assert!(board.is_square_attacked(56, Color::White)); // a8, by the a1 rook
        assert!(!board.is_square_attacked(7, Color::White)); // h1, blocked by the king

        let board = Board::from_fen("4k3/8/8/8/8/8/8/B3K3 w - - 0 1").unwrap();
        assert!(board.is_square_attacked(63, Color::White)); // h8, by the a1 bishop
        assert!(!board.is_square_attacked(7, Color::White)); // h1
    }

    // ---- Static evaluation ----

    #[test]
    fn test_eval_startpos_is_zero() {
        // The starting position is symmetric: every white piece has a
        // black mirror image with the same value
        let board =
            Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 0, "startpos must evaluate to 0");
    }

    #[test]
    fn test_eval_material() {
        // White has an extra rook on a1, whose piece-square bonus is 0;
        // the kings cancel out (both read table index 60 at any phase)
        let board = Board::from_fen("4k3/8/8/8/8/8/8/R3K3 w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 500, "eval of king + rook vs king");
    }

    #[test]
    fn test_eval_after_pawn_moves() {
        // 1. e4 gains 40 centipawns of piece-square bonus (e2: -20, e4: +20)
        let board =
            Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        let e4 = find_move(&board, 12, 28, None);
        let board = board.make_move(&e4);
        assert_eq!(BasicEval.evaluate(&board), 40, "eval after 1. e4");

        // 1. e4 e5 is symmetric again
        let e5 = find_move(&board, 52, 36, None);
        let board = board.make_move(&e5);
        assert_eq!(BasicEval.evaluate(&board), 0, "eval after 1. e4 e5");
    }

    #[test]
    fn test_eval_mirror_symmetry() {
        // A color-mirrored position must evaluate to the negated score
        let fens = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
            "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
            "4k3/8/8/3N4/4P3/8/8/4K3 w - - 0 1",
            // Asymmetric kings at phase 0: exercises the endgame king table
            "4k3/8/8/8/3K4/8/8/8 w - - 0 1",
            // Bishop-pair imbalances: the bonus must stay color-symmetric
            "4k3/8/8/8/8/8/8/B3K2B w - - 0 1",
            "b3k3/8/8/8/8/8/8/B3K2B w - - 0 1",
        ];
        for fen in fens {
            let board = Board::from_fen(fen).unwrap();
            let mirrored = Board::from_fen(&mirror_fen(fen)).unwrap();
            assert_eq!(
                BasicEval.evaluate(&board),
                -BasicEval.evaluate(&mirrored),
                "Eval mirror symmetry failed for {fen}"
            );
        }
    }

    #[test]
    fn test_eval_piece_values() {
        // Bare kings plus one white piece. The kings cancel (both read
        // table index 60 at any phase), so each case pins one material
        // value and one table entry, including the table orientation
        let cases = [
            ("4k3/8/8/8/8/1N6/8/4K3 w - - 0 1", 325), // N b3: 320 + 5
            ("4k3/8/8/8/8/1B6/8/4K3 w - - 0 1", 340), // B b3: 330 + 10
            ("4k3/8/8/8/8/8/8/3RK3 w - - 0 1", 505),  // R d1: 500 + 5
            ("4k3/8/8/8/8/1Q6/8/4K3 w - - 0 1", 905), // Q b3: 900 + 5
            ("4k3/8/8/8/8/1P6/8/4K3 w - - 0 1", 95),  // P b3: 100 - 5
            ("4k3/8/8/8/8/8/P7/4K3 w - - 0 1", 105),  // P a2: 100 + 5
        ];
        for (fen, expected) in cases {
            let board = Board::from_fen(fen).unwrap();
            assert_eq!(BasicEval.evaluate(&board), expected, "eval mismatch for {fen}");
        }

        // The king case pins the tapered king table at phase 0 (bare kings)
        // on a central square, where the endgame table is nonzero:
        // K e5 reads KING_TABLE_ENDGAME[28] = +10 and k e8 reads
        // [60] = 0, so the case fails if the king table were zeroed
        let board = Board::from_fen("4k3/8/8/4K3/8/8/8/8 w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 10, "eval mismatch for the king case");

        // The black mirror of the knight case pins black direct indexing
        let board = Board::from_fen("4k3/8/1n6/8/8/8/8/4K3 b - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), -325, "eval mismatch for black knight");
    }

    #[test]
    fn test_eval_capture() {
        // Symmetric pawns: eval 0. After exd5 the white pawn sits on d5
        // (piece-square bonus +25) and the black pawn is gone
        let board = Board::from_fen("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 0, "eval before the capture");
        let board = board.make_move(&find_move(&board, 28, 35, None)); // e4d5
        assert_eq!(BasicEval.evaluate(&board), 125, "eval after exd5");
    }

    #[test]
    fn test_eval_promotion() {
        // White pawn on c7 (bonus +50); at phase 0 (no non-pawn
        // material) the kings cancel: K h1 reads KING_TABLE_ENDGAME[63]
        // = 0, k a1 reads KING_TABLE_ENDGAME[0] = 0
        let board = Board::from_fen("8/2P5/8/8/8/8/8/k6K w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 150, "eval before promotion");
        // The promoted piece raises the phase (queen: 900, knight: 320,
        // both below KING_TAPER_CAP), so the kings taper toward the
        // middlegame table and net +18 (queen) resp. +6 (knight) on top
        // of the piece's own value
        let queen = board.make_move(&find_move(&board, 50, 58, Some(Kind::Queen)));
        assert_eq!(BasicEval.evaluate(&queen), 908, "eval after c8=Q");
        let knight = board.make_move(&find_move(&board, 50, 58, Some(Kind::Knight)));
        assert_eq!(BasicEval.evaluate(&knight), 296, "eval after c8=N");

        // The black mirror: pawn on c2, kings cancel, then net -18
        let board = Board::from_fen("K6k/8/8/8/8/8/2p5/8 b - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), -150, "eval before black promotion");
        let queen = board.make_move(&find_move(&board, 10, 2, Some(Kind::Queen)));
        assert_eq!(BasicEval.evaluate(&queen), -908, "eval after c1=Q");
    }

    #[test]
    fn test_eval_castling() {
        // Symmetric rooks and kings: eval 0
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 0, "eval before castling");

        // Four rooks give phase 2000, below KING_TAPER_CAP (2400), so
        // the king entries taper: O-O: K g1 reads
        // (30*2000 + 0*400)/2400 = 25 against k e8's 0, R f1 adds 0;
        // O-O-O: K c1 reads (10*2000 + 0*400)/2400 = 8, R d1 adds +5
        // (division truncates toward zero)
        let short = board.make_move(&find_move(&board, 4, 6, None));
        assert_eq!(BasicEval.evaluate(&short), 25, "eval after O-O");
        let long = board.make_move(&find_move(&board, 4, 2, None));
        assert_eq!(BasicEval.evaluate(&long), 13, "eval after O-O-O");

        // Black castling mirrors the scores
        let board = Board::from_fen("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1").unwrap();
        let short = board.make_move(&find_move(&board, 60, 62, None));
        assert_eq!(BasicEval.evaluate(&short), -25, "eval after black O-O");
        let long = board.make_move(&find_move(&board, 60, 58, None));
        assert_eq!(BasicEval.evaluate(&long), -13, "eval after black O-O-O");
    }

    #[test]
    fn test_eval_en_passant() {
        // White pawn e5 (+25), black pawn d5 (-20); at phase 0 the
        // kings cancel (K a1 reads KING_TABLE_ENDGAME[56] = 0,
        // k h1 reads KING_TABLE_ENDGAME[7] = 0)
        let board = Board::from_fen("8/8/8/3pP3/8/8/8/K6k w - d6 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 5, "eval before en passant");
        // exd6 e.p. removes the black pawn on d5 and lands on d6 (+30)
        let board = board.make_move(&find_move(&board, 36, 43, None));
        assert_eq!(BasicEval.evaluate(&board), 130, "eval after en passant");
    }

    #[test]
    fn test_eval_turn_independence_and_kingless() {
        // The eval ignores the side to move: same position, both turns
        for turn in ["w", "b"] {
            let fen = format!("4k3/8/8/3N4/4P3/8/8/4K3 {turn} - - 0 1");
            let board = Board::from_fen(&fen).unwrap();
            // N d5: 320 + 20, P e4: 100 + 20, kings cancel
            assert_eq!(BasicEval.evaluate(&board), 460, "eval mismatch for {fen}");
        }

        // Kingless positions score without a king; the king material
        // simply does not cancel
        let board = Board::from_fen("8/8/8/8/8/8/8/R6R w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 1000, "eval of two white rooks");
        let board = Board::from_fen("4k3/8/8/8/8/8/8/R7 w - - 0 1").unwrap();
        // The lone black king on e8 reads table index 60, which is 0 in
        // both king tables at any phase
        assert_eq!(BasicEval.evaluate(&board), -19_500, "eval with only a black king");
    }

    #[test]
    fn test_eval_quiet_middlegame() {
        // Ruy Lopez after 1. e4 e5 2. Nf3 Nc6 3. Bb5, black to move.
        // Hand-computed from the tables: the e-pawn and knight moves
        // cancel out symmetrically, and the bishop f1 -> b5 gains +15
        // (f1: -10, b5: +5)
        let board = Board::from_fen(
            "r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3",
        )
        .unwrap();
        assert_eq!(BasicEval.evaluate(&board), 15, "eval of the Ruy Lopez position");
    }

    #[test]
    fn test_eval_bishop_pair() {
        // Two white bishops on a1/h1 read -20 each and the kings
        // cancel (both read king table index 60 = 0 at any phase):
        // 2*330 - 40 + 40 pair bonus = 660
        let board = Board::from_fen("4k3/8/8/8/8/8/8/B3K2B w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 660, "bishop pair bonus for White");

        // The black mirror scores the negation
        let board = Board::from_fen("b3k2b/8/8/8/8/8/8/4K3 b - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), -660, "bishop pair bonus for Black");

        // A lone bishop earns no bonus: 330 - 20 = 310
        let board = Board::from_fen("4k3/8/8/8/8/8/8/B3K3 w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 310, "no bonus for a lone bishop");

        // Three bishops still get the flat bonus only once:
        // 3*330 - 40 + 40 = 990 (a1: -20, b1: -10, g1: -10)
        let board = Board::from_fen("4k3/8/8/8/8/8/8/BB2K1B1 w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 990, "flat bonus with three bishops");

        // White pair vs black lone bishop: 660 - 310 = 350
        let board = Board::from_fen("b3k3/8/8/8/8/8/8/B3K2B w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 350, "pair vs lone bishop");

        // Both sides hold a pair: the symmetric bonuses cancel exactly
        let board = Board::from_fen("b3k2b/8/8/8/8/8/8/B3K2B w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 0, "2v2 bishop pairs cancel");
    }

    #[test]
    fn test_eval_king_endgame_rewards_centralization() {
        // Bare kings (phase 0): the endgame table applies exactly, and
        // a centralized king must outscore a cornered one. K d4 reads
        // KING_TABLE_ENDGAME[35] = +10 against k e8's [60] = 0;
        // K a1 reads [56] = 0 against the same k e8
        let central = Board::from_fen("4k3/8/8/8/3K4/8/8/8 w - - 0 1").unwrap();
        let corner = Board::from_fen("4k3/8/8/8/8/8/8/K7 w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&central), 10, "centralized king endgame eval");
        assert_eq!(BasicEval.evaluate(&corner), 0, "cornered king endgame eval");
        assert!(
            BasicEval.evaluate(&central) > BasicEval.evaluate(&corner),
            "the endgame king table must reward centralization"
        );
    }

    #[test]
    fn test_eval_king_taper_endpoints() {
        // Full material (phase 6400 >= KING_TAPER_CAP): the middlegame
        // table applies exactly. Startpos with the white king and the
        // g1 knight swapped: K g1 reads KING_TABLE_MIDDLEGAME[62] = +30
        // (was 0 on e1) and N e1 reads KNIGHT_TABLE[60] = -30 (was
        // -40 on g1), everything else cancels -> +40
        let board = Board::from_fen(
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQNBKR w - - 0 1",
        )
        .unwrap();
        assert_eq!(
            BasicEval.evaluate(&board),
            40,
            "full phase must use the middlegame king table exactly"
        );
        // Phase 0 endpoint is pinned by test_eval_king_endgame_rewards_centralization
    }

    #[test]
    fn test_eval_king_taper_intermediate_phase() {
        // White K g1 vs black k e8 plus one mirrored rook pair (which
        // cancels exactly): phase = 2 * 500 = 1000, below
        // KING_TAPER_CAP (2400), so each king entry is
        // (MG * 1000 + EG * 1400) / 2400. K g1 reads index 62:
        // (30*1000 + 0*1400)/2400 = 12 (truncating 12.5); k e8 reads
        // index 60: 0 in both tables
        let board = Board::from_fen("r3k3/8/8/8/8/8/8/R5K1 w - - 0 1").unwrap();
        assert_eq!(
            BasicEval.evaluate(&board),
            12,
            "intermediate phase must interpolate both king tables"
        );
    }

    // Builds a bare-kings FEN with the white K on board square `white`
    // and the black k on `black` (a1 = 0). Ranks are emitted 8th first.
    fn kings_only_fen(white: usize, black: usize) -> String {
        let mut ranks = Vec::new();
        for rank_index in (0..8).rev() {
            let mut rank = String::new();
            let mut empty = 0;
            for file in 0..8 {
                let sq = rank_index * 8 + file;
                let piece = if sq == white {
                    Some('K')
                } else if sq == black {
                    Some('k')
                } else {
                    None
                };
                match piece {
                    Some(p) => {
                        if empty > 0 {
                            rank.push_str(&empty.to_string());
                            empty = 0;
                        }
                        rank.push(p);
                    }
                    None => empty += 1,
                }
            }
            if empty > 0 {
                rank.push_str(&empty.to_string());
            }
            ranks.push(rank);
        }
        format!("{} w - - 0 1", ranks.join("/"))
    }

    #[test]
    fn test_eval_king_endgame_table_full_pin() {
        // Freezes the entire endgame king table, both colors, at
        // phase 0 (bare kings). A white K on board square t^56 reads
        // table index t; a black k on board square t reads table
        // index t directly. The parked king (black on a8, white on
        // a1) reads index 56 = 0; on the one colliding square the
        // parked king moves to h8/h1 (index 63 = 0). Mutation testing
        // showed the previous tests let real table-content bugs
        // (zeroed center, wrong ring value, off-by-one rank) through.
        const EXPECTED_EG: [i32; 64] = [
              0,   0,   0,   0,   0,   0,   0,   0,
              0,   0,   0,   0,   0,   0,   0,   0,
              0,   0,   5,   5,   5,   5,   0,   0,
              0,   0,   5,  10,  10,   5,   0,   0,
              0,   0,   5,  10,  10,   5,   0,   0,
              0,   0,   5,   5,   5,   5,   0,   0,
              0,   0,   0,   0,   0,   0,   0,   0,
              0,   0,   0,   0,   0,   0,   0,   0,
        ];
        for (t, &expected) in EXPECTED_EG.iter().enumerate() {
            let white_sq = t ^ 56;
            let black_sq = if white_sq == 56 { 63 } else { 56 };
            let fen = kings_only_fen(white_sq, black_sq);
            let board = Board::from_fen(&fen).unwrap();
            assert_eq!(
                BasicEval.evaluate(&board),
                expected,
                "white king endgame pin failed at table index {t} ({fen})"
            );
        }
        for (t, &expected) in EXPECTED_EG.iter().enumerate() {
            let white_sq = if t == 0 { 7 } else { 0 };
            let fen = kings_only_fen(white_sq, t);
            let board = Board::from_fen(&fen).unwrap();
            assert_eq!(
                BasicEval.evaluate(&board),
                -expected,
                "black king endgame pin failed at table index {t} ({fen})"
            );
        }
    }

    #[test]
    fn test_eval_king_taper_endgame_term_at_intermediate_phase() {
        // A central king (nonzero endgame entry) at intermediate phase
        // exercises the endgame*(CAP - phase) term; a mutant dropping
        // that term passes the other tests but changes these scores.
        // All values verified against the release binary.
        let cases = [
            ("r3k3/8/8/8/3K4/8/8/R7 w - - 0 1", -10), // phase 1000, K d4
            ("r3k2r/8/8/8/3K4/8/8/R6R w - - 0 1", -31), // phase 2000, K d4
            ("7r/8/8/3k4/8/8/8/K6R w - - 0 1", 18),  // phase 1000, black k d5
        ];
        for (fen, expected) in cases {
            let board = Board::from_fen(fen).unwrap();
            assert_eq!(BasicEval.evaluate(&board), expected, "eval mismatch for {fen}");
        }
    }

    #[test]
    fn test_eval_king_taper_cap_boundary() {
        // Phase exactly KING_TAPER_CAP (Q + 3R = 2400): the middlegame
        // table applies exactly. Pins the cap value — a cap of 2401
        // would interpolate and score 2434 instead of 2435 (both
        // verified against the release binary).
        let board = Board::from_fen("4k3/8/8/8/8/8/3Q4/R1R1R1K1 w - - 0 1").unwrap();
        assert_eq!(BasicEval.evaluate(&board), 2435, "cap boundary eval");
    }

    // ---- E6-c endgame recognizers (KQKP / KBNK / fortress) ----

    // KQKP win bonus, in-box case. Hand-computed base of
    // `8/8/8/3Q4/8/4K3/p7/k7 w - - 0 1` (WK e3, WQ d5, BK a1, BP a2),
    // phase 900: K e3 reads index 44: (MG -20*900 + EG 5*1500)/2400
    // = -4; k a1 reads index 0: -11; Q d5 reads index 27: 905;
    // p a2 reads index 8: 150. Base = 901 - 139 = 762. K e3 is
    // |df|=4, |dr|=2 from the promotion square a1: inside the win
    // box, so the attacker (White) gets +KQKP_WIN_BONUS (50).
    // Oracle ground truth for this placement: attacker win.
    #[test]
    fn test_eval_kqkp_win_bonus_in_box() {
        let board = Board::from_fen("8/8/8/3Q4/8/4K3/p7/k7 w - - 0 1").unwrap();
        assert_eq!(
            kqkp_win_bonus_side(&board, &census(&board)),
            Some(Color::White),
            "attacking king inside the win box: bonus applies"
        );
        assert_eq!(
            BasicEval.evaluate(&board),
            762 + KQKP_WIN_BONUS,
            "base 762 plus the win bonus"
        );

        // h-file side of the box: K d3 is |df|=4, |dr|=2 from h1.
        // Hand-computed base of `8/8/8/8/3Q4/3K4/7p/7k w - - 0 1`
        // (WK d3, WQ d4, BK h1, BP h2): K d3 reads index 43:
        // (MG -20*900 + EG 5*1500)/2400 = -4; k h1 reads index 7: -11;
        // Q d4 reads index 35: 905; p h2 reads index 15: 150.
        // Base = 901 - 139 = 762, plus the bonus.
        let board = Board::from_fen("8/8/8/8/3Q4/3K4/7p/7k w - - 0 1").unwrap();
        assert_eq!(kqkp_win_bonus_side(&board, &census(&board)), Some(Color::White));
        assert_eq!(BasicEval.evaluate(&board), 762 + KQKP_WIN_BONUS);
    }

    // Outside the box there is no term: the eval keeps the full
    // material score. Hand-computed base of
    // `7K/8/8/8/2Q5/8/p7/k7 w - - 0 1` (WK h8, WQ c4, BK a1, BP a2):
    // K h8 reads index 7: -11; k a1: -11; Q c4 reads index 34: 905;
    // p a2: 150. Base = 894 - 139 = 755. K h8 is |df|=7 from a1:
    // outside the box. Oracle ground truth: this placement is a
    // true draw — and it keeps its full eval (no unsafe cap).
    #[test]
    fn test_eval_kqkp_no_bonus_outside_box() {
        let board = Board::from_fen("7K/8/8/8/2Q5/8/p7/k7 w - - 0 1").unwrap();
        assert_eq!(kqkp_win_bonus_side(&board, &census(&board)), None);
        assert_eq!(BasicEval.evaluate(&board), 755, "outside the box: base eval kept");

        // Wikipedia stalemate-line end position (oracle-verified
        // draw): Q b3, K h8 far. Hand-computed base: Q b3 reads
        // index 41: 905; rest as above -> 755, no bonus.
        let board = Board::from_fen("7K/8/8/8/8/1Q6/p7/k7 w - - 0 1").unwrap();
        assert_eq!(kqkp_win_bonus_side(&board, &census(&board)), None);
        assert_eq!(BasicEval.evaluate(&board), 755, "verified draw keeps full eval");
    }

    // The bonus is additive on the favored side only: mirror symmetry
    // and turn independence hold, and the sign never flips.
    #[test]
    fn test_eval_kqkp_bonus_mirror_turn_and_sign() {
        let fen = "8/8/8/3Q4/8/4K3/p7/k7 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        let mirrored = Board::from_fen(&mirror_fen(fen)).unwrap();
        let score = BasicEval.evaluate(&board);
        assert_eq!(score, 762 + KQKP_WIN_BONUS);
        assert_eq!(
            BasicEval.evaluate(&mirrored),
            -score,
            "color mirror must negate the bonused eval"
        );
        assert!(score > 0, "White attacker: score stays positive");
        let other_turn = fen.replacen(" w ", " b ", 1);
        let board_b = Board::from_fen(&other_turn).unwrap();
        assert_eq!(
            BasicEval.evaluate(&board),
            BasicEval.evaluate(&board_b),
            "turn independence"
        );
        // Black-attacker mirror stays negative
        assert!(BasicEval.evaluate(&mirrored) < 0, "Black attacker: score stays negative");
    }

    // A genuine win is never hidden: the in-box position
    // `8/8/8/8/8/1K6/p2Q4/k7 w - - 0 1` (WK b3 in the box, WQ d2,
    // BK a1, BP a2) is mate in one (Qxa2#), and the search must find
    // it. Hand-computed base: K b3 reads index 41: (MG -20*900)/2400
    // = -7; k a1: -11; Q d2 reads index 51: 900; p a2: 150.
    // Base = 893 - 139 = 754, plus the bonus (b3 is |df|=1, |dr|=2
    // from a1: inside the box).
    #[test]
    fn test_eval_kqkp_genuine_win_not_hidden() {
        let board = Board::from_fen("8/8/8/8/8/1K6/p2Q4/k7 w - - 0 1").unwrap();
        assert_eq!(kqkp_win_bonus_side(&board, &census(&board)), Some(Color::White));
        assert_eq!(
            BasicEval.evaluate(&board),
            754 + KQKP_WIN_BONUS,
            "base 754 plus the win bonus"
        );
        let result = search(&board, &BasicEval, 2, None, None);
        assert_eq!(
            result.best_move,
            Some(find_move(&board, 11, 8, None)), // d2a2
            "search must find Qxa2#"
        );
        assert_eq!(result.score, MATE_SCORE - 1, "mate lands at ply 1");
    }

    // Signature and file gates: center/knight pawn files and pawns
    // not on the 7th rank get no term. Hand-computed bases:
    // `7K/8/8/Q7/8/8/3p4/3k4 w - - 0 1` (center pawn d2): K h8: -11;
    // k d1 reads index 3: (MG -50*900)/2400 = -18; Q a5 reads index
    // 24: 895; p d2 reads index 11: 150. Base = 884 - 132 = 752.
    // `7K/8/8/Q7/8/8/1p6/1k6 w - - 0 1` (knight pawn b2): k b1 reads
    // index 1: (MG -40*900)/2400 = -15; rest as above but p b2 reads
    // index 9: 150. Base = 884 - 135 = 749.
    // `7K/8/8/8/2Q5/p7/8/k7 w - - 0 1` (pawn a3, not 7th): Q c4: 905;
    // p a3 reads index 16: 110; kings -11 each. Base = 894 - 99 = 795.
    #[test]
    fn test_eval_kqkp_bonus_gates() {
        let board = Board::from_fen("7K/8/8/Q7/8/8/3p4/3k4 w - - 0 1").unwrap();
        assert_eq!(kqkp_win_bonus_side(&board, &census(&board)), None, "center pawn file");
        assert_eq!(BasicEval.evaluate(&board), 752);

        let board = Board::from_fen("7K/8/8/Q7/8/8/1p6/1k6 w - - 0 1").unwrap();
        assert_eq!(kqkp_win_bonus_side(&board, &census(&board)), None, "knight pawn file");
        assert_eq!(BasicEval.evaluate(&board), 749);

        let board = Board::from_fen("7K/8/8/8/2Q5/p7/8/k7 w - - 0 1").unwrap();
        assert_eq!(kqkp_win_bonus_side(&board, &census(&board)), None, "pawn not on 7th");
        assert_eq!(BasicEval.evaluate(&board), 795);

        // Five pieces (extra white pawn): no term.
        let board = Board::from_fen("7K/8/8/8/2Q5/4P3/p7/k7 w - - 0 1").unwrap();
        assert_eq!(kqkp_win_bonus_side(&board, &census(&board)), None, "five pieces");
    }

    // Exhaustive pin of the published KBNK corner-distance table
    // (chessprogramming.org "KBNK Endgame", Gerd Isenberg): Manhattan
    // distance of the lone king to the closest corner of the bishop's
    // square color. Tables are written rank 8 first, as published;
    // light-squared bishop zeros at a8/h1, dark-squared at a1/h8.
    #[test]
    fn test_kbnk_distance_table_full_pin() {
        const LIGHT: [i32; 64] = [
            0, 1, 2, 3, 4, 5, 6, 7, 1, 2, 3, 4, 5, 6, 7, 6, 2, 3, 4, 5, 6, 7, 6, 5, 3, 4, 5, 6, 7, 6,
            5, 4, 4, 5, 6, 7, 6, 5, 4, 3, 5, 6, 7, 6, 5, 4, 3, 2, 6, 7, 6, 5, 4, 3, 2, 1, 7, 6, 5, 4,
            3, 2, 1, 0,
        ];
        const DARK: [i32; 64] = [
            7, 6, 5, 4, 3, 2, 1, 0, 6, 7, 6, 5, 4, 3, 2, 1, 5, 6, 7, 6, 5, 4, 3, 2, 4, 5, 6, 7, 6, 5,
            4, 3, 3, 4, 5, 6, 7, 6, 5, 4, 2, 3, 4, 5, 6, 7, 6, 5, 1, 2, 3, 4, 5, 6, 7, 6, 0, 1, 2, 3,
            4, 5, 6, 7,
        ];
        for bishop_sq in 0..64 {
            // a1 (file 0 + rank 0 = 0, even) is a dark square
            let dark = (bishop_sq % 8 + bishop_sq / 8) % 2 == 0;
            let table = if dark { &DARK } else { &LIGHT };
            for king_sq in 0..64 {
                // Published tables are rank 8 first; board squares are
                // rank 1 first (a1 = 0)
                let row = 7 - king_sq / 8;
                let expected = table[(row * 8 + king_sq % 8) as usize];
                assert_eq!(
                    kbnk_distance(bishop_sq, king_sq),
                    expected,
                    "corner distance mismatch: bishop {bishop_sq} king {king_sq}"
                );
            }
        }
    }

    // KBNK eval-level pins. Hand-computed base of
    // `7k/8/8/3N4/3K4/1B6/8/8 w - - 0 1` (WK d4, WN d5, WB b3, BK h8),
    // phase 650 (N+B): K d4 reads index 35:
    // (MG -40*650 + EG 10*1750)/2400 = -3; k h8 reads index 63:
    // (MG 20*650)/2400 = 5; N d5 reads index 27: 320 + 20 = 340;
    // B b3 reads index 41: 330 + 10 = 340. Total 677 - 5 = 672.
    // Bishop b3 is light-squared (file 1 + rank 2 = 3, odd); k h8 is
    // Manhattan 7 from both light corners (a8, h1): distance 7, the
    // maximum, so the scale is (8-7)/8 = 1/8 and 672/8 = 84.
    #[test]
    fn test_eval_kbnk_scale_and_gradient() {
        let board = Board::from_fen("7k/8/8/3N4/3K4/1B6/8/8 w - - 0 1").unwrap();
        assert_eq!(
            kbnk_corner_distance(&board, &census(&board)),
            Some((Color::White, 7)),
            "light bishop, king in the wrong (dark) corner: distance 7"
        );
        assert_eq!(BasicEval.evaluate(&board), 84, "672 scaled by 1/8");

        // Same material, king in the CORRECT corner (a8, distance 0):
        // scale 8/8 = 1, full eval. Hand-computed base: k a8 reads
        // index 56: (MG 20*650)/2400 = 5, so the total is again 672.
        let board = Board::from_fen("k7/8/8/3N4/3K4/1B6/8/8 w - - 0 1").unwrap();
        assert_eq!(kbnk_corner_distance(&board, &census(&board)), Some((Color::White, 0)));
        assert_eq!(BasicEval.evaluate(&board), 672, "correct corner: unscaled");
        // The gradient must prefer the correct corner
        let wrong = BasicEval::evaluate(&BasicEval, &Board::from_fen("7k/8/8/3N4/3K4/1B6/8/8 w - - 0 1").unwrap());
        let right = BasicEval::evaluate(&BasicEval, &Board::from_fen("k7/8/8/3N4/3K4/1B6/8/8 w - - 0 1").unwrap());
        assert!(right > wrong, "eval must prefer driving the king to the correct corner");
    }

    // WIN-FLIP COUNTEREXAMPLE: KBNK with the defending king at maximum
    // distance in the WRONG corner must still evaluate as a clear win
    // for the attacker — the scale never reaches zero. Hand-computed
    // base of `8/8/8/3N4/3K4/1B6/8/k7 w - - 0 1` (BK a1): k a1 reads
    // index 0: (MG -30*650)/2400 = -8; the rest as above:
    // total 677 + 8 = 685; scaled 685/8 = 85 (truncating).
    #[test]
    fn test_eval_kbnk_wrong_corner_still_winning() {
        let board = Board::from_fen("8/8/8/3N4/3K4/1B6/8/k7 w - - 0 1").unwrap();
        assert_eq!(kbnk_corner_distance(&board, &census(&board)), Some((Color::White, 7)));
        let score = BasicEval.evaluate(&board);
        assert_eq!(score, 85, "685 scaled by 1/8, truncating");
        assert!(score > 0, "a KBNK win must never be zeroed or flipped");
    }

    // Signature gates: KBNK plus a pawn, and KB vs K without the
    // knight, must not be scaled. Hand-computed base of
    // `7k/8/8/8/3K4/1B6/8/8 w - - 0 1` (KB vs K, phase 330):
    // K d4 reads index 35: (MG -40*330 + EG 10*2070)/2400 = 3;
    // k h8 reads index 63: (MG 20*330)/2400 = 2; B b3: 340.
    // Total 343 - 2 = 341.
    #[test]
    fn test_eval_kbnk_signature_gates() {
        let board = Board::from_fen("7k/8/8/8/3K4/1B6/8/8 w - - 0 1").unwrap();
        assert_eq!(kbnk_corner_distance(&board, &census(&board)), None, "KB vs K");
        assert_eq!(BasicEval.evaluate(&board), 341, "KB vs K is not scaled");

        // KBNK plus a white pawn (5 pieces). Hand-computed base of
        // `7k/8/8/3N4/3K4/1B6/4P3/8 w - - 0 1` (phase 650):
        // K d4: -3; k h8: 5; N d5: 340; B b3: 340;
        // P e2 reads index 52 (row 6, col 4 = -20): 100 - 20 = 80.
        // Total 757 - 5 = 752.
        let board = Board::from_fen("7k/8/8/3N4/3K4/1B6/4P3/8 w - - 0 1").unwrap();
        assert_eq!(kbnk_corner_distance(&board, &census(&board)), None, "KBNK + pawn");
        assert_eq!(BasicEval.evaluate(&board), 752, "KBNK + pawn is not scaled");
    }

    // Fortress/blockage: the published ram-fence sample
    // (chessprogramming.org "Blockage Detection",
    // `4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w - -`) is a draw although
    // White is two pawns up. Hand-computed base (phase 0, endgame
    // king table exactly): K d2 reads index 51: 0; k e8 reads
    // index 60: 0; white pawns e6/d5/f5/b4/h4/f3 read indices
    // 20/27/29/33/39/45: 130+125+110+100+100+90 = 655; black pawns
    // d6/f6/b5/h5 read indices 43/45/33/39: 100+90+100+100 = 390.
    // Total 655 - 390 = 265, capped to 0 by the recognizer.
    #[test]
    fn test_eval_fortress_published_sample_capped() {
        let fen = "4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w - - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert!(ram_fence_blocked(&board, Color::White), "published sample must block");
        assert_eq!(
            fortress_blocked_side(&board, &census(&board)),
            Some(Color::White),
            "White is two pawns up and blocked"
        );
        assert_eq!(BasicEval.evaluate(&board), 0, "blocked advantage capped from 265");

        // Color mirror: Black is the advantaged, blocked side
        let mirrored = Board::from_fen(&mirror_fen(fen)).unwrap();
        assert!(ram_fence_blocked(&mirrored, Color::Black), "mirror must block for Black");
        assert_eq!(
            fortress_blocked_side(&mirrored, &census(&mirrored)),
            Some(Color::Black)
        );
        assert_eq!(BasicEval.evaluate(&mirrored), 0, "mirrored sample capped");
    }

    // WIN-FLIP COUNTEREXAMPLE: the same idea with a gap in the fence
    // (e-file open) must NOT be capped — the flood breaks through.
    // Hand-computed base of `7k/8/8/ppp5/PPPP4/8/8/K7 w - - 0 1`
    // (WK a1, BK h8, white pawns a4-d4, black pawns a5-c5), phase 0:
    // kings read 0; white pawns a4/b4/c4/d4 read indices 32/33/34/35:
    // 100+100+100+120 = 420; black pawns a5/b5/c5 read 32/33/34:
    // 100+100+100 = 300. Total 420 - 300 = 120.
    #[test]
    fn test_eval_fortress_gap_not_capped() {
        let board = Board::from_fen("7k/8/8/ppp5/PPPP4/8/8/K7 w - - 0 1").unwrap();
        assert!(!ram_fence_blocked(&board, Color::White), "open e-file: flood breaks through");
        assert_eq!(fortress_blocked_side(&board, &census(&board)), None);
        assert_eq!(BasicEval.evaluate(&board), 120, "penetrable fence: eval stays full");
    }

    // Mutation-check target for the published "at least three rams"
    // precondition: this position has a complete fence built from a
    // single ram plus defender pawn attacks, so removing the >= 3 rams
    // check makes the recognizer fire here and this test fail.
    // Black is a pawn up (8 vs 7) and is the advancing side.
    #[test]
    fn test_eval_fortress_requires_three_rams() {
        let board = Board::from_fen("7k/pppppp2/8/p6p/PPPPPPP1/8/8/K7 w - - 0 1").unwrap();
        assert!(
            !ram_fence_blocked(&board, Color::Black),
            "only one ram: the published >= 3 precondition must block the claim"
        );
        assert_eq!(fortress_blocked_side(&board, &census(&board)), None);
    }

    // Gate: the recognizer only fires in pure pawn endgames.
    #[test]
    fn test_eval_fortress_pawn_endgame_gate() {
        let board =
            Board::from_fen("4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/R7 w - - 0 1").unwrap();
        assert_eq!(
            fortress_blocked_side(&board, &census(&board)),
            None,
            "a rook on the board disables the recognizer"
        );
        // Equal pawn counts: no advantage to scale
        let board = Board::from_fen("7k/8/8/pppppppp/PPPPPPPP/8/8/K7 w - - 0 1").unwrap();
        assert_eq!(fortress_blocked_side(&board, &census(&board)), None, "equal pawns");
    }

    // Direct pins of the three advantage-helper contracts — the
    // structural win-flip guards. Each helper must (a) leave scores
    // that favor the OTHER side untouched, (b) never flip the sign of
    // the score, and (c) be exactly odd-symmetric under color mirror
    // (add_advantage(s, White, b) == -add_advantage(-s, Black, b),
    // same for cap/scale), which is what keeps the eval
    // mirror-symmetric.
    #[test]
    fn test_eval_recognizer_helper_contracts() {
        // add_advantage: bonus only onto an already-favored side.
        assert_eq!(add_advantage(100, Color::White, 50), 150);
        assert_eq!(add_advantage(-100, Color::Black, 50), -150);
        assert_eq!(add_advantage(-100, Color::White, 50), -100, "score favors Black: untouched");
        assert_eq!(add_advantage(100, Color::Black, 50), 100, "score favors White: untouched");
        assert_eq!(add_advantage(0, Color::White, 50), 0, "zero score: untouched (no sign flip)");
        assert_eq!(add_advantage(0, Color::Black, 50), 0, "zero score: untouched (no sign flip)");
        for s in [-300, -1, 0, 1, 300] {
            assert_eq!(
                add_advantage(s, Color::White, 50),
                -add_advantage(-s, Color::Black, 50),
                "add_advantage must be odd-symmetric"
            );
        }

        // cap_advantage: reduces one side's advantage to the cap,
        // never increases |score|, never touches the other side.
        assert_eq!(cap_advantage(265, Color::White, 0), 0);
        assert_eq!(cap_advantage(-265, Color::Black, 0), 0);
        assert_eq!(cap_advantage(-265, Color::White, 0), -265, "favors Black: untouched");
        assert_eq!(cap_advantage(265, Color::Black, 0), 265, "favors White: untouched");
        assert_eq!(cap_advantage(100, Color::White, 100), 100, "already at cap: unchanged");
        assert_eq!(cap_advantage(-50, Color::Black, 100), -50, "within cap: unchanged");
        for s in [-300, -1, 0, 1, 300] {
            assert_eq!(
                cap_advantage(s, Color::White, 120),
                -cap_advantage(-s, Color::Black, 120),
                "cap_advantage must be odd-symmetric"
            );
        }

        // scale_advantage: shrinks the favored side's advantage by the
        // corner-distance factor, never to zero (d <= 7 < base), never
        // touching the other side's favor.
        assert_eq!(scale_advantage(672, Color::White, 0), 672, "at the correct corner: full");
        assert_eq!(scale_advantage(672, Color::White, 7), 84, "farthest corner: 672/8");
        assert_eq!(scale_advantage(-672, Color::Black, 7), -84);
        assert_eq!(scale_advantage(-672, Color::White, 7), -672, "favors Black: untouched");
        assert_eq!(scale_advantage(672, Color::Black, 7), 672, "favors White: untouched");
        assert!(scale_advantage(672, Color::White, 7) > 0, "never reaches zero");
        for s in [-300, -1, 1, 300] {
            for d in 0..8 {
                assert_eq!(
                    scale_advantage(s, Color::White, d),
                    -scale_advantage(-s, Color::Black, d),
                    "scale_advantage must be odd-symmetric"
                );
            }
        }
    }

    // Mirror symmetry and turn independence of every recognizer.
    #[test]
    fn test_eval_recognizers_mirror_symmetry_and_turn_independence() {
        let fens = [
            "7K/8/8/8/2Q5/8/p7/k7 w - - 0 1",             // KQKP outside box (no term)
            "8/8/8/3Q4/8/4K3/p7/k7 w - - 0 1",             // KQKP inside win box (bonus)
            "8/8/8/8/8/1K6/p2Q4/k7 w - - 0 1",             // KQKP in box, mate in 1
            "7k/8/8/3N4/3K4/1B6/8/8 w - - 0 1",            // KBNK wrong corner
            "k7/8/8/3N4/3K4/1B6/8/8 w - - 0 1",            // KBNK correct corner
            "4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w - - 0 1", // fortress sample
            "7k/8/8/ppp5/PPPP4/8/8/K7 w - - 0 1",          // fortress gap
        ];
        for fen in fens {
            let board = Board::from_fen(fen).unwrap();
            let mirrored = Board::from_fen(&mirror_fen(fen)).unwrap();
            assert_eq!(
                BasicEval.evaluate(&board),
                -BasicEval.evaluate(&mirrored),
                "recognizer mirror symmetry failed for {fen}"
            );
            // Turn independence: the eval ignores the side to move
            let other_turn = fen.replacen(" w ", " b ", 1);
            let board_b = Board::from_fen(&other_turn).unwrap();
            assert_eq!(
                BasicEval.evaluate(&board),
                BasicEval.evaluate(&board_b),
                "recognizer turn independence failed for {fen}"
            );
        }
    }

    // ---- Search ----

    #[test]
    fn test_search_mate_in_one() {
        // Back-rank mate: Ra8 is the only mate in one (verified with
        // python-chess), and the search must find it at depth 1
        let board = Board::from_fen("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1").unwrap();
        let result = search(&board, &BasicEval, 3, None, None);
        assert_eq!(
            result.best_move,
            Some(find_move(&board, 0, 56, None)), // a1a8
            "search must find the mate in one"
        );
        assert_eq!(result.score, MATE_SCORE - 1, "the mate lands at ply 1");
        assert_eq!(result.depth, 1, "a forced mate stops iterative deepening");
    }

    #[test]
    fn test_search_mate_in_two() {
        // K+R mate in two: 1. Kb6! is the only first move that forces
        // mate (verified with a python-chess mate solver), then
        // 1... Kb8 2. Rh8#
        let board = Board::from_fen("k7/8/8/2K5/8/8/8/7R w - - 0 1").unwrap();
        let result = search(&board, &BasicEval, 4, None, None);
        assert_eq!(
            result.best_move,
            Some(find_move(&board, 34, 41, None)), // c5b6
            "search must find the unique mate-in-two first move"
        );
        assert_eq!(result.score, MATE_SCORE - 3, "the mate lands at ply 3");
        assert_eq!(result.depth, 3, "the mate is found at depth 3");
    }

    #[test]
    fn test_search_wins_hanging_queen() {
        // The black queen on d5 is en prise to the e4 pawn and has no
        // recapture (verified with python-chess)
        let board = Board::from_fen("4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1").unwrap();
        let result = search(&board, &BasicEval, 2, None, None);
        assert_eq!(
            result.best_move,
            Some(find_move(&board, 28, 35, None)), // e4d5
            "search must win the hanging queen"
        );
        // White was down a queen (about -800); winning it with the
        // pawn flips the eval to about +100 (pawn vs bare king)
        assert!(result.score > 0, "winning the queen must flip the eval positive");
        assert!(result.score < 500, "only a pawn is won, not a queen");
    }

    #[test]
    fn test_search_quiescence_avoids_poisoned_capture() {
        // Qxd5 wins a pawn but Rxd5 recaptures the queen (verified
        // with python-chess; it is the only root capture). Without
        // quiescence a depth-1 search would grab the pawn; with it,
        // the engine must avoid the capture.
        let board = Board::from_fen("3rk3/8/8/3p4/8/8/8/3QK3 w - - 0 1").unwrap();
        let poisoned = find_move(&board, 3, 35, None); // d1d5
        let result = search(&board, &BasicEval, 1, None, None);
        assert!(result.best_move.is_some(), "a legal move must be found");
        assert_ne!(
            result.best_move,
            Some(poisoned),
            "Qxd5?? loses the queen to Rxd5"
        );
        // White is still better (queen vs rook + pawn), but must not
        // have won any material
        assert!(result.score > 0, "white is better in this position");
        assert!(result.score < 500, "no material should be won");
    }

    #[test]
    fn test_search_terminal_positions() {
        // Stalemate: no legal moves, not in check (verified with
        // python-chess)
        let board = Board::from_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1").unwrap();
        let result = search(&board, &BasicEval, 3, None, None);
        assert_eq!(result.best_move, None, "stalemate has no best move");
        assert_eq!(result.score, 0, "stalemate scores 0");
        assert_eq!(result.depth, 0, "no depth completes on a terminal position");
        assert_eq!(result.nodes, 0, "no search node is entered");

        // Checkmate: no legal moves, in check
        let board = Board::from_fen("R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1").unwrap();
        let result = search(&board, &BasicEval, 3, None, None);
        assert_eq!(result.best_move, None, "checkmate has no best move");
        assert_eq!(result.depth, 0, "no depth completes on a terminal position");
        assert_eq!(result.nodes, 0, "no search node is entered");
    }

    #[test]
    fn test_search_score_perspective() {
        // White is up a rook: the score is positive when White is to
        // move and negative when Black is (side-to-move perspective)
        let white = Board::from_fen("4k3/8/8/8/8/8/8/R3K3 w - - 0 1").unwrap();
        let result = search(&white, &BasicEval, 1, None, None);
        assert!(result.score > 0, "white to move must score positive");

        let black = Board::from_fen("4k3/8/8/8/8/8/8/R3K3 b - - 0 1").unwrap();
        let result = search(&black, &BasicEval, 1, None, None);
        assert!(result.score < 0, "black to move must score negative");
    }

    #[test]
    fn test_search_iterative_deepening() {
        let board =
            Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        let result = search(&board, &BasicEval, 3, None, None);
        assert_eq!(result.depth, 3, "all depths must complete without a time limit");
        assert!(result.best_move.is_some(), "a legal move must be found");
        assert!(result.nodes > 0, "nodes must be counted");
        assert_eq!(result.score, 50, "startpos depth 3: the Nc3 piece-square gain");
    }

    #[test]
    fn test_search_time_limit() {
        // Kiwipete at an unreachable depth with a small time limit:
        // the search must stop early instead of running to max_depth
        let board = Board::from_fen(
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        )
        .unwrap();
        let start = Instant::now();
        let result = search(&board, &BasicEval, 64, Some(Duration::from_millis(500)), None);
        let elapsed = start.elapsed();
        assert!(
            elapsed < Duration::from_secs(10),
            "search must respect the time limit"
        );
        assert!(result.depth < 64, "the time limit must stop the search early");
        assert!(result.best_move.is_some(), "depth 1 must complete");
        assert!(result.nodes > 0, "nodes must be counted");
    }

    #[test]
    fn test_search_stalemate_at_horizon_is_a_draw() {
        // White is down material, but 1. Kf7! stalemates Black: no
        // legal move, not in check (verified with python-chess; it is
        // the only terminal root move). Depth 1 exercises the
        // quiescence terminal branch, depth 2 the negamax one.
        let board = Board::from_fen("7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1").unwrap();
        for depth in [1, 2] {
            let result = search(&board, &BasicEval, depth, None, None);
            assert_eq!(
                result.best_move,
                Some(find_move(&board, 44, 53, None)), // e6f7 Kf7!
                "Kf7! draws by stalemate, depth {depth}"
            );
            assert_eq!(result.score, 0, "horizon stalemate must score 0, depth {depth}");
        }
    }

    #[test]
    fn test_search_quiescence_searches_quiet_evasions_when_in_check() {
        // 1. Nf6+! forks king and queen: Black is in check and all
        // four evasions are quiet king moves, after which Nxh7 wins
        // the queen (verified with python-chess). Standing pat while
        // in check would miss this entirely. Depth 1 isolates the
        // quiescence in-check branch.
        let board = Board::from_fen("6k1/7q/8/3N4/8/8/8/K7 w - - 0 1").unwrap();
        let result = search(&board, &BasicEval, 1, None, None);
        assert_eq!(
            result.best_move,
            Some(find_move(&board, 35, 45, None)), // d5f6 Nf6+
            "Nf6+ wins the queen"
        );
        // Black's best evasions (Kh8, Kg7) allow Kxh7 recapturing the
        // knight, so the line nets a queen-for-knight trade: score 0.
        // Standing pat while in check would score this about -560 and
        // pick a different move.
        assert_eq!(result.score, 0, "the queen is traded for the knight after Kh8/Kg7");
    }

    #[test]
    fn test_search_time_stop_keeps_last_completed_depth() {
        // Duration::ZERO makes the deadline already expired, so the
        // stop fires at the first clock check — pure node count, no
        // wall clock. The result must equal a fresh search at the
        // completed depth, not a partial deeper iteration.
        let board = Board::from_fen("7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1").unwrap();
        let limited = search(&board, &BasicEval, 64, Some(Duration::ZERO), None);
        assert!(
            limited.depth >= 1,
            "depth 1 must complete before the first clock check"
        );
        assert!(limited.depth < 64, "the stop must fire before max_depth");
        let full = search(&board, &BasicEval, limited.depth, None, None);
        assert_eq!(
            limited.best_move, full.best_move,
            "a stopped search keeps the completed depth's move"
        );
        assert_eq!(
            limited.score, full.score,
            "a stopped search keeps the completed depth's score"
        );
    }

    #[test]
    fn test_search_pruning_and_ordering_reduce_nodes() {
        // Measured at depth 3 with the current eval and ordering:
        // about 112 nodes with alpha-beta + MVV-LVA, about 1092 with
        // ordering disabled, about 3164 with pruning disabled
        // (full-window minimax). The bound sits between; re-measure
        // if the eval or ordering change.
        let board = Board::from_fen("4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1").unwrap();
        let result = search(&board, &BasicEval, 3, None, None);
        assert_eq!(
            result.best_move,
            Some(find_move(&board, 28, 35, None)), // e4d5
            "search must win the hanging queen"
        );
        assert!(
            result.nodes < 1000,
            "alpha-beta + MVV-LVA must prune; got {} nodes",
            result.nodes
        );
    }

    // ---- UCI ----

    #[test]
    fn test_uci_parse_move() {
        let board =
            Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        assert_eq!(
            uci::parse_move(&board, "e2e4"),
            Some(find_move(&board, 12, 28, None)),
            "e2e4 from the startpos"
        );
        assert_eq!(uci::parse_move(&board, "e2e5"), None, "illegal move rejected");
        assert_eq!(uci::parse_move(&board, "e2"), None, "too short");
        assert_eq!(uci::parse_move(&board, "e2e4x"), None, "trailing characters");
        assert_eq!(uci::parse_move(&board, "i9e4"), None, "bad squares");
        assert_eq!(uci::parse_move(&board, "e2e4q"), None, "suffix on a non-promotion");
        assert_eq!(uci::parse_move(&board, "e2e4qq"), None, "double suffix");
        assert_eq!(uci::parse_move(&board, "E2E4"), None, "uppercase rejected");

        // A pseudo-legal but illegal move (pinned rook) must be
        // rejected: parse_move matches against legal moves only
        let board = Board::from_fen("k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1").unwrap();
        assert_eq!(
            uci::parse_move(&board, "e2a2"),
            None,
            "pinned rook cannot leave the e-file"
        );
        assert!(
            uci::parse_move(&board, "e2e8").is_some(),
            "capturing the pinning rook is legal"
        );

        // Promotions need a suffix
        let board = Board::from_fen("8/2P5/8/8/8/8/8/k6K w - - 0 1").unwrap();
        assert_eq!(
            uci::parse_move(&board, "c7c8q"),
            Some(find_move(&board, 50, 58, Some(Kind::Queen))),
            "c7c8q"
        );
        assert_eq!(
            uci::parse_move(&board, "c7c8"),
            None,
            "promotion needs a suffix"
        );
    }

    #[test]
    fn test_uci_move_round_trip() {
        // Every legal move survives a format -> parse round trip
        for fen in [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "8/2P5/8/8/8/8/8/k6K w - - 0 1",
            "K6k/8/8/8/8/8/2p5/8 b - - 0 1",
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "8/8/8/3pP3/8/8/8/K6k w - d6 0 1",
        ] {
            let board = Board::from_fen(fen).unwrap();
            for m in board.generate_legal_moves() {
                let text = uci::move_to_uci(&m).expect("every generated move is formattable");
                assert_eq!(uci::parse_move(&board, &text), Some(m), "round trip {text}");
            }
        }
    }

    #[test]
    fn test_uci_format_score() {
        assert_eq!(uci::format_score(50), "cp 50");
        assert_eq!(uci::format_score(-320), "cp -320");
        assert_eq!(uci::format_score(0), "cp 0");
        assert_eq!(uci::format_score(MATE_SCORE - 1), "mate 1");
        assert_eq!(uci::format_score(MATE_SCORE - 3), "mate 2");
        assert_eq!(uci::format_score(-(MATE_SCORE - 2)), "mate -1");
        // The mate threshold is exclusive: exactly half is still cp
        assert_eq!(uci::format_score(MATE_SCORE / 2), "cp 500000");
        assert_eq!(uci::format_score(MATE_SCORE / 2 + 1), "mate 250000");
        assert_eq!(uci::format_score(-MATE_SCORE / 2), "cp -500000");
        assert_eq!(uci::format_score(-MATE_SCORE / 2 - 1), "mate -250000");
        // Mate scores encode the ply distance, converted to moves
        assert_eq!(uci::format_score(MATE_SCORE - 5), "mate 3");
        assert_eq!(uci::format_score(-(MATE_SCORE - 4)), "mate -2");
    }

    #[test]
    fn test_uci_parse_go() {
        // Explicit depth and movetime
        let params = uci::parse_go("go depth 5", Color::White).unwrap();
        assert_eq!(params.max_depth, 5, "go depth 5");
        assert_eq!(params.time_limit, None, "go depth has no time limit");

        let params = uci::parse_go("go movetime 1000", Color::White).unwrap();
        assert_eq!(
            params.time_limit,
            Some(Duration::from_millis(1000)),
            "go movetime 1000"
        );

        let params = uci::parse_go("go depth 5 movetime 250", Color::White).unwrap();
        assert_eq!(
            (params.max_depth, params.time_limit),
            (5, Some(Duration::from_millis(250))),
            "depth and movetime combine"
        );

        // Bare go / infinite: unlimited until stop
        let params = uci::parse_go("go", Color::White).unwrap();
        assert_eq!(
            (params.max_depth, params.time_limit),
            (64, None),
            "bare go is unlimited"
        );
        let params = uci::parse_go("go infinite", Color::Black).unwrap();
        assert_eq!(
            (params.max_depth, params.time_limit),
            (64, None),
            "go infinite is unlimited"
        );
        // infinite wins even when clocks are present
        let params =
            uci::parse_go("go infinite wtime 300000 btime 300000", Color::White).unwrap();
        assert_eq!(params.time_limit, None, "infinite ignores clocks");

        // Clock parameters: a twentieth of the side to move's time
        let params =
            uci::parse_go("go wtime 300000 btime 300000 winc 0 binc 0", Color::White).unwrap();
        assert_eq!(
            params.time_limit,
            Some(Duration::from_millis(15000)),
            "white clock / 20"
        );
        let params = uci::parse_go("go wtime 300000 btime 60000", Color::Black).unwrap();
        assert_eq!(
            params.time_limit,
            Some(Duration::from_millis(3000)),
            "black clock / 20"
        );
        // The side's own clock missing: fail-safe bound
        let params = uci::parse_go("go wtime 300000", Color::Black).unwrap();
        assert_eq!(
            params.time_limit,
            Some(Duration::from_millis(100)),
            "missing clock falls back to the fail-safe"
        );

        // UCI bounds combine: depth and clock stop at whichever first
        let params =
            uci::parse_go("go depth 5 wtime 300000 btime 300000", Color::White).unwrap();
        assert_eq!(
            (params.max_depth, params.time_limit),
            (5, Some(Duration::from_millis(15000))),
            "depth and clock combine"
        );
        // An explicit depth alone bounds the search: no fail-safe
        let params = uci::parse_go("go depth 5 nodes 100", Color::White).unwrap();
        assert_eq!(
            (params.max_depth, params.time_limit),
            (5, None),
            "depth alone needs no fail-safe"
        );
        // Flag-like keywords do not eat the following keyword
        let params =
            uci::parse_go("go ponder wtime 300000 btime 300000", Color::White).unwrap();
        assert_eq!(
            params.time_limit,
            Some(Duration::from_millis(15000)),
            "ponder does not consume wtime"
        );
        // Absurd values are clamped so the deadline cannot overflow
        let params = uci::parse_go("go movetime 99999999999", Color::White).unwrap();
        assert_eq!(
            params.time_limit,
            Some(Duration::from_millis(3_600_000)),
            "movetime clamped to one hour"
        );

        // Only unsupported parameters: fail-safe bounded search
        let params = uci::parse_go("go nodes 8000", Color::White).unwrap();
        assert_eq!(
            params.time_limit,
            Some(Duration::from_millis(100)),
            "unsupported parameters get a fail-safe bound"
        );

        // Malformed values reject the whole command
        assert!(uci::parse_go("go depth abc", Color::White).is_none(), "bad number");
        assert!(uci::parse_go("go depth", Color::White).is_none(), "missing value");
        assert!(
            uci::parse_go("go depth 4294967296", Color::White).is_none(),
            "u32 overflow"
        );
    }

    #[test]
    fn test_uci_position_command() {
        let mut board = Board::from_fen("8/8/8/8/8/8/8/K6k w - - 0 1").unwrap();

        uci::handle_position("position startpos", &mut board);
        assert_eq!(
            board.to_fen(),
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "position startpos"
        );

        uci::handle_position("position startpos moves e2e4 e7e5", &mut board);
        assert_eq!(
            board.to_fen(),
            "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2",
            "position startpos moves e2e4 e7e5"
        );

        uci::handle_position("position fen r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", &mut board);
        assert_eq!(
            board.to_fen(),
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "position fen"
        );

        // Invalid input leaves the board unchanged
        uci::handle_position("position fen 8/8/8/8/8/8/8/8 w - - 0 1", &mut board);
        assert_eq!(
            board.to_fen(),
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "kingless FEN rejected"
        );
        uci::handle_position("position fen garbage", &mut board);
        assert_eq!(
            board.to_fen(),
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "invalid FEN rejected"
        );

        // An illegal move stops the move list
        uci::handle_position("position startpos moves e2e4 e2e5 e7e5", &mut board);
        assert_eq!(
            board.to_fen(),
            "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
            "moves after an illegal move are ignored"
        );

        // King-count validation, both directions (board unchanged)
        for fen in [
            "8/8/8/8/8/8/8/K7 w - - 0 1",   // white king only
            "k7/8/8/8/8/8/8/8 b - - 0 1",   // black king only
            "k7/8/8/8/8/8/8/KK6 w - - 0 1", // two white kings
        ] {
            uci::handle_position(&format!("position fen {fen}"), &mut board);
            assert_eq!(
                board.to_fen(),
                "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
                "king-count FEN rejected: {fen}"
            );
        }

        // A king capture through the moves list is rejected too
        uci::handle_position(
            "position fen 4k3/8/8/8/8/8/4r3/R3K3 b - - 0 1 moves e2e1",
            &mut board,
        );
        assert_eq!(
            board.to_fen(),
            "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
            "king capture via moves rejected"
        );

        // Control: exactly one king each is accepted
        uci::handle_position("position fen k7/8/8/8/8/8/8/K7 w - - 0 1", &mut board);
        assert_eq!(
            board.to_fen(),
            "k7/8/8/8/8/8/8/K7 w - - 0 1",
            "one king each accepted"
        );

        // No args / unknown kind leave the board unchanged
        uci::handle_position("position", &mut board);
        uci::handle_position("position foo", &mut board);
        assert_eq!(
            board.to_fen(),
            "k7/8/8/8/8/8/8/K7 w - - 0 1",
            "unknown position kinds ignored"
        );
    }

    #[test]
    fn test_uci_output_contract() {
        let terminal = SearchResult {
            best_move: None,
            score: 0,
            depth: 0,
            nodes: 0,
        };
        assert_eq!(uci::format_bestmove(&terminal), "bestmove 0000");
        assert_eq!(
            uci::format_info(&terminal),
            "info depth 0 score cp 0 nodes 0"
        );

        let mate = SearchResult {
            best_move: Some(Move::new(0, 56)),
            score: MATE_SCORE - 1,
            depth: 1,
            nodes: 42,
        };
        assert_eq!(
            uci::format_info(&mate),
            "info depth 1 score mate 1 nodes 42"
        );
        assert_eq!(uci::format_bestmove(&mate), "bestmove a1a8");

        let promo = SearchResult {
            best_move: Some(Move::with_promotion(50, 58, Kind::Queen)),
            score: 900,
            depth: 2,
            nodes: 7,
        };
        assert_eq!(uci::format_bestmove(&promo), "bestmove c7c8q");
    }

    #[test]
    fn test_search_stop_flag() {
        // A pre-set stop flag ends the search at the first flag check
        // (node 4096) — deterministic, no wall clock involved. The
        // startpos completes depths 1-3 in ~2000 nodes, so the flag
        // hits during depth 4.
        let board = Board::from_fen(STARTPOS_FEN).unwrap();
        let stop = AtomicBool::new(true);
        let limited = search(&board, &BasicEval, 64, None, Some(&stop));
        assert!(
            limited.depth >= 1,
            "depth 1 completes before the first flag check"
        );
        assert!(limited.depth < 64, "the stop flag must end the search");
        assert!(
            limited.nodes >= 4096,
            "the flag is only polled every 4096 nodes"
        );
        // The completed iterations match an uninterrupted search to
        // the same depth (same deterministic move ordering)
        let full = search(&board, &BasicEval, limited.depth, None, None);
        assert_eq!(limited.best_move, full.best_move);
        assert_eq!(limited.score, full.score);
        assert_eq!(limited.depth, full.depth);
        // A clear flag must not perturb the search at all
        let clear = AtomicBool::new(false);
        let a = search(&board, &BasicEval, 3, None, Some(&clear));
        let b = search(&board, &BasicEval, 3, None, None);
        assert_eq!(
            (a.best_move, a.score, a.depth, a.nodes),
            (b.best_move, b.score, b.depth, b.nodes),
            "a clear stop flag changes nothing"
        );
    }

    // ---- Phase 4.5: Zobrist keys, transposition table, draw knowledge ----

    use crate::board::zobrist;
    use crate::tt;

    #[test]
    fn test_zobrist_key_consistency() {
        // The incremental key updates in make_move must match a
        // from-scratch computation after every move, across the special
        // cases: castling, en passant, promotion, castling-rights loss.
        type Step = (i32, i32, Option<Kind>);
        type Case = (&'static str, &'static [Step]);
        let cases: &[Case] = &[
            // White short castling, black long castling, then a rook
            // move that drops a castling right
            (
                "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
                &[(4, 6, None), (60, 58, None), (0, 8, None)],
            ),
            // En passant capture
            ("8/8/8/3pP3/8/8/8/K6k w - d6 0 1", &[(36, 43, None)]),
            // Rook captured on its corner square drops that castling right
            ("r3k3/8/8/8/8/8/8/R3K3 w Qq - 0 1", &[(0, 56, None)]),
            // Promotion with a capture
            (
                "1r6/2P5/8/8/8/8/8/k6K w - - 0 1",
                &[(50, 57, Some(Kind::Queen))],
            ),
        ];
        for (fen, moves) in cases {
            let mut board = Board::from_fen(fen).unwrap();
            assert_eq!(
                board.key(),
                zobrist::compute_key(&board),
                "initial key: {fen}"
            );
            for &(start, target, promo) in *moves {
                let m = find_move(&board, start, target, promo);
                board = board.make_move(&m);
                assert_eq!(
                    board.key(),
                    zobrist::compute_key(&board),
                    "key after {start}->{target} from {fen}"
                );
            }
        }
    }

    #[test]
    fn test_zobrist_random_playouts() {
        // 400 plies of deterministic random play (LCG, no external
        // dependencies), asserting the incremental key matches the
        // from-scratch computation at every step
        let mut state = 0x1234_5678u64;
        let mut board = Board::from_fen(STARTPOS_FEN).unwrap();
        for ply in 0..400 {
            assert_eq!(
                board.key(),
                zobrist::compute_key(&board),
                "key mismatch at ply {ply}"
            );
            let moves = board.generate_legal_moves();
            if moves.is_empty() {
                board = Board::from_fen(STARTPOS_FEN).unwrap();
                continue;
            }
            state = state
                .wrapping_mul(6_364_136_223_846_793_005)
                .wrapping_add(1_442_695_040_888_963_407);
            board = board.make_move(&moves[(state >> 33) as usize % moves.len()]);
        }
    }

    #[test]
    fn test_zobrist_transposition() {
        // The same position reached by a different move order has the
        // same key: 1.Nf3 Nf6 2.Ng1 Ng8 returns to the startpos
        let mut board = Board::from_fen(STARTPOS_FEN).unwrap();
        let start_key = board.key();
        for (start, target) in [(6, 21), (62, 45), (21, 6), (45, 62)] {
            let m = find_move(&board, start, target, None);
            board = board.make_move(&m);
        }
        assert_eq!(board.key(), start_key, "knight shuffle returns to startpos");
        // The halfmove clock differs but is not part of the key, which
        // is what repetition detection requires
        assert_eq!(board.halfmove_clock(), 4);
    }

    #[test]
    fn test_tt_mate_score_normalization() {
        // Mate scores are stored relative to the storing node and
        // denormalized on probe at any other ply
        for ply in [0u32, 3, 7] {
            let win = MATE_SCORE - 5;
            let stored = tt::store_score(win, ply);
            assert_eq!(tt::probe_score(stored, ply), win, "win round-trip at ply {ply}");
            assert_eq!(tt::probe_score(stored, ply + 2), win - 2);

            let loss = -MATE_SCORE + 5;
            let stored = tt::store_score(loss, ply);
            assert_eq!(tt::probe_score(stored, ply), loss, "loss round-trip at ply {ply}");
            assert_eq!(tt::probe_score(stored, ply + 2), loss + 2);
        }
        // Non-mate scores are stored unchanged
        assert_eq!(tt::store_score(42, 5), 42);
        assert_eq!(tt::probe_score(42, 5), 42);
    }

    #[test]
    fn test_tt_probe_store() {
        let mut table = tt::TranspositionTable::new();
        assert!(table.probe(12_345).is_none(), "empty table");

        let m = Move::new(12, 28);
        table.store(12_345, 5, 100, tt::Flag::Exact, Some(m), 0);
        let entry = table.probe(12_345).expect("stored entry");
        assert_eq!(entry.score, 100);
        assert_eq!(entry.depth, 5);
        assert_eq!(entry.flag, tt::Flag::Exact);
        assert_eq!(entry.best, Some(m));

        // Same slot, different key: depth-preferred replacement
        let key_a = 12_345u64;
        let key_b = key_a + tt::TT_SIZE as u64;
        table.store(key_b, 3, 50, tt::Flag::Lower, None, 0);
        assert!(table.probe(key_a).is_some(), "shallower collision kept out");
        assert!(table.probe(key_b).is_none(), "shallower entry rejected");
        table.store(key_b, 9, 50, tt::Flag::Lower, None, 0);
        assert!(table.probe(key_a).is_none(), "deeper collision evicts");
        assert!(table.probe(key_b).is_some(), "deeper entry stored");

        // A shallower same-key store does not evict the deeper entry
        table.store(key_b, 4, 77, tt::Flag::Exact, None, 0);
        let entry = table.probe(key_b).expect("deeper entry kept");
        assert_eq!(entry.depth, 9);
        assert_eq!(entry.score, 50);
    }

    #[test]
    fn test_null_move_key() {
        // make_null_move must maintain the key exactly like a from-scratch
        // computation: ep cleared, side flipped, pieces and rights untouched
        for fen in [
            STARTPOS_FEN,
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "8/8/8/3pP3/8/8/8/K6k w - d6 0 1",
        ] {
            let board = Board::from_fen(fen).unwrap();
            let null = board.make_null_move();
            assert_eq!(null.key(), zobrist::compute_key(&null), "null key: {fen}");
            assert_eq!(null.turn(), board.turn().opposite());
            assert_eq!(null.halfmove_clock(), board.halfmove_clock() + 1);
        }
    }

    #[test]
    fn test_insufficient_material() {
        assert!(
            Board::from_fen("7k/8/8/8/8/8/8/K7 w - - 0 1")
                .unwrap()
                .has_insufficient_material(),
            "K vs K"
        );
        assert!(
            Board::from_fen("7k/8/8/8/8/8/8/KB6 w - - 0 1")
                .unwrap()
                .has_insufficient_material(),
            "KB vs K"
        );
        assert!(
            Board::from_fen("7k/8/8/8/8/8/8/KN6 w - - 0 1")
                .unwrap()
                .has_insufficient_material(),
            "KN vs K"
        );
        assert!(
            !Board::from_fen("7k/8/8/8/8/8/8/KR6 w - - 0 1")
                .unwrap()
                .has_insufficient_material(),
            "KR vs K can mate"
        );
        assert!(
            !Board::from_fen("7k/8/8/8/8/8/6b1/KB6 w - - 0 1")
                .unwrap()
                .has_insufficient_material(),
            "KB vs KB is left to the referee"
        );
        // The search treats insufficient material as a draw
        let bare = Board::from_fen("7k/8/8/8/8/8/8/K7 w - - 0 1").unwrap();
        assert!(search::is_draw(&bare, &[]), "K vs K is a draw in search");
    }

    #[test]
    fn test_search_deep_mate() {
        // Mate-in-3 positions verified with an independent python-chess
        // mate solver (/tmp/mate_solver.py). At depth 6 the null-move
        // pruning is active at interior nodes (depth >= 4), so this
        // pins that pruning never misses or mis-scores a forced mate.
        // Mate in 3 = mate at ply 5, so the root score is MATE_SCORE - 5.
        for fen in [
            "1R6/8/8/8/8/7k/4K3/8 w - - 0 1",
            "k7/8/8/1K6/8/8/8/1R6 w - - 0 1",
        ] {
            let board = Board::from_fen(fen).unwrap();
            let result = search(&board, &BasicEval, 6, None, None);
            assert_eq!(
                result.score,
                MATE_SCORE - 5,
                "mate in 3 found at the right distance: {fen}"
            );
            assert!(result.best_move.is_some(), "a mating move is returned: {fen}");
        }
    }

    #[test]
    fn test_draw_detection() {
        let board = Board::from_fen(STARTPOS_FEN).unwrap();
        assert!(!search::is_draw(&board, &[]), "fresh position is not a draw");

        // 50-move rule
        let tired =
            Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 100 40").unwrap();
        assert!(search::is_draw(&tired, &[]), "halfmove 100 is a draw");

        // Repetition: the position's key earlier in the path
        let key = board.key();
        assert!(
            search::is_draw(&board, &[key, 999, key]),
            "repeated key is a draw"
        );
        // The current node's own key (last in path) does not count
        assert!(
            !search::is_draw(&board, &[999, key]),
            "current node is not its own ancestor"
        );
    }

    #[test]
    fn test_search_fifty_move_draw() {
        // No pawns and no captures available: at halfmove 100 every
        // child is a draw, so the root score is 0 (but a legal move is
        // still returned)
        let board = Board::from_fen("7k/8/8/8/8/8/8/R5K1 w - - 100 60").unwrap();
        let result = search(&board, &BasicEval, 3, None, None);
        assert_eq!(result.score, 0, "50-move rule caps the score at a draw");
        assert!(result.best_move.is_some(), "a legal move is still returned");
    }

    // ---- Perft ----
    // Expected values from the Chess Programming Wiki perft results,
    // cross-checked against an independent python-chess computation

    #[test]
    fn test_perft_starting_pos() {
        let board = Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        assert_eq!(perft(&board, 1), 20);
        assert_eq!(perft(&board, 2), 400);
        assert_eq!(perft(&board, 3), 8902);
        assert_eq!(perft(&board, 4), 197_281);
    }

    #[test]
    fn test_perft_kiwipete() {
        // Rich in castling, checks and pins
        let board = Board::from_fen("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1").unwrap();
        assert_eq!(perft(&board, 1), 48);
        assert_eq!(perft(&board, 2), 2039);
        assert_eq!(perft(&board, 3), 97862);
    }

    #[test]
    fn test_perft_position_3() {
        // Rich in en passant captures and pins
        let board = Board::from_fen("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1").unwrap();
        assert_eq!(perft(&board, 1), 14);
        assert_eq!(perft(&board, 2), 191);
        assert_eq!(perft(&board, 3), 2812);
        assert_eq!(perft(&board, 4), 43238);
    }

    #[test]
    fn test_perft_position_4() {
        // Rich in promotions
        let board = Board::from_fen("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1").unwrap();
        assert_eq!(perft(&board, 1), 6);
        assert_eq!(perft(&board, 2), 264);
        assert_eq!(perft(&board, 3), 9467);
    }

    #[test]
    fn test_perft_position_5() {
        let board = Board::from_fen("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8").unwrap();
        assert_eq!(perft(&board, 1), 44);
        assert_eq!(perft(&board, 2), 1486);
        assert_eq!(perft(&board, 3), 62379);
    }

    #[test]
    #[ignore = "slow in debug mode"] // see the note below on running deep tests
    fn test_perft_starting_pos_depth_5() {
        let fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
        let board = Board::from_fen(fen).unwrap();
        assert_eq!(perft(&board, 5), 4_865_609);
        // Stats from the wiki table, whose counting conventions were
        // calibrated against it (see the stats tests above)
        check_stats(
            fen,
            5,
            PerftStats {
                nodes: 4_865_609,
                captures: 82719,
                en_passant: 258,
                checks: 27351,
                discovery_checks: 6,
                checkmates: 347,
                ..Default::default()
            },
        );
    }

    // Deep tests are slow in debug mode (tens of seconds); run them with:
    // cargo test -- --ignored (add --release for speed)

    #[test]
    #[ignore = "slow in debug mode"]
    fn test_perft_kiwipete_depth_4() {
        // From the wiki table
        check_stats(
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            4,
            PerftStats {
                nodes: 4_085_603,
                captures: 757_163,
                en_passant: 1929,
                castles: 128_013,
                promotions: 15172,
                checks: 25523,
                discovery_checks: 42,
                double_checks: 6,
                checkmates: 43,
            },
        );
    }

    #[test]
    #[ignore = "slow in debug mode"]
    fn test_perft_position_3_depth_5() {
        // Cross-checked against python-chess
        check_stats(
            "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
            5,
            PerftStats {
                nodes: 674_624,
                captures: 52051,
                en_passant: 1165,
                checks: 52950,
                discovery_checks: 1292,
                double_checks: 3,
                ..Default::default()
            },
        );
    }

    #[test]
    #[ignore = "slow in debug mode"]
    fn test_perft_position_4_depth_4() {
        // The discovery check count is cross-checked against python-chess
        // (the wiki table has no such column here)
        check_stats(
            "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
            4,
            PerftStats {
                nodes: 422_333,
                captures: 131_393,
                castles: 7795,
                promotions: 60032,
                checks: 15492,
                discovery_checks: 19,
                checkmates: 5,
                ..Default::default()
            },
        );
    }

    #[test]
    #[ignore = "slow in debug mode"]
    fn test_perft_position_5_depth_4() {
        // Nodes only, cross-checked against python-chess
        let board = Board::from_fen("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8").unwrap();
        assert_eq!(perft(&board, 4), 2_103_487);
    }

    #[test]
    #[ignore = "slow in debug mode"]
    fn test_perft_position_6_depth_4() {
        // Nodes only, cross-checked against python-chess
        let board = Board::from_fen("r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10").unwrap();
        assert_eq!(perft(&board, 4), 3_894_594);
    }

    // ---- Perft statistics ----
    // All expected values come from the Chess Programming Wiki perft
    // results tables, cross-checked against an independent python-chess
    // computation. Captures include en passant captures, and checks
    // include discovery checks, double checks and checkmates.

    #[test]
    fn test_perft_stats_starting_pos() {
        let fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
        check_stats(
            fen,
            3,
            PerftStats {
                nodes: 8902,
                captures: 34,
                checks: 12,
                ..Default::default()
            },
        );
        check_stats(
            fen,
            4,
            PerftStats {
                nodes: 197_281,
                captures: 1576,
                checks: 469,
                checkmates: 8,
                ..Default::default()
            },
        );
    }

    #[test]
    fn test_perft_stats_kiwipete() {
        let fen = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1";
        check_stats(
            fen,
            1,
            PerftStats {
                nodes: 48,
                captures: 8,
                castles: 2,
                ..Default::default()
            },
        );
        check_stats(
            fen,
            2,
            PerftStats {
                nodes: 2039,
                captures: 351,
                en_passant: 1,
                castles: 91,
                checks: 3,
                ..Default::default()
            },
        );
        check_stats(
            fen,
            3,
            PerftStats {
                nodes: 97862,
                captures: 17102,
                en_passant: 45,
                castles: 3162,
                checks: 993,
                checkmates: 1,
                ..Default::default()
            },
        );
    }

    #[test]
    fn test_perft_stats_position_3() {
        let fen = "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1";
        check_stats(
            fen,
            1,
            PerftStats {
                nodes: 14,
                captures: 1,
                checks: 2,
                ..Default::default()
            },
        );
        check_stats(
            fen,
            2,
            PerftStats {
                nodes: 191,
                captures: 14,
                checks: 10,
                ..Default::default()
            },
        );
        check_stats(
            fen,
            3,
            PerftStats {
                nodes: 2812,
                captures: 209,
                en_passant: 2,
                checks: 267,
                discovery_checks: 3,
                ..Default::default()
            },
        );
        check_stats(
            fen,
            4,
            PerftStats {
                nodes: 43238,
                captures: 3348,
                en_passant: 123,
                checks: 1680,
                discovery_checks: 106,
                checkmates: 17,
                ..Default::default()
            },
        );
    }

    #[test]
    fn test_perft_stats_position_4() {
        let fen = "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1";
        check_stats(
            fen,
            2,
            PerftStats {
                nodes: 264,
                captures: 87,
                castles: 6,
                promotions: 48,
                checks: 10,
                ..Default::default()
            },
        );
        // The wiki table for this position has no discovery/double check
        // columns; those values are cross-checked against python-chess
        check_stats(
            fen,
            3,
            PerftStats {
                nodes: 9467,
                captures: 1021,
                en_passant: 4,
                promotions: 120,
                checks: 38,
                discovery_checks: 2,
                checkmates: 22,
                ..Default::default()
            },
        );
    }

    #[test]
    fn test_perft_position_6() {
        // An alternative perft position given by Steven Edwards
        let board = Board::from_fen("r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10").unwrap();
        assert_eq!(perft(&board, 1), 46);
        assert_eq!(perft(&board, 2), 2079);
        assert_eq!(perft(&board, 3), 89890);
    }

    // ---- Attack detection, en passant validation, FEN parsing ----

    #[test]
    fn test_attackers_to() {
        // attackers_to and is_square_attacked must agree everywhere:
        // attackers_to is the single implementation of attack detection
        let fens = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "8/8/8/3pP3/8/8/8/K6k w - d6 0 1",
        ];
        for fen in fens {
            let board = Board::from_fen(fen).unwrap();
            for square in 0..64 {
                for color in [Color::White, Color::Black] {
                    assert_eq!(
                        board.attackers_to(square, color).is_empty(),
                        !board.is_square_attacked(square, color),
                        "attackers_to/is_square_attacked disagree on {fen} square {square} {color:?}"
                    );
                }
            }
        }

        // Hand-computed attacker sets
        let board = Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        let mut attackers = board.attackers_to(20, Color::White); // e3
        attackers.sort_unstable();
        assert_eq!(attackers, vec![11, 13]); // the d2 and f2 pawns

        // Double check: two rooks attack the king on e1
        let board = Board::from_fen("k3r3/8/8/8/8/8/8/R2rK2R w KQ - 0 1").unwrap();
        let mut attackers = board.attackers_to(4, Color::Black); // e1
        attackers.sort_unstable();
        assert_eq!(attackers, vec![3, 60]); // the d1 and e8 rooks
    }

    #[test]
    fn test_attack_boundaries() {
        // Pawn attack lookups at the board edges must not panic nor wrap
        let board = Board::from_fen("4k3/8/8/8/8/8/P7/4K3 w - - 0 1").unwrap();
        assert!(!board.is_square_attacked(0, Color::White)); // a1, rank 0 boundary
        assert!(!board.is_square_attacked(63, Color::Black)); // h8, rank 7 boundary
        assert!(board.attackers_to(0, Color::White).is_empty());
        assert!(board.attackers_to(63, Color::Black).is_empty());
    }

    #[test]
    fn test_en_passant_validation() {
        // A real en passant capture is accepted
        let board =
            Board::from_fen("8/8/8/3pP3/8/8/8/K6k w - d6 0 1").unwrap();
        assert!(board.is_en_passant(&Move::new(36, 43))); // e5d6

        // No pawn behind the en passant square: no phantom capture
        let board =
            Board::from_fen("4k3/8/8/4P3/8/8/8/4K3 w - d6 0 1").unwrap();
        assert!(!board.is_en_passant(&Move::new(36, 43)));
        assert_eq!(board.generate_pseudo_legal_moves().len(), 6); // push + 5 king moves

        // A rook (not a pawn) behind the en passant square: still no capture
        let board =
            Board::from_fen("4k3/8/8/3rP3/8/8/8/4K3 w - d6 0 1").unwrap();
        assert!(!board.is_en_passant(&Move::new(36, 43)));
        assert_eq!(board.generate_pseudo_legal_moves().len(), 6);

        // No en passant square set: a diagonal move to an empty square
        // is not an en passant capture
        let board =
            Board::from_fen("4k3/8/8/3pP3/8/8/8/K6k w - - 0 1").unwrap();
        assert!(!board.is_en_passant(&Move::new(36, 43)));
    }

    #[test]
    fn test_king_square() {
        let board = Board::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
        assert_eq!(board.king_square(Color::White), Some(4)); // e1
        assert_eq!(board.king_square(Color::Black), Some(60)); // e8
    }

    #[test]
    fn test_from_fen_invalid() {
        let invalid = [
            "8/8/8/8/8/8/8/8 w - - 0", // 5 fields
            "8/8/8/8/8/8/8/8 w - - 0 1 extra", // 7 fields
            "8/8/8/8/8/8/8 w - - 0 1", // 7 ranks
            "8/8/8/8/8/8/8/8 x - - 0 1", // bad active color
            "8/8/8/8/8/8/8/8 w X - 0 1", // bad castling rights
            "8/8/8/8/8/8/8/8 w - zz 0 1", // bad en passant square
            "8/8/8/8/8/8/8/8 w - - x 1", // bad halfmove clock
            "8/8/8/8/8/8/8/8 w - - 0 x", // bad fullmove number
            "9/8/8/8/8/8/8/8 w - - 0 1", // digit 9
            "0/8/8/8/8/8/8/8 w - - 0 1", // digit 0
            "x7/8/8/8/8/8/8/8 w - - 0 1", // invalid piece character
            "PPPPPPPPP/8/8/8/8/8/8/8 w - - 0 1", // overfull rank
            "PPP/8/8/8/8/8/8/8 w - - 0 1", // underfull rank
        ];
        for fen in invalid {
            assert!(
                Board::from_fen(fen).is_err(),
                "Expected Err for invalid FEN: {fen}"
            );
        }
    }

    #[test]
    fn test_horizontal_mirror_symmetry() {
        let fens = [
            "4k3/8/8/3N4/4P3/8/8/4K3 w - - 0 1",
            "8/8/8/3pP3/8/8/8/K6k w - d6 0 1",
            "1n6/2P5/8/8/8/8/8/k6K w - - 0 1",
        ];

        for fen in fens {
            let board = Board::from_fen(fen).unwrap();
            let mirrored = Board::from_fen(&mirror_fen_horizontal(fen)).unwrap();
            assert_eq!(
                board.generate_pseudo_legal_moves().len(),
                mirrored.generate_pseudo_legal_moves().len(),
                "The horizontally mirrored position should generate the same moves: {fen}"
            );
            assert_eq!(
                board.generate_legal_moves().len(),
                mirrored.generate_legal_moves().len(),
                "The horizontally mirrored position should generate the same legal moves: {fen}"
            );
        }
    }
}


// Allocation regression check for the eval hot path. The binding
// project philosophy requires zero dynamic allocation in eval, so a
// counting global allocator exists in TEST BUILDS ONLY (cfg(test)):
// production binaries keep the default system allocator. The counter
// is thread-local, so parallel test threads cannot pollute each
// other's counts.
#[cfg(test)]
mod alloc_check {
    use super::*;
    use std::alloc::{GlobalAlloc, Layout, System};
    use std::cell::Cell;

    thread_local! {
        static TL_ALLOCS: Cell<usize> = const { Cell::new(0) };
    }

    struct CountingAlloc;

    unsafe impl GlobalAlloc for CountingAlloc {
        unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
            TL_ALLOCS.with(|c| c.set(c.get() + 1));
            System.alloc(layout)
        }
        unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
            System.dealloc(ptr, layout)
        }
    }

    #[global_allocator]
    static GLOBAL: CountingAlloc = CountingAlloc;

    fn tl_count() -> usize {
        TL_ALLOCS.with(|c| c.get())
    }

    // Every recognizer firing plus ordinary positions, both sides to
    // move: the eval must not allocate on any of them.
    const EVAL_FENS: &[&str] = &[
        "4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w - - 0 1", // fortress sample (fires)
        "4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 b - - 0 1",
        "7k/8/8/ppp5/PPPP4/8/8/K7 w - - 0 1",             // fortress gap (no fire)
        "8/8/8/3N4/3K4/1B6/8/k7 w - - 0 1",               // KBNK wrong corner (fires)
        "k7/8/8/3N4/3K4/1B6/8/8 w - - 0 1",               // KBNK correct corner
        "8/8/8/3Q4/8/4K3/p7/k7 w - - 0 1",                // KQKP in box (fires)
        "8/8/8/3Q4/8/4K3/p7/k7 b - - 0 1",
        "7K/8/8/8/8/1Q6/p7/k7 w - - 0 1",                 // KQKP out of box
        "8/8/8/8/8/1K6/p2Q4/k7 w - - 0 1",                // KQKP mate-in-1
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        "8/8/8/8/8/7k/4K3/1R6 w - - 0 1",                 // KRK
        "7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1",             // pawn endgame
    ];

    #[test]
    fn test_eval_allocates_zero() {
        // Warm up (any one-time lazy init) and prove the counter works.
        let board = Board::from_fen(EVAL_FENS[0]).unwrap();
        std::hint::black_box(BasicEval.evaluate(&board));
        let before = tl_count();
        let probe: Vec<u8> = vec![0u8; 16];
        std::hint::black_box(&probe);
        assert!(
            tl_count() > before,
            "counting allocator must observe a real allocation"
        );

        // Pre-build the boards OUTSIDE the measured window so the
        // window contains only evaluate() calls (FEN parsing is not
        // part of the eval hot path).
        let boards: Vec<Board> = EVAL_FENS
            .iter()
            .map(|fen| Board::from_fen(fen).unwrap())
            .collect();

        // The measured window: only evaluate() calls, no printing.
        TL_ALLOCS.with(|c| c.set(0));
        let mut checksum: i64 = 0;
        for _ in 0..4 {
            for board in &boards {
                checksum += BasicEval.evaluate(board) as i64;
            }
        }
        std::hint::black_box(checksum);
        assert_eq!(
            tl_count(),
            0,
            "eval must not allocate (hot path, zero dynamic allocation)"
        );
    }
}
