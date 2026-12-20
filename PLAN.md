# Morue — engine roadmap

Constraints: zero-dependency engine · original design philosophy (simple,
explicit, offset-based 64-square array) · tests in `main.rs` · validate
against independent oracles (python-chess, CPW) · one commit per phase.
Neural training happens offline in Python; only the forward pass lives in
the engine. The engine binary speaks UCI for local testing and lichess.

## Phase 1 — Basic evaluation behind a trait

- [ ] `Evaluate` trait: centipawns from White's perspective
- [ ] `BasicEval`: material values + piece-square tables
- [ ] Tests: startpos zero, material, mirror symmetry, eval after 1.e4

## Phase 2 — Classic alpha-beta search

- [ ] Negamax with alpha-beta pruning
- [ ] Move ordering (captures first, MVV-LVA)
- [ ] Quiescence search (captures only)
- [ ] Iterative deepening + time management (`movetime`)
- [ ] Validation: mate-in-N tests, tactical positions
- [ ] Optional: transposition table (Zobrist), killer moves, null-move pruning

## Phase 3 — UCI protocol

- [ ] UCI loop: `uci` / `isready` / `position` / `go` / `stop` / `quit`
- [ ] Coordinate move parsing (e2e4, e7e8q) matched against legal moves
- [ ] `bestmove` output
- [ ] Validation: automated games vs python-chess baselines

## Phase 4 — Early playable milestone

- [ ] Full legal games via UCI (BasicEval + alpha-beta)
- [ ] Local matches vs baselines (random, greedy) with win rates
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
