// UCI (Universal Chess Interface) protocol loop: the engine reads
// commands on stdin and answers on stdout, so any UCI GUI or bot
// (including lichess-bot) can drive it.
//
// Threading: a detached reader thread turns stdin lines into channel
// messages; the main thread owns the board and all output; each `go`
// spawns a search worker thread that `stop` interrupts through a
// shared flag.

use std::io::{self, BufRead};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError, Sender};
use std::sync::Arc;
use std::sync::Mutex;
use std::thread::{self, JoinHandle};
use std::time::Duration;

use crate::board::{
    square_from_algebraic, square_to_algebraic, Board, Color, Kind, Move, STARTPOS_FEN,
};
use crate::eval::Evaluate;
use crate::search::{search_with_tt, History, SearchResult, MATE_SCORE};
use crate::tt::TranspositionTable;

// Depth cap for time-limited, clock-allocated and infinite searches:
// far beyond what any real time limit reaches in practice, so the
// clock or `stop` ends the search first.
const UNLIMITED_DEPTH: u32 = 64;

// How often the main loop polls for commands, so a finished search
// prints its bestmove promptly even while stdin is quiet.
const POLL_INTERVAL: Duration = Duration::from_millis(10);

// Bounded search used when a `go` command carries only parameters we
// do not support (nodes, mate, ...): better a weak bestmove than a
// client left waiting forever.
const FAIL_SAFE_MOVETIME_MS: u64 = 100;

// Absurd movetime/clock values are clamped to one hour so the
// deadline arithmetic in search cannot overflow.
const MAX_MOVETIME_MS: u64 = 3_600_000;

// Parameters parsed from a `go` command.
#[derive(Debug)]
pub(crate) struct GoParams {
    pub(crate) max_depth: u32,
    pub(crate) time_limit: Option<Duration>,
}

// A running search worker: set the flag to interrupt it, join the
// handle to wait for it.
struct Worker {
    stop: Arc<AtomicBool>,
    handle: JoinHandle<()>,
}

// Run the UCI loop until `quit` or stdin closes. The evaluation is
// shared with the search worker threads, hence the Send + Sync bounds;
// the Arc lets sequential `go` commands reuse the same evaluation.
pub fn run(eval: Arc<dyn Evaluate + Send + Sync>) {
    let Some(mut board) = startpos() else {
        eprintln!("invalid startpos FEN: {STARTPOS_FEN}");
        return;
    };

    // Detached reader thread: ends when stdin closes or the receiver
    // is dropped (engine quitting); the process exit kills it.
    let (cmd_tx, cmd_rx) = channel::<String>();
    thread::spawn(move || read_stdin(cmd_tx));

    let (result_tx, result_rx) = channel::<SearchResult>();
    // The transposition table persists across `go` commands (a warm
    // table is worth roughly a ply per move) and is cleared on
    // `ucinewgame`. The single-worker invariant means the mutex is
    // uncontended in practice.
    let tt = Arc::new(Mutex::new(TranspositionTable::new()));
    // E4-b: the history tables follow the same lifecycle as the TT:
    // they persist across `go` commands within a game and are cleared
    // on `ucinewgame`.
    let history = Arc::new(Mutex::new(History::new()));
    let mut worker: Option<Worker> = None;

    loop {
        // Print the result of a finished search, if any
        if let Ok(result) = result_rx.try_recv() {
            print_result(&result);
            if let Some(w) = worker.take() {
                join_worker(w);
            }
        }

        match cmd_rx.recv_timeout(POLL_INTERVAL) {
            Ok(line) => match line.split_whitespace().next() {
                Some("uci") => print_id(),
                Some("isready") => println!("readyok"),
                Some("ucinewgame") => {
                    stop_worker(&mut worker, &result_rx);
                    tt.lock().unwrap_or_else(|e| e.into_inner()).clear();
                    history.lock().unwrap_or_else(|e| e.into_inner()).clear();
                }
                Some("position") => {
                    // A new position supersedes any running search:
                    // stop it so no stale bestmove is printed
                    stop_worker(&mut worker, &result_rx);
                    handle_position(&line, &mut board);
                }
                Some("go") => {
                    let params = match parse_go(&line, board.turn()) {
                        Some(params) => params,
                        None => {
                            println!("info string invalid go command: {line}");
                            // Answer anyway with a bounded search so the
                            // client is never left waiting for a bestmove
                            GoParams {
                                max_depth: UNLIMITED_DEPTH,
                                time_limit: Some(Duration::from_millis(FAIL_SAFE_MOVETIME_MS)),
                            }
                        }
                    };
                    stop_worker(&mut worker, &result_rx);
                    worker = Some(spawn_search(
                        &board,
                        &eval,
                        params,
                        &result_tx,
                        Arc::clone(&tt),
                        Arc::clone(&history),
                    ));
                }
                Some("stop") => {
                    if let Some(w) = &worker {
                        w.stop.store(true, Ordering::Relaxed);
                    }
                }
                Some("quit") => {
                    stop_worker(&mut worker, &result_rx);
                    break;
                }
                _ => {} // unknown commands are ignored
            },
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => {
                // stdin closed: stop any search before leaving
                stop_worker(&mut worker, &result_rx);
                break;
            }
        }
    }
}

fn read_stdin(tx: Sender<String>) {
    for line in io::stdin().lock().lines() {
        match line {
            Ok(line) => {
                if tx.send(line).is_err() {
                    break; // receiver dropped: the engine is quitting
                }
            }
            Err(_) => break,
        }
    }
}

fn startpos() -> Option<Board> {
    Board::from_fen(STARTPOS_FEN).ok()
}

fn print_id() {
    println!("id name morue");
    println!("id author {}", env!("CARGO_PKG_AUTHORS"));
    println!("uciok");
}

// Stop the running search (if any), wait for it, and discard its
// result: used before a new `go`, on `position`/`ucinewgame`, and on
// quit/EOF, where the aborted search's bestmove must not be printed.
// Note: a `stop` immediately followed by `go` (pipelined without
// waiting for bestmove) therefore discards the stopped search's
// result; clients that pipeline this way get one bestmove for the
// new `go` only.
fn stop_worker(worker: &mut Option<Worker>, result_rx: &Receiver<SearchResult>) {
    if let Some(w) = worker.take() {
        w.stop.store(true, Ordering::Relaxed);
        join_worker(w);
        let _ = result_rx.try_recv(); // discard the aborted result
    }
}

fn join_worker(w: Worker) {
    if w.handle.join().is_err() {
        eprintln!("search thread panicked");
    }
}

fn spawn_search(
    board: &Board,
    eval: &Arc<dyn Evaluate + Send + Sync>,
    params: GoParams,
    result_tx: &Sender<SearchResult>,
    tt: Arc<Mutex<TranspositionTable>>,
    history: Arc<Mutex<History>>,
) -> Worker {
    let stop = Arc::new(AtomicBool::new(false));
    let flag = Arc::clone(&stop);
    let tx = result_tx.clone();
    let board = board.clone();
    let eval = Arc::clone(eval);
    let handle = thread::spawn(move || {
        // Held for the whole search: the single-worker invariant means
        // no one else needs the tables meanwhile. A poisoned lock
        // (worker panic) is recovered by taking the inner value.
        let mut table = tt.lock().unwrap_or_else(|e| e.into_inner());
        let mut hist = history.lock().unwrap_or_else(|e| e.into_inner());
        let result = search_with_tt(
            &board,
            &*eval,
            params.max_depth,
            params.time_limit,
            Some(flag.as_ref()),
            &mut table,
            &mut hist,
        );
        let _ = tx.send(result);
    });
    Worker { stop, handle }
}

// `position startpos [moves ...]` / `position fen <6 fields> [moves ...]`.
// Invalid kinds, FENs or king counts leave the board unchanged; an
// illegal move truncates the list but still commits the position and
// the valid prefix. Every rejection prints an info string: a silent
// truncation would diverge from the client's board without a trace.
pub(crate) fn handle_position(line: &str, board: &mut Board) {
    let mut parts = line.split_whitespace();
    let _ = parts.next(); // "position"
    let Some(kind) = parts.next() else {
        println!("info string position: missing startpos or fen");
        return;
    };

    let mut new_board = match kind {
        "startpos" => match startpos() {
            Some(b) => b,
            None => {
                println!("info string position: invalid built-in startpos");
                return;
            }
        },
        "fen" => {
            let fields: Vec<&str> = parts.by_ref().take(6).collect();
            if fields.len() != 6 {
                println!("info string position: expected 6 FEN fields");
                return;
            }
            match Board::from_fen(&fields.join(" ")) {
                // UCI input is untrusted: require exactly one king per side
                Ok(b) if has_one_king_each(&b) => b,
                Ok(_) => {
                    println!("info string position: FEN needs exactly one king per side");
                    return;
                }
                Err(e) => {
                    println!("info string position: invalid FEN: {e}");
                    return;
                }
            }
        }
        _ => {
            println!("info string position: unknown kind {kind}");
            return;
        }
    };

    if parts.next() == Some("moves") {
        for text in parts {
            match parse_move(&new_board, text) {
                Some(m) => new_board = new_board.make_move(&m),
                // Illegal move: ignore the rest of the list
                None => {
                    println!("info string position: illegal move {text}, rest ignored");
                    break;
                }
            }
        }
    }
    // The moves list can capture a king (the move generator allows it
    // on illegal input); re-check the invariant before committing
    if !has_one_king_each(&new_board) {
        println!("info string position: king captured in moves, rejected");
        return;
    }
    *board = new_board;
}

// King-count validation only: a FEN with the side not to move in
// check is still accepted, and the generator degrades gracefully on
// such input rather than panicking.
fn has_one_king_each(board: &Board) -> bool {
    let mut white = 0;
    let mut black = 0;
    for piece in board.pieces.iter().flatten() {
        if piece.kind == Kind::King {
            match piece.color {
                Color::White => white += 1,
                Color::Black => black += 1,
            }
        }
    }
    white == 1 && black == 1
}

// `go [depth N] [movetime N] [wtime N] [btime N] [infinite]`.
// A bare `go` or `go infinite` searches until `stop`. Clock
// parameters get a simple time allocation (a twentieth of the side
// to move's remaining time; increments ignored until Phase 4).
// UCI bounds combine: an explicit depth together with clocks stops at
// whichever comes first; `movetime` overrides the clock allocation;
// `infinite` overrides everything. A `go` with no bound we understand
// (only unsupported parameters) gets a fail-safe bounded search so
// the client always receives a bestmove.
pub(crate) fn parse_go(line: &str, turn: Color) -> Option<GoParams> {
    let mut parts = line.split_whitespace();
    let _ = parts.next(); // "go"
    let mut max_depth = UNLIMITED_DEPTH;
    let mut depth_given = false;
    let mut movetime: Option<u64> = None;
    let mut infinite = false;
    let mut saw_any = false;
    let mut saw_unknown = false;
    let mut wtime: Option<u64> = None;
    let mut btime: Option<u64> = None;
    while let Some(token) = parts.next() {
        saw_any = true;
        match token {
            "depth" => {
                max_depth = parts.next()?.parse().ok()?;
                depth_given = true;
            }
            "movetime" => movetime = Some(parts.next()?.parse().ok()?),
            "wtime" => wtime = Some(parts.next()?.parse().ok()?),
            "btime" => btime = Some(parts.next()?.parse().ok()?),
            "infinite" => infinite = true,
            // Value-taking keywords we do not support: consume the
            // value so it is not mistaken for a keyword
            "winc" | "binc" | "nodes" | "mate" | "movestogo" => {
                let _ = parts.next();
                saw_unknown = true;
            }
            // Flag-like or unknown keywords: consume nothing, so a
            // following keyword is still parsed
            _ => saw_unknown = true,
        }
    }
    // Clamp absurd values so the deadline arithmetic cannot overflow
    let clamp = |ms: u64| ms.min(MAX_MOVETIME_MS);
    let time_limit = if infinite {
        None // the client ends the search with `stop`
    } else if let Some(ms) = movetime {
        Some(Duration::from_millis(clamp(ms)))
    } else if wtime.is_some() || btime.is_some() {
        // Simple clock allocation, refined in Phase 4; applies
        // alongside an explicit depth
        let remaining = match turn {
            Color::White => wtime,
            Color::Black => btime,
        };
        let ms = match remaining {
            Some(ms) => clamp(ms) / 20,
            None => FAIL_SAFE_MOVETIME_MS,
        };
        Some(Duration::from_millis(ms))
    } else if saw_any && saw_unknown && !depth_given {
        // No bound among the parameters we understand: fail safe
        Some(Duration::from_millis(FAIL_SAFE_MOVETIME_MS))
    } else {
        None // bare `go`, or an explicit depth alone
    };
    Some(GoParams {
        max_depth,
        time_limit,
    })
}

// Parse a coordinate move (e2e4, e7e8q) and match it against the
// generated legal moves.
pub(crate) fn parse_move(board: &Board, text: &str) -> Option<Move> {
    let mut chars = text.chars();
    let start: String = chars.by_ref().take(2).collect();
    let target: String = chars.by_ref().take(2).collect();
    let promotion = match chars.next() {
        None => None,
        Some('q') => Some(Kind::Queen),
        Some('r') => Some(Kind::Rook),
        Some('b') => Some(Kind::Bishop),
        Some('n') => Some(Kind::Knight),
        Some(_) => return None,
    };
    if chars.next().is_some() {
        return None; // trailing characters
    }
    let start = square_from_algebraic(&start).ok()?;
    let target = square_from_algebraic(&target).ok()?;
    board
        .generate_legal_moves()
        .into_iter()
        .find(|m| m.start() == start && m.target() == target && m.promotion() == promotion)
}

// The inverse of parse_move, for bestmove output. Returns None for a
// promotion kind the generator never produces.
pub(crate) fn move_to_uci(m: &Move) -> Option<String> {
    let mut text = format!(
        "{}{}",
        square_to_algebraic(m.start()),
        square_to_algebraic(m.target())
    );
    if let Some(kind) = m.promotion() {
        text.push(promotion_char(kind)?);
    }
    Some(text)
}

fn promotion_char(kind: Kind) -> Option<char> {
    match kind {
        Kind::Queen => Some('q'),
        Kind::Rook => Some('r'),
        Kind::Bishop => Some('b'),
        Kind::Knight => Some('n'),
        Kind::Pawn | Kind::King => None,
    }
}

// Encode a score for UCI info lines: centipawns normally, `mate N`
// (in moves, negative when the engine is being mated) near mate scores.
pub(crate) fn format_score(score: i32) -> String {
    if score > MATE_SCORE / 2 {
        format!("mate {}", (MATE_SCORE - score + 1) / 2)
    } else if score < -MATE_SCORE / 2 {
        format!("mate -{}", (MATE_SCORE + score + 1) / 2)
    } else {
        format!("cp {score}")
    }
}

// The info line for a finished search.
pub(crate) fn format_info(result: &SearchResult) -> String {
    format!(
        "info depth {} score {} nodes {}",
        result.depth,
        format_score(result.score),
        result.nodes
    )
}

// The bestmove line: the move in coordinate notation, or the null
// move for terminal positions.
pub(crate) fn format_bestmove(result: &SearchResult) -> String {
    match result.best_move.as_ref().and_then(move_to_uci) {
        Some(text) => format!("bestmove {text}"),
        None => String::from("bestmove 0000"),
    }
}

fn print_result(result: &SearchResult) {
    println!("{}", format_info(result));
    println!("{}", format_bestmove(result));
}
