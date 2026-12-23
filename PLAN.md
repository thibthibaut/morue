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
      → pulled forward into Phase 4.5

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

## Phase 4.5 — Search strength & draw knowledge (current)

- [x] Transposition table (Zobrist keys, probe/store in negamax + root,
      mate-score normalization, TT move for ordering; persists across
      `go` commands, cleared on `ucinewgame`)
- [x] Killer moves (ply-indexed slots, quiet cutoffs recorded, scored
      between captures and quiet moves)
- [x] Null-move pruning (guards: not in check, depth >= 3, non-pawn
      material, no consecutive nulls; null keys marked on the
      repetition path)
- [x] Draw knowledge: search-path repetition detection + 50-move rule
      + insufficient material (K vs K, KB/KN vs K)
- [x] Validation: 132 unit + 4 e2e + 6 ignored tests, clippy clean;
      Zobrist oracle-checked over 400 random plies; deep mate-in-3
      tests oracle-verified with a python-chess mate solver;
      fixed-depth scores identical to the Phase 4 binary with 45-89%
      fewer nodes; A/B matches vs Phase 4 (movetime results noisy,
      fixed-depth A/B measured separately)
- [ ] Deferred/notes: game-history repetition (needs UCI-layer history),
      50-move wall edge cases (standard engine behavior; match.py never
      claims), phantom ep hashing (safe direction), null-move
      verification search, KING_TABLE endgame conversion (eval work)

## Phase 5 — Neural evaluation (BNN — DRAFT, under discussion; revisit after 4.5)

Binary neural network: binary weights and activations, XNOR+popcount
inference in zero-dep Rust (`u64::count_ones`), weights exported as a
plain bit file. Chosen for inference speed (~BasicEval) and tiny
weights. Training uses the straight-through estimator.

- [ ] Input spec: 12 bitboards × 64 bits (piece placement) + 4
      castling bits = 772 bits, canonicalized to the side-to-move
      perspective (vertical mirror + color swap when Black to move) —
      the net is then exactly color-symmetric, the side-to-move bit is
      implicit, and the output is centipawns from the side to move
- [ ] Binary MLP hidden layers (772 → 1024 → 1024, sign activations);
      each neuron = 2·popcount(XNOR(w, x)) − n + bias, pure integer ops
- [ ] Output: popcount readout — W binary output weights, agreement
      count A ∈ [0, W] maps linearly to centipawns
      (cp = (A − W/2) × SCALE, SCALE ≈ 2, W = 2048 → range ±2048 cp at
      2cp granularity); mate scores stay in the search, never from the
      net; fallback if training struggles: small i8 head
- [ ] `NeuralEval` implementing the `Evaluate` trait (White-perspective
      adapter: negate when Black to move); weights loaded from a plain
      file; bitboard extraction from the 64-square array in ~30 lines
- [ ] Training data: lichess cloud evals (database.lichess.org/#evals)
      — JSONL rows {fen, line, depth, knodes, cp, mate}; cp is
      White-perspective centipawns = our Evaluate signature. Stream +
      sample a subset (1–5M positions), dedup by FEN, keep depth ≥ 30,
      exclude mate rows, clamp cp to the ±2048 readout range; FENs
      have 4 fields — append " 0 1" for our strict from_fen. Commit a
      tiny sampled fixture for reproducible tests; full data gitignored
- [ ] Offline Python training pipeline (uv): FEN → bitboards via
      python-chess, BNN training with straight-through estimator,
      label mapping cp ↔ popcount count
- [ ] Latent-space ES fine-tune: real-valued latent genome, Gaussian
      perturbation, binarize via sign() only for play; fitness = match
      harness (tools/match.py) results; init strategy configurable —
      supervised init from the lichess evals (default) vs
      curriculum-ES from scratch (gremlins → BasicEval → past
      champions → self-play, the no-existing-data track); tiny
      supervised smoke test first to validate the pipeline end-to-end
- [ ] Validation: BasicEval vs NeuralEval head-to-head ELO via the
      match harness; champion ELO tracked across ES generations

## Phase 6 — Publish on lichess

- [ ] lichess-bot wiring, time-control handling, resilience
- [ ] Strength targets set from measured Phase 4/5 results
