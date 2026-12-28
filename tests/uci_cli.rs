// End-to-end tests for the UCI loop: drive the real binary through
// piped stdin/stdout. A reader thread plus channel timeouts keep every
// wait bounded (a blocking read_line could hang forever on a
// regression). Timeouts are generous so these stay stable on slow
// machines; the searches themselves are tiny.
//
// Integration tests are their own crate, so the clippy.toml
// allow-*-in-tests exemptions do not reach them; a hung or crashing
// engine must fail the test loudly, hence the explicit allows.
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]

use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{channel, Receiver};
use std::thread;
use std::time::{Duration, Instant};

// The 20 legal moves from the starting position, as an independent
// legality check for bestmove output
const STARTPOS_MOVES: [&str; 20] = [
    "a2a3", "a2a4", "b2b3", "b2b4", "c2c3", "c2c4", "d2d3", "d2d4", "e2e3", "e2e4", "f2f3",
    "f2f4", "g2g3", "g2g4", "h2h3", "h2h4", "b1a3", "b1c3", "g1f3", "g1h3",
];

struct Engine {
    child: Child,
    stdin: ChildStdin,
    lines: Receiver<String>,
}

fn spawn_engine() -> Engine {
    let mut child = Command::new(env!("CARGO_BIN_EXE_moruesec"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn the engine");
    let stdin = child.stdin.take().expect("piped stdin");
    let stdout = child.stdout.take().expect("piped stdout");
    let (tx, rx) = channel::<String>();
    thread::spawn(move || {
        for line in BufReader::new(stdout).lines() {
            match line {
                Ok(line) => {
                    if tx.send(line).is_err() {
                        break; // receiver dropped: the test is over
                    }
                }
                Err(_) => break,
            }
        }
    });
    Engine {
        child,
        stdin,
        lines: rx,
    }
}

impl Engine {
    fn send(&mut self, line: &str) {
        writeln!(self.stdin, "{line}").expect("write to engine stdin");
        self.stdin.flush().expect("flush engine stdin");
    }

    // Read lines until one starts with `prefix`; returns every line
    // read up to and including the match. Panics on timeout.
    fn read_until(&self, prefix: &str, timeout: Duration) -> Vec<String> {
        let start = Instant::now();
        let mut lines = Vec::new();
        loop {
            let remaining = timeout.saturating_sub(start.elapsed());
            assert!(
                remaining > Duration::ZERO,
                "timed out waiting for {prefix:?}"
            );
            match self.lines.recv_timeout(remaining) {
                Ok(line) => {
                    let done = line.starts_with(prefix);
                    lines.push(line);
                    if done {
                        return lines;
                    }
                }
                Err(_) => panic!("timed out waiting for {prefix:?}"),
            }
        }
    }

    fn bestmove_count(lines: &[String]) -> usize {
        lines
            .iter()
            .filter(|l| l.starts_with("bestmove "))
            .count()
    }

    // Send `quit` and check the process exits successfully, bounded
    fn quit(&mut self) {
        self.send("quit");
        let start = Instant::now();
        loop {
            if let Some(status) = self.child.try_wait().expect("try_wait") {
                assert!(status.success(), "engine exited with {status}");
                return;
            }
            assert!(
                start.elapsed() < Duration::from_secs(5),
                "engine did not exit on quit"
            );
            thread::sleep(Duration::from_millis(10));
        }
    }
}

#[test]
fn handshake_and_depth_search() {
    let mut engine = spawn_engine();

    engine.send("uci");
    let lines = engine.read_until("uciok", Duration::from_secs(5));
    assert!(
        lines.iter().any(|l| l == "id name morue"),
        "id name in {lines:?}"
    );
    assert!(
        lines.iter().any(|l| l.starts_with("id author ")),
        "id author in {lines:?}"
    );

    engine.send("isready");
    engine.read_until("readyok", Duration::from_secs(5));

    engine.send("position startpos");
    engine.send("go depth 1");
    let lines = engine.read_until("bestmove ", Duration::from_secs(10));
    assert_eq!(
        Engine::bestmove_count(&lines),
        1,
        "exactly one bestmove in {lines:?}"
    );
    let bestmove = lines
        .iter()
        .find(|l| l.starts_with("bestmove "))
        .expect("a bestmove line");
    let mv = bestmove
        .strip_prefix("bestmove ")
        .expect("prefix checked above")
        .trim();
    assert!(
        STARTPOS_MOVES.contains(&mv),
        "bestmove {mv:?} is a legal startpos move"
    );

    engine.quit();
}

#[test]
fn stop_interrupts_infinite_search() {
    let mut engine = spawn_engine();
    engine.send("position startpos");
    engine.send("go infinite");
    thread::sleep(Duration::from_millis(300));
    engine.send("stop");

    let lines = engine.read_until("bestmove ", Duration::from_secs(10));
    assert_eq!(
        Engine::bestmove_count(&lines),
        1,
        "exactly one bestmove in {lines:?}"
    );
    let bestmove = lines
        .iter()
        .find(|l| l.starts_with("bestmove "))
        .expect("a bestmove line");
    let mv = bestmove
        .strip_prefix("bestmove ")
        .expect("prefix checked above")
        .trim();
    assert!(
        STARTPOS_MOVES.contains(&mv),
        "bestmove {mv:?} is a legal startpos move"
    );

    engine.quit();
}

#[test]
fn malformed_go_still_answers() {
    // A malformed `go` must not leave the client waiting: an info
    // string explains the rejection and a bounded search still
    // produces a bestmove
    let mut engine = spawn_engine();
    engine.send("position startpos");
    engine.send("go depth abc");
    let lines = engine.read_until("bestmove ", Duration::from_secs(10));
    assert!(
        lines
            .iter()
            .any(|l| l.contains("info string invalid go command")),
        "info string in {lines:?}"
    );
    assert_eq!(
        Engine::bestmove_count(&lines),
        1,
        "exactly one bestmove in {lines:?}"
    );
    let bestmove = lines
        .iter()
        .find(|l| l.starts_with("bestmove "))
        .expect("a bestmove line");
    let mv = bestmove
        .strip_prefix("bestmove ")
        .expect("prefix checked above")
        .trim();
    assert!(
        STARTPOS_MOVES.contains(&mv),
        "bestmove {mv:?} is a legal startpos move"
    );

    engine.quit();
}

#[test]
fn new_go_discards_stale_result() {
    let mut engine = spawn_engine();
    engine.send("position startpos");
    engine.send("go infinite");
    thread::sleep(Duration::from_millis(300));

    // A new `go` supersedes the running search: the interrupted
    // search's result must be discarded, not printed as a stale
    // bestmove
    engine.send("go depth 1");
    let lines = engine.read_until("bestmove ", Duration::from_secs(10));
    assert_eq!(
        Engine::bestmove_count(&lines),
        1,
        "exactly one bestmove in {lines:?}"
    );
    let info = lines
        .iter()
        .find(|l| l.starts_with("info "))
        .expect("an info line");
    assert!(
        info.contains("depth 1 "),
        "the printed result is the new depth-1 search, not a stale one: {info}"
    );

    // No second bestmove may follow
    thread::sleep(Duration::from_millis(200));
    while let Ok(line) = engine.lines.try_recv() {
        assert!(
            !line.starts_with("bestmove "),
            "unexpected second bestmove: {line}"
        );
    }

    engine.quit();
}

#[test]
fn go_infinite_waits_for_stop_even_after_finding_mate() {
    let mut engine = spawn_engine();
    // Forced mate in 1 (e1e8): search finishes immediately at depth 1,
    // but per UCI spec `go infinite` must not print `bestmove` until `stop`.
    engine.send("position fen 6k1/5ppp/8/8/8/8/5PPP/4R1K1 w - - 0 1");
    engine.send("go infinite");
    thread::sleep(Duration::from_millis(200));

    engine.send("isready");
    let before_stop = engine.read_until("readyok", Duration::from_secs(5));
    assert_eq!(
        Engine::bestmove_count(&before_stop),
        0,
        "go infinite must not emit bestmove before stop: {before_stop:?}"
    );

    engine.send("stop");
    let after_stop = engine.read_until("bestmove ", Duration::from_secs(5));
    assert_eq!(
        Engine::bestmove_count(&after_stop),
        1,
        "stop must flush exactly one bestmove: {after_stop:?}"
    );
    assert!(
        after_stop.iter().any(|l| l == "bestmove e1e8"),
        "expected bestmove e1e8 in {after_stop:?}"
    );

    engine.quit();
}
