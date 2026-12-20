[![Rust](https://github.com/thibthibaut/morue/actions/workflows/rust.yml/badge.svg)](https://github.com/thibthibaut/morue/actions/workflows/rust.yml)

# MORUE

A chess engine and chess AI written in Rust (Work in progress)

## Getting started

```bash
cargo run
```

This starts the engine in [UCI](https://en.wikipedia.org/wiki/Universal_Chess_Interface)
mode: it reads commands on stdin and answers on stdout, so any UCI GUI
or bot (including lichess-bot) can drive it. Try it by hand:

```
uci
isready
position startpos moves e2e4 e7e5
go depth 5
quit
```

`go` supports `depth N`, `movetime N` (milliseconds), `infinite`
(search until `stop`) and clock parameters (`wtime`/`btime`, simple
time allocation). Run `cargo run -- --demo` instead for a one-shot
demo of the move generator, evaluation, search and perft.

## Development

```bash
cargo test           # unit tests + end-to-end UCI tests
cargo clippy         # lint (strict: no unwrap/panic outside tests)
```

The engine has zero dependencies. See PLAN.md for the roadmap.

`tools/match.py` plays full matches against baselines (random,
greedy material-grabber, or the engine itself) with python-chess as
the referee — every move validated, games ended by the rules:

```bash
cargo build --release
uv run --with python-chess tools/match.py --engine target/release/moruesec --opponent greedy --games 8
```
