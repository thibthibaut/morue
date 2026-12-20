# Morue — engine roadmap

Constraints: zero-dependency engine · original design philosophy (simple,
explicit, offset-based 64-square array) · tests in `main.rs` · validate
against independent oracles (python-chess, CPW) · one commit per phase.
Neural training happens offline in Python; only the forward pass lives in
the engine. The engine binary speaks UCI for local testing and lichess.

## Phase 1 — Basic evaluation behind a trait

- [x] `Evaluate` trait: centipawns from White's perspective
- [x] `BasicEval`: material values + piece-square tables
- [x] Tests: startpos zero, material, mirror symmetry, eval after 1.e4

## Phase 2 — Classic alpha-beta search

- [x] Negamax with alpha-beta pruning
- [x] Move ordering (captures first, MVV-LVA, PV-first across iterations)
- [x] Quiescence search (captures + promotions, in-check evasions)
- [x] Iterative deepening + time management (time limit; `movetime` mapping in Phase 3)
- [x] Validation: mate-in-N tests, tactical positions (all oracle-verified)
- [ ] Optional: transposition table (Zobrist), killer moves, null-move pruning

## Phase 3 — UCI protocol

- [x] UCI loop: `uci` / `isready` / `position` / `go` / `stop` / `quit`
- [x] Coordinate move parsing (e2e4, e7e8q) matched against legal moves
- [x] `bestmove` output
- [x] Validation: python-chess as UCI client (legal moves, score parsing,
      mate scores, terminal positions, depth/movetime/clock limits) +
      end-to-end process tests (handshake, stop, stale-result discard);
      full-game matches stay in Phase 4

## Phase 4 — Early playable milestone

- [x] Full legal games via UCI (BasicEval + alpha-beta) — 50+ games
      refereed by python-chess (tools/match.py), zero illegal moves,
      crashes or timeouts
- [x] Local matches vs baselines (random, greedy) with win rates —
      100% vs random (18/18) and vs greedy (36/36) at 100ms/move, all
      by checkmate; self-play draws by fivefold repetition
- [ ] Optional early lichess deployment via lichess-bot (external tool)

## Phase 5 — Neural evaluation (data + architecture decided when we get here)

- [ ] `NeuralEval` implementing the same `Evaluate` trait
- [ ] Offline Python training pipeline; weights exported as a plain file
- [ ] Research spike: architecture (MLP vs NNUE-style), data source
      (lichess PGNs + results vs Stockfish-labeled)
- [ ] Validation: self-play BasicEval vs NeuralEval strength delta

## Phase 6 — Publish on lichess

- [ ] lichess-bot wiring, time-control handling, resilience
- [ ] Strength targets set from measured Phase 4/5 results
