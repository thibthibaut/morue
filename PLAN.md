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
- [x] Optional: transposition table (Zobrist), killer moves, null-move pruning
      (done in Phase 4.5 below)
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

## Phase 5 — Heuristic Learning evaluation (pivot: BNN killed)

Rationale: after reading "Beating Neural Nets with Code"
(trinkle23897.github.io/beating-neural-nets), we drop the BNN/ES plan.
Heuristic Learning (HL) = the feedback signal edits the evaluation
**code** directly (no neural net, no gradient descent); the coding
agent is the intelligence source. morue's simple, explicit eval code
(Piece-Square Tables + material in `eval.rs`) is exactly the kind of
policy HL edits well. Strength evidence so far: Phase 4.5 search
improvements (TT/killers/null-move) left fixed-depth scores identical
to Phase 4 — the eval, not the search, is the bottleneck.

**All experiments are logged in EXPERIMENTS.md (+ experiments.jsonl
machine-readable mirror) — required reading for the planned HL paper.**

Measurement loops:
- **Fast loop (dense, cheap, on pookie)**: held-out MAE of BasicEval
  vs lichess cloud-eval cp labels + worst-error inspection → heuristic
  backlog. Both are White-perspective centipawns, so the comparison is
  direct.
- **Slow loop (ground truth, periodic)**: winrate vs Stockfish at
  fixed skill levels (~/bin/sf on pookie, Stockfish 19) + gremlin
  matches via tools/match.py.
- **Ship rule**: an eval edit stays only if held-out MAE improves AND
  slow-loop winrate does not regress.

- [x] Baseline measurement (DONE on pookie, commit 7484ecb binary):
      streamed the full 21 GiB lichess_db_eval.jsonl.zst (418,731,891
      rows, 60.9M qualified), reservoir-sampled 60k, split by
      md5(fen)%5==0 → 47,948 dev / 12,052 heldout, then cleaned:
      see hygiene rules below. Pipeline: sample on pookie
      (~/hl_measure.py, pure stdlib) → clean locally
      (`uv run --with python-chess`, legality oracle) → MAE on pookie
      (`moruesec --eval` batch mode).
- [x] Data hygiene rules (discovered empirically, all verified against
      the raw dump):
      1. label = deepest eval entry with a "cp" key, depth >= 30
      2. exclude "mate"-key labels
      3. exclude |cp| > 2000 — the dump encodes forced mates as
         cp=±20000 AND tablebase/forced wins as large cp (15265,
         10038, even -6004 on lines that deeper entries prove as
         mate); a static eval cannot express them. Post-filtering the
         reservoir sample is statistically valid (unbiased subsample).
      4. exclude statically illegal positions (python-chess
         is_valid(): fantasy analysis-board FENs, bad castling
         rights, too many pieces) — ~0.6% of sample
      5. residual noise accepted: statically-legal but absurd
         positions (~1-4%, e.g. color-swapped setups with sf=0
         labels). The sample is FIXED, so MAE stays comparable
         across eval edits; triage fantasy FENs manually in the
         worst-error backlog. Material-vs-label mismatch is NOT a
         junk filter (real tactics compensate material).
- [x] **BASELINE (commit 7484ecb, BasicEval): held-out MAE = 140.3 cp**
      (n=11,694; median 81, p90 350, max 3325). Dev MAE = 139.6 cp
      (n=46,553) — splits agree, sample is representative.
      By piece count: >=20 pieces 123.1 cp, 10-19 pieces 142.8 cp,
      **<10 pieces 160.5 cp (endgames are the weakest — first
      heuristic target: king activity, passed pawns, tapered eval)**.
      Logs on pookie: ~/mae_heldout_baseline.log, ~/mae_dev_baseline.log.
      Note: MAE has an irreducible floor — labels come from depth-30+
      search (tactics), our output is static; the metric is a
      directional proxy, not an absolute target.
- [x] Fast loop iteration 1..N: pick worst-error category from the
      backlog, edit eval.rs (e.g. tapered PSTs, king safety terms,
      bishop pair, passed pawns), re-measure held-out MAE, keep or
      revert per ship rule. Log each experiment (change, MAE before/
      after) in this section.
      → RUNNING as batch experiments E1/E2/E3; all results in
      EXPERIMENTS.md + experiments.jsonl. Merged so far: H1 tapered
      king PST (bb4e21b), E2-a bishop pair +40 (32e4ae1). Rejected:
      H2 passed pawns, E2-b pawn shield, E2-c doubled/isolated,
      E2-d rook open file. E3 = search-algorithm batch (LMR,
      aspiration windows, correction histories) — pre-registered in
      BASELINE_E3.md.
- [x] Slow loop: baseline winrate vs Stockfish at fixed movetime via
      tools/match.py; re-run periodically and after each accepted
      fast-loop change.
      → Protocol: SF19 limited via UCI_Elo (--opponent-elo, NOT Skill
      Level), book-exit paired starts + Syzygy TB adjudication.
      Standard gate TC raised 100ms → 200ms on 2026-12-31 (gains
      were invisible at 100ms). Rating/time-scaling baseline run
      2026-12-31 on pookie: ~/hl-logs/baseline_2026-12-31.log.
- [ ] E3 search-algorithm batch (pre-registered in BASELINE_E3.md):
      LMR, aspiration windows, correction histories — 3 parallel
      subagents, 200ms gates, H1-style acceptance rule.
- [ ] Deferred (discussed, not now): --bench forward-pass
      microbenchmark gate; harness upgrades (--jobs parallel games,
      two-binary mode, fixed-depth games, ELO with confidence
      intervals); increment-aware time management (winc/binc ignored
      in parse_go); BNN dimension sizing (moot — BNN killed).

Rejected alternatives (discussed, kept for the record): binary neural
network eval with XNOR+popcount inference; evolution strategies (ES)
vs genetic algorithms (GA) for weight search — ES in latent space was
 favored for real-valued genomes but moot now; fully binary input
stack of bitboards; supervised-only vs full-RL training data. The
lichess cloud-eval dataset is retained as the fast-loop label source.

## Phase 6 — Publish on lichess

- [ ] lichess-bot wiring, time-control handling, resilience
- [ ] Strength targets set from measured Phase 4/5 results
