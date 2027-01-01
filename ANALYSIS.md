# morue loss analysis — loss-driven heuristic discovery

Date: 2027-01-01 (local Mac). Analyst worktree: `/Users/thibaut/ws/morue-analysis` (branch `analysis`).
Engine under test: `/Users/thibaut/ws/morue-main-ref/moruesec` (reference binary, BasicEval = material + Simplified-Eval PSTs + tapered king + count-based bishop pair).
Opponent: Stockfish 19 (`/opt/homebrew/opt/stockfish/bin/stockfish`), UCI_Elo-limited.

> **DATA CAVEAT (added in the independent re-review of the tools-hardening rev):**
> **game_09 hit the 160-ply cap and was adjudicated — NOT a real draw.** All 24
> historical games lack `termination`/`adjudicated` fields and **all historical
> outputs in this PR predate the tooling hardening**, so the old draw/win-rate
> counts include this misclassification: recorded **6W-5L-13D** should be read as
> **6W-5L-12D + 1 adjudicated (game_09)**. See **`games/README.md`** (data-adjacent
> note next to `results.json`) for full details. Historical files are preserved
> as-is, not rewritten.

## 0. Caveats — timing noise (read first)

- The machine is shared: **load average during the match was 15.2–34.1 on 8 cores (mean 20.7)**. Both engines ran single-threaded with `movetime 150ms`; under this load achieved search depth is lower and noisier than on an idle machine. Treat game outcomes as indicative, not precise.
- One timing outlier: game 0, ply 12 (the critical move `c4`) took **0.399 s = 2.7× movetime**.
- All critical-ply analysis below uses **fixed-depth** Stockfish (scan depth 14, confirm depth 18), which is far less sensitive to load than the movetime-limited games themselves.
- SF 19 refuses a static eval when the side to move is in check (`Final evaluation: none (in check)`); 43/230 loss positions (19%) were in-check and are excluded from the static-eval comparison. morue emits a score for them anyway.

## 1. Match results

24 games, `movetime 150ms`, max 160 plies, morue color alternating. FENs: 12 spread from `/tmp/book_exits.fen` (50), 12 from `tools/endgame_suite.fen` (52; 3 dead-draw FENs skipped). 4 games per suite vs SF 2500, 8 vs SF 1800.

| cut | W | L | D |
|---|---|---|---|
| **total** | **6** | **5** | **13** |
| vs SF 1800 | 5 | 3 | 8 |
| vs SF 2500 | 1 | 2 | 5 |
| book exits (midgame FENs) | 3 | 5 | 4 |
| endgame suite | 3 | 0 | 9 |

All 5 losses came from book-exit midgames. The endgame suite produced no losses (3W 9D) — but note the suite is mostly theoretically-drawn material, so "no losses" is partly suite composition, not proof of endgame strength. Every game saved as PGN in `games/`, results + per-move wall times in `games/results.json`.

## 2. Per-loss critical positions

Method: for each loss, step through morue's plies; at each, compare SF's best move (depth 14 scan, depth 18 confirm) with the eval after morue's actual move; first ply with swing > 100 cp is the critical ply. Static evals: `moruesec --eval` vs SF `eval` (both White-perspective cp).

| # | suite / Elo | morue | ply | critical FEN | morue move | SF best | swing (cp, d18) | morue static | SF static | diff | class |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | book / 2500 | W | 12 | `rnbq1rk1/pp2bppp/8/3pQ3/P7/1N6/1PP2PPP/R1B1KB1R w KQ - 4 7` | c4 | Qh5 | **673** | 0 | -64 | +64 | **king-safety eval blindness + horizon** (Ke1 uncastled; c4 opens lines; timing outlier 0.399s) |
| 2 | book / 2500 | W | 46 | `6k1/2B5/3P1n2/6bp/1r2pp2/7P/P1RN2PK/8 w - - 5 24` | Rc5 | Rc4 | **201** | +101 | +85 | +16 | **endgame misunderstanding** (rook activity; static evals agree — search-level) |
| 4 | book / 1800 | W | 8 | `2r4r/pp1b3p/3Qp3/1k1p2P1/3PN2b/3q4/P4P1P/R4RK1 w - - 7 5` | Qxd7+ | **Rab1!** | **246** | **-285** | **+286** | **-571** | **eval misjudgment (material overvaluation + king-exposure blindness) + missed tactic** |
| 6 | book / 1800 | W | 0 | `3qr1k1/3bppb1/3p2p1/ppr3B1/2nNPQ1P/1B3P2/PPP5/1K1R3R w - - 0 1` | h5 | Qg3 | **118** | +75 | +49 | +26 | **tactical miss (horizon)**: ...f6 kick + ...Rxh5 wins the pawn |
| 11 | book / 1800 | B | 5 | `r5k1/ppp3b1/6R1/3n4/3P4/8/PP3PPP/5RK1 b - - 0 3` | Nf4 | Re8 | 90–108 | +160 | +36 | +124 | **endgame eval misjudgment** (material overvaluation) + tactical (Rg4 tempo on knight) |

### Case studies

- **Game 4 (biggest single signal).** Position: black king advanced to b5, black Qd3+Bh4 battery, white Qd6+Ne4. morue's static eval decomposes exactly as **material -340 (black's extra bishop) + PST +95 + bishop-pair -40 = -285** — morue thinks it is *losing*. SF static says **+286**, and at depth 20 SF finds **Rab1! +974**: Rb1 traps the black queen (Rb1 Qxb1 Rxb1 wins Q for R). morue, believing it was losing, played the desperation check Qxd7+ (+634 after) and went on to lose. Two failures stack: (a) static eval blind to king exposure/attacking chances (black Kb5 costs morue only ~40 cp via the king PST) and dominated by raw material; (b) search missed a 2-ply queen trap at 150 ms under load.
- **Game 0.** White king stuck on e1 (uncastled, queens on). morue static = **0.00 (dead equal)**; SF -64. morue played c2-c4, opening lines toward its own king; SF eval after = **-744** (swing 673 cp at d18). Later in the same game morue's eval sat around **-150 while SF saw -837** (cluster `3b1r1k/5q1P/2Qp2r1/3Pp3/...`: black Qf7+Rh6+g3-pawn storm vs Kb1 — a square morue's king PST actually *rewards* at +30). morue never understood it was lost.
- **Game 2.** Endgame (15 pieces, non-pawn material 2300 < morue's own 2400 king-taper cap). Static evals agree (+101 vs +85) — this is a **search/positional** failure, not static: Rc4! forces ...Rxc4 Nxc4 (trading rooks while ahead with the d6 passer + Bc7) for +169, while passive Rc5 allows ...Bh4! counterplay (-32). morue's ROOK_TABLE is nearly flat (±5–10 cp) with no open-file/activity term, so Rc4 and Rc5 are statically identical.
- **Game 6.** morue's *first* move from the book exit: h4-h5?? hangs the pawn to the 2-ply sequence ...f6 (kicking Bg5) Bh4 ...Rxh5. Swing 118 cp, static evals agree (+75 vs +49) — a pure **horizon miss** at shallow depth, with no pawn-safety term to discourage the push.
- **Game 11.** Endgame (16 pieces, npm 2150), morue black. morue static **+160** (white's 3-pawn material edge counted at full value) vs SF **+36** — morue overvalues material by ~124 cp while black's Bg7+Nd5+Ra8 are active. morue then played Nf4?? allowing Rg4 with tempo on the knight (swing ~90–108 cp, borderline at d18).

## 3. Static eval comparison: morue `--eval` vs SF `eval`

230 positions from the 5 losses (all morue-to-move plies + critical FENs); 187 compared, 43 in-check excluded (SF returns none). diff = morue − SF, cp, White perspective. Full data: `analysis/eval_compare.json`, `analysis/eval_compare.md`.

- **Overall: mean diff +64.5 cp, MAE 279 cp, range [-734, +720].** morue's handcrafted eval disagrees with SF's NNUE by ~280 cp on average on these positions.
- Biggest bucket means (n ≥ 4; **caveat: sample is loss positions only, so signs are confounded by game outcome — use magnitudes + case studies, re-measure on a neutral sample before tuning**):

| bucket | n | mean diff (cp) |
|---|---|---|
| middlegame phase | 81 | +229 |
| endgame phase | 106 | -61 |
| queens on board | 112 | +206 |
| no queens | 75 | -147 |
| white king exposed (crude feature) | 5 | **+387** |
| white advanced passer (rank 6+) | 67 | +248 |
| black isolated pawns | 20 | +289 (sign inconsistent with naive expectation — do not act without neutral re-measurement) |
| side to move | — | confounded: positions collected only on morue's turn, so this bucket = morue's color, not tempo |

- Top individual disagreements (all from lost games; FENs in `analysis/eval_compare.json`):

| diff (cp) | morue | SF | position content |
|---|---|---|---|
| -734 | -755 | -21 | `rr3bk1/5p1p/6p1/n2qp3/2P1P3/4B3/P1N3PP/1R3R1K w - - 0 6` — black up ~800 material but pieces uncoordinated; morue counts material, SF sees dynamic equality |
| +720 | +980 | +260 | `r5k1/ppp3b1/4Rnp1/3Q4/3P4/8/PP3PPP/5RK1 b - - 0 2` — white up ~950 material; morue ≈ face value, SF discounts defender's active pieces |
| +687 | -150 | -837 | `3b1r1k/5q1P/2Qp2r1/3Pp3/8/P5p1/2P4R/1K5R w - - 0 29` — black Q+R+g3 pawn storm vs Kb1; **morue underestimates a direct king attack by ~690 cp** (5 near-identical positions from game 0, diffs +586..+687) |
| -608 | +48 | +656 | `4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8 b - - 0 45` — endgame: white f6 passer + active rooks vs R+B; **morue undervalues passer + rook activity by ~600 cp** |

Mechanism confirmed by exact replication of `src/eval.rs` in `tools/decompose_eval.py` (matches `moruesec --eval` on all 5 critical FENs): morue's eval = material (P100 N320 B330 R500 Q900) + PST + tapered king + flat 40 cp count-based bishop pair. **There is no king-safety, passed-pawn, pawn-structure, rook-activity, or mobility term.** The middlegame king PST spans only ~80 cp (best +30 on g1/b1, worst -50) and the endgame table ~10 cp — versus observed king-related eval errors of 300–690 cp.

## 4. Prioritized heuristic hypotheses

Each hypothesis lists the concrete term/guard, supporting positions, and expected magnitude. Ordered by expected impact.

### H1 — King-safety / king-danger term (highest priority)
- **Term:** penalty = f(pawn-shield squares missing around king, open/semi-open files toward king, number of enemy Q/R/B within striking distance, king uncastled/in center while queens on), tapered by phase (large in middlegame, ~0 in bare endgames). Scale 50–300 cp. Also make the MG king PST shield-aware so it stops *rewarding* tactically unsafe back-rank squares (currently Kb1 = +30).
- **Evidence:** game 0 (`rnbq1rk1/pp2bppp/8/3pQ3/P7/1N6/1PP2PPP/R1B1KB1R w KQ - 4 7`, Ke1, morue 0.00 vs SF -64, then c4?? → -744, swing 673; later -150 vs -837 on `3b1r1k/5q1P/2Qp2r1/3Pp3/8/P5p1/2P4R/1K5R w - - 0 29`); game 4 (`2r4r/pp1b3p/3Qp3/1k1p2P1/3PN2b/3q4/P4P1P/R4RK1 w - - 7 5`, black Kb5, static diff -571); buckets: white-king-exposed +387 (n=5), queens-on +206 vs queenless -147, middlegame +229 vs endgame -61.
- **Expected effect:** avoids opening lines toward an uncastled king (game 0), correctly values attacking chances against advanced kings (game 4), stops eval collapse blindness in lost attacks.

### H2 — Piece-activity terms / material reweighting (material is not face value)
- **Term:** bonuses for active pieces — rook on open file / 7th rank / behind own passed pawn, bishop on long diagonal, knight on outpost, queen activation; alternatively scale material values by phase and piece activity. Add a search guard: **when ahead, prefer trades** (game 2's Rc4! Rxc4 Nxc4 pattern).
- **Evidence:** game 11 (`r5k1/ppp3b1/6R1/3n4/3P4/8/PP3PPP/5RK1 b - - 0 3`, morue +160 vs SF +36, diff +124); game 2 (`6k1/2B5/3P1n2/6bp/1r2pp2/7P/P1RN2PK/8 w - - 5 24`, Rc5?? vs Rc4!, swing 201, static evals agree — ROOK_TABLE flat); top disagreements `r5k1/ppp3b1/4Rnp1/3Q4/...` (+980 vs +260) and `rr3bk1/5p1p/6p1/n2qp3/...` (-755 vs -21): morue prices material at face value in both directions, erring ~700 cp when activity differs from material.
- **Expected effect:** better endgame conversion and defense; fewer passive-rook choices.

### H3 — Passed-pawn term with context (rank-scaled, blockade/capture-aware)
- **Term:** passed-pawn bonus by rank (e.g. 10/20/40/80 cp on ranks 4/5/6/7) gated on "not blockaded, not capturable next move"; plus rook-behind-own-passer bonus. Replace the flat PAWN_TABLE rank bonuses (+50 for any rank-7 pawn, passed or not) or subtract them when the pawn is not a real passer.
- **Evidence:** endgame disagreement `4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8 b - - 0 45` (morue +48 vs SF +656, diff -608 — white f6 passer + rooks); game 2 (d6 passer decisive); bucket white-advanced-passer +248 (n=67, sign confounded — re-measure on neutral sample).
- **Expected effect:** correct endgame evaluation of passers; stops overvaluing blocked/advanced pawns in middlegames.

### H4 — Pawn-safety term + search horizon guards
- **Term/guard:** (a) static penalty (~30–50 cp) for an advanced pawn that is undefended and attacked by an enemy major piece ("hanging pawn"); (b) search: check extensions in the main search and a minimum completed-depth floor before accepting a best move under movetime pressure (iterative deepening exists — don't let a load spike truncate depth 1–2).
- **Evidence:** game 6 (`3qr1k1/3bppb1/3p2p1/ppr3B1/2nNPQ1P/1B3P2/PPP5/1K1R3R w - - 0 1`, h5?? allows ...f6 kick + ...Rxh5, swing 118, first move of the game); game 11 (Nf4?? allows Rg4 tempo, swing ~100); game 0's critical move took 2.7× movetime under load.
- **Expected effect:** fewer one-move pawn hangs and tempo losses at shallow depth.

### H5 — Bishop-pair bonus: make it color-complex-based and phase-scaled (low priority)
- **Term:** award the +40 cp only for opposite-colored bishops (currently any 2 bishops, including same-colored promotion pairs); consider scaling up in open/endgame positions.
- **Evidence:** game 4 decomposition (flat -40 for black's pair regardless of position); bucket black-pair-only +109 (n=23, noisy).
- **Expected effect:** small; correctness fix more than strength.

### H6 — Process: re-measure under controlled conditions (not an eval term)
- Load mean 20.7 on 8 cores invalidates fine-grained movetime conclusions; one 2.7× outlier. Re-run the critical positions at **fixed depth** (e.g. morue `go depth 10/12`) for clean before/after measurement of any heuristic change, and re-run the eval comparison on a **neutral position sample** (not just losses) to de-confound bucket signs. Note 19% of loss positions were in-check, where SF refuses a static eval but morue emits one — decide whether morue's eval should be check-aware.

## 5. Reproduction

- `tools/play_and_save.py` — game runner (UCI, PGN save, per-move wall times, load sampling, results.json checkpointing).
- `tools/analyze_losses.py` — critical-ply detection (SF d14 scan / d18 confirm, swing > 100 cp) + static evals + position dumps.
- `tools/make_report.py` — classification table (`analysis/losses.md`).
- `tools/eval_compare.py` — morue `--eval` vs SF `eval` batch comparison with feature bucketing (batch mode; SF in-check positions return none).
- `tools/decompose_eval.py` — exact Python replica of `BasicEval` (verified equal to the binary on all critical FENs) splitting material / PST / bishop-pair / king-taper.
- Data: `games/*.pgn`, `games/results.json`, `analysis/analysis.json`, `analysis/eval_compare.json`, `analysis/critical_fens.txt`, `analysis/loss_positions.fen`.
