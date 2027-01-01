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

## License

Copyright (C) 2026 Thibaut Vercueil

morue is free software licensed under the **GNU Affero General Public
License v3.0** (AGPL-3.0-only) — see [LICENSE](LICENSE) for the full
text. In short: you can use, modify, and redistribute it freely,
including over a network (e.g. as a lichess bot), provided derivatives
are shared under the same license and source changes are published.

The engine borrows *ideas* (never code) from other open-source engines;
algorithms themselves are not copyrightable, but if you reuse morue's
code, the AGPL terms apply.

## Project philosophy (binding for all changes)

- **Simple, explicit, readable code.** Small focused functions; comments
  explain *why*, not *what*. If a change needs hundreds of lines of
  machinery, it must justify itself with measured strength evidence.
- **Offset-based 64-square array board** (a1=0). No bitboards in the
  engine core. Zero dependencies (std only).
- **Eval-first heuristic learning.** Prefer small, well-calibrated eval
  terms with measured feedback over search machinery. Search techniques
  must prove strength conversion in gates before merging — node savings
  alone have repeatedly failed to convert (see EXPERIMENTS.md E3).
- **Calibrated over hand-picked.** Weights come from measurement
  (screens, tuning), not intuition; hand-picked terms have repeatedly
  missed their targets (E5).
- **Every change is pre-registered, measured on the canonical panel
  (METRICS.md), adversarially reviewed, and logged** in EXPERIMENTS.md +
  experiments/metrics.csv. Negative results are kept and published.
- Tests live in src/main.rs; strict clippy (no unwrap/panic outside
  tests). Simplicity is a merge criterion, checked at review time.
- **Minimum dynamic allocation — zero in hot paths if possible.** Stack
  allocation where possible: fixed-capacity arrays with length counters
  instead of `Vec` in move generation, attack detection, and the search
  path (current hotspots: `Vec<Move>` per generated move list and the
  `Vec<u64>` repetition path pushed per node — see EXPERIMENTS.md
  allocation audit). One-time allocations (TT, UCI channel) are
  acceptable; per-node heap allocation is not, unless measured
  justification exists.
