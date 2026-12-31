# E4-c LOG — SEE (static exchange evaluation) for capture ordering (+ quiescence pruning)

- Worktree: `/Users/thibaut/ws/morue-e4c` (branch `e4-c`), base main @ ebfe1bd
- Date: 2026-12-31. Implementer: E4-c subagent. Status: **uncommitted diff, not pushed** (per rules).
- Pre-registration: `BASELINE_E4.md` §E4-c (read-only copy at `/Users/thibaut/ws/morue/BASELINE_E4.md`;
  **the file was NOT present in this worktree** — only `BASELINE_E3.md` was. Nothing outside this
  worktree was modified. Same situation as sibling e4b reported.)
- **Target (pre-registered, fixed):** fixed-depth bench nodes **−10% or more @d8** vs reference.
- **Guards:** oracle suite unchanged (any mate/stalemate oracle failure REJECTS the pruning variant
  V2 → fall back to V1); `src/eval.rs` untouched; score deltas flagged if >50cp on any bench
  position; perft unaffected (movegen untouched); unit tests for SEE in `src/main.rs` incl. pins /
  check-evasion assumptions; quiescence in-check behavior unchanged; per-position nodes+scores at
  d6/d7/d8 for both variants.

## Result summary (TL;DR)

**KEEP — target met decisively by V2** (SEE ordering + quiescence pruning of SEE<0 captures,
pre-registered variant), all guards green:

- Bench total nodes @d8: **20,270,216 → 9,252,905 = −54.4%** (target −10%). @d7 −32.2%, @d6 −43.7%.
- **V1** (SEE ordering only, the fallback): @d8 **−6.6%** — **misses the target** (mixed per
  position: tactical −18.3%, bookexit2 −17.6%, but kiwipete **+4.8% worse**). Reported honestly.
- **V2b** (gene variant: prune SEE≤0 instead of SEE<0): @d8 −57.1%, but starts drifting
  (kiwipete d7 bestmove changes, bookexit1 d7 +10cp) — measured, not recommended (see below).
- Score-delta guard: V1 **0cp everywhere** (scores+bestmoves byte-identical to reference on all
  21 cells); V2 **≤5cp, bestmoves identical on all 21 cells**; V2b ≤10cp with one bestmove change.
  No >50cp flag anywhere.
- Oracle suite: **148 passed / 0 failed** (+6 ignored slow perft, all passing when run) + **4/4**
  UCI integration tests — includes all pre-existing mate-in-N, stalemate, quiescence and perft
  oracles, unchanged and green **for V1, V2 and V2b**. clippy clean. eval.rs untouched.
- Self-play vs greedy: **V2 8W 0D 0L**, **V1 8W 0D 0L** (all checkmates, no errors).

## Design and why

MVV-LVA orders captures by victim/attacker ranks only; it cannot know that Qxd5?? loses the queen
to Rxd5. SEE (the swap algorithm) computes the material outcome of the whole exchange sequence on
the target square assuming both sides recapture optimally, least-valuable-attacker first, with each
side free to stop the sequence (stand pat). Ordering captures by SEE puts genuinely winning
captures first; pruning SEE<0 captures in quiescence (≈92% of nodes per PERF-1) skips subtrees
that would only be refuted anyway.

Implementation:

- **New module `src/see.rs`** — `static_exchange_evaluation(board, m) -> i32` (centipawns from the
  capturer's perspective). Works on a **scratch copy of the 64-square array**: each recapture
  vacates its origin square (uncovering x-ray sliders behind it) and lands on the target square;
  attackers are re-scanned after every capture, so x-rays are handled exactly. `gain[d]` holds the
  net result of the sequence truncated after the capture at depth d from that capturer's
  perspective; a backward pass `gain[d-1] = -max(-gain[d-1], gain[d])` models each side's
  stand-pat option (minimax over the real capture sequence). Own SEE piece values
  (100/320/330/500/900/20_000) are defined in see.rs, **not** imported from eval (the search must
  not couple to the eval's scale, per the `piece_rank` convention). Bounded loop (≤63 captures)
  so an absurd FEN with >32 pieces cannot overflow the gain array (from_fen does not validate
  piece counts; no panics in non-test code).
- **`src/board/mod.rs` refactor (behavior-preserving)**: the attack-scan body of
  `Board::attackers_to` / `first_piece_on_ray` was extracted into free functions
  `attackers_to_in(pieces, square, color)` / `first_piece_on_ray_in(pieces, square, step)` taking
  an arbitrary square array, so SEE can scan its scratch board with the *same* attack detection
  (single implementation, no duplicated attack logic). `Board::attackers_to` is now a one-line
  wrapper. Verified by the existing `test_attackers_to` / `test_attack_boundaries` /
  `test_is_square_attacked` tests and by a byte-identical baseline bench after the refactor.
- **V1 — `move_score` capture band** (src/search.rs): captures are scored
  `1000 + (see/10).clamp(-44, 44) + (10*victim - attacker)/10`. SEE (always a multiple of 10) is
  the primary key, scaled into a sub-band; the old MVV-LVA term (scaled to 0..=5) breaks ties
  inside equal SEE buckets. Bands become: capture-promotions 1057..=1155 > captures 956..=1049 >
  killers 500 > promotions 101..=106 > quiets 0 — the pre-existing band separations are preserved
  by construction (band width 94 < 101). Applied everywhere `move_score` is used (root, negamax,
  quiescence). Main-search capture *pruning* is NOT pre-registered and was not done.
- **V2 — quiescence pruning** (src/search.rs, `!in_check` branch only): after
  `generate_legal_captures()`, `moves.retain(|m| m.promotion().is_some() || see(b, m) >= 0)`;
  if everything was pruned, return alpha (stand pat — legal moves exist, so not a stalemate; the
  exact stalemate check on the unpruned list is preserved above). **Promotions are always kept**:
  SEE counts captured material only and is blind to the promotion gain (a capture-promotion can
  look losing while actually winning — see test_see_capture_promotion). **The in-check branch is
  untouched**: all evasions are searched regardless of SEE.
- **Modeled assumptions (documented in see.rs module docs and pinned by tests):**
  - *Pins are ignored* — a pinned piece still counts as an attacker, so SEE is conservative
    (can undervalue a capture whose only defender cannot legally recapture). Recapture legality is
    never checked. → `test_see_ignores_pins`.
  - *The king is just a 20_000-value attacker* — king captures of defended squares model as
    catastrophic (matching reality: such moves are illegal and never reach SEE from a legal move
    list); king captures of undefended squares score correctly. → `test_see_king_captures`.
  - *Mid-sequence pawn recaptures on the promotion rank promote to a queen*; the initial move's
    promotion is exact. En passant is handled for the initial capture (victim pawn behind the
    target square, removed from the scratch board so it cannot block a ray); no ep can arise
    mid-sequence. → `test_see_en_passant`, `test_see_capture_promotion`.
  - *Check evasions*: SEE says nothing about checks; quiescence in-check behavior is deliberately
    unchanged (all legal evasions searched) → `test_search_quiescence_in_check_keeps_losing_capture_evasion`.
- **State hygiene**: SEE is stateless (no tables), so there is nothing to reset on `ucinewgame`;
  the TT-clear pattern is unaffected.

## Genes and variants measured

| variant | ordering | quiescence pruning | threshold | promotions kept |
|---|---|---|---|---|
| V1 (fallback) | SEE in `move_score` everywhere | none | — | — |
| **V2 (recommended, pre-registered)** | SEE in `move_score` everywhere | yes, `!in_check` only | prune SEE < 0 (keep ≥ 0) | yes |
| V2b (gene: threshold) | SEE in `move_score` everywhere | yes, `!in_check` only | prune SEE ≤ 0 (keep > 0) | yes |

V2b is the pre-registered threshold gene ("SEE < 0 vs SEE <= 0"). No other genes were swept:
V2 met the target by 5x, so the SEE→band mapping and promotion handling were left at their
designed values.

## Verification

### Reference validity spot-check

Built this worktree **unmodified** first and benched it against
`/Users/thibaut/ws/morue-main-ref/moruesec`: node counts, scores and bestmoves **byte-identical at
d6/d7/d8 on all 7 positions** (full sweep, not just a spot-check). Reference totals: d6 1,492,019 /
d7 5,574,761 / d8 20,270,216 — these match sibling e4b's independently measured reference column
exactly (cross-validation). The reference is valid.

### Tests and clippy (final code = V2)

- `cargo test --release`: **148 passed, 0 failed, 6 ignored** in src/main.rs (baseline was 139+6;
  **9 new SEE tests**) + **4/4** in tests/uci_cli.rs. The 6 ignored slow perft tests were also run
  explicitly (`cargo test --release -- --ignored`): **6/6 pass**. All pre-existing oracles
  (mate-in-one/two/deep, stalemate at horizon, terminal positions, quiescence poisoned capture,
  quiet evasions in check, fifty-move, perft + perft-stats) unchanged and green — for V1, V2 and
  V2b alike (each variant was built and tested before measuring).
- `cargo clippy --release --all-targets`: **clean** (0 warnings, 0 errors).
- New unit tests in `src/main.rs`: `test_see_queen_takes_defended_pawn` (Qxd5?? Rxd5 = −800 vs
  undefended +100), `test_see_hanging_queen` (+900), `test_see_exchange_sequence`
  (R×p, R×R, N×R = +100), `test_see_defender_stands_pat` (backward-pass stand-pat: Rxd5 = +100
  although the "defending" queen recapture loses to Bxd5), `test_see_en_passant` (+100 clean, 0
  with recapture), `test_see_king_captures` (+100 undefended; −19,900 defended, modeling pinned),
  `test_see_capture_promotion` (+500 undefended — promotion gain invisible; −400 defended),
  `test_see_ignores_pins` (−800 where reality is +100; documented blind spot), and
  `test_search_quiescence_in_check_keeps_losing_capture_evasion` (after Nf7+ the ONLY legal
  evasion is Rxf7 with SEE −180; search must not report a phantom mate — verified with
  python-chess that f8f7 is the only legal move and that White has no mate in one). All expected
  values hand-computed and cross-checked against python-chess legality.
- `src/eval.rs` untouched (`git diff --stat`: only `src/board/mod.rs`, `src/main.rs`,
  `src/search.rs`, new `src/see.rs`).
- Perft unaffected: movegen untouched; all 16 perft/perft-stats tests pass (10 default + 6
  ignored-run).

### Fixed-depth bench vs reference (the decision metric)

Command (from the worktree; `uv` per repo rules; `bench` sends `ucinewgame` per position):

    ~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine <binary> --depth {6,7,8}

Node counts are deterministic and contention-immune (verified: independent re-runs reproduce
every count exactly); **nps columns are recorded but flagged NOISY** (siblings building
concurrently) and were not used for any decision.

**d6** (reference total 1,492,019)

| position | ref nodes | V1 | Δ | V2 | Δ | V2b | Δ |
|---|---|---|---|---|---|---|---|
| startpos | 63,444 | 61,072 | −3.7% | 56,970 | −10.2% | 55,956 | −11.8% |
| kiwipete | 780,305 | 666,319 | −14.6% | 352,059 | −54.9% | 301,581 | −61.4% |
| bookexit1 | 224,920 | 217,963 | −3.1% | 170,389 | −24.2% | 178,066 | −20.8% |
| bookexit2 | 209,849 | 185,987 | −11.4% | 141,300 | −32.7% | 124,561 | −40.6% |
| krk (d5, mate) | 15,438 | 15,438 | 0% | 15,438 | 0% | 15,438 | 0% |
| pawn_endgame | 2,311 | 2,311 | 0% | 2,311 | 0% | 2,311 | 0% |
| tactical | 195,752 | 170,345 | −13.0% | 101,905 | −47.9% | 99,930 | −49.0% |
| **TOTAL** | **1,492,019** | **1,319,435** | **−11.6%** | **840,372** | **−43.7%** | **777,843** | **−47.9%** |

**d7** (reference total 5,574,761)

| position | ref nodes | V1 | Δ | V2 | Δ | V2b | Δ |
|---|---|---|---|---|---|---|---|
| startpos | 600,631 | 593,205 | −1.2% | 565,010 | −5.9% | 556,804 | −7.3% |
| kiwipete | 2,478,141 | 2,320,027 | −6.4% | 1,505,778 | −39.2% | 1,272,858 | −48.6% |
| bookexit1 | 909,389 | 890,924 | −2.0% | 793,745 | −12.7% | 573,675 | −36.9% |
| bookexit2 | 717,059 | 669,412 | −6.6% | 337,063 | −53.0% | 317,730 | −55.7% |
| krk | 15,438 | 15,438 | 0% | 15,438 | 0% | 15,438 | 0% |
| pawn_endgame | 4,176 | 4,176 | 0% | 4,176 | 0% | 4,176 | 0% |
| tactical | 849,927 | 726,066 | −14.6% | 558,035 | −34.3% | 518,034 | −39.0% |
| **TOTAL** | **5,574,761** | **5,219,248** | **−6.4%** | **3,779,245** | **−32.2%** | **3,258,715** | **−41.6%** |

**d8** (reference total 20,270,216) — the pre-registered target depth

| position | ref nodes | V1 | Δ | V2 | Δ | V2b | Δ |
|---|---|---|---|---|---|---|---|
| startpos | 954,590 | 938,048 | −1.7% | 878,932 | −7.9% | 862,414 | −9.7% |
| kiwipete | 5,344,247 | 5,599,194 | **+4.8%** | 3,476,955 | −34.9% | 2,995,813 | −43.9% |
| bookexit1 | 9,050,605 | 8,350,145 | −7.7% | 2,635,937 | −70.9% | 2,665,130 | −70.6% |
| bookexit2 | 2,149,114 | 1,771,102 | −17.6% | 1,204,192 | −44.0% | 1,221,273 | −43.2% |
| krk | 15,438 | 15,438 | 0% | 15,438 | 0% | 15,438 | 0% |
| pawn_endgame | 5,950 | 5,950 | 0% | 5,950 | 0% | 5,950 | 0% |
| tactical | 2,750,272 | 2,246,557 | −18.3% | 1,035,501 | −62.3% | 931,014 | −66.1% |
| **TOTAL** | **20,270,216** | **18,926,434** | **−6.6%** | **9,252,905** | **−54.4%** | **8,697,032** | **−57.1%** |

Scores (cp, side-to-move; mate3 = mate in 3) and bestmoves vs reference:

- **V1: identical scores and bestmoves on all 21 cells** (0cp delta everywhere). Ordering-only
  change proved score-exact on this suite.
- **V2: bestmoves identical on all 21 cells; score deltas ≤5cp** (kiwipete d6 +5, tactical d6 −5,
  bookexit2 d7 +5, tactical d7 −5, tactical d8 −5; everything else 0). No >50cp flag.
- **V2b: score deltas ≤10cp** (bookexit1 d7 +10, bookexit2 d6 −5, bookexit2 d7 +5, kiwipete d6 +5,
  tactical d6/d8 −5) **and one bestmove change** (kiwipete d7: e2a6 instead of reference d5e6).

Target reading, stated honestly: the pre-registered metric is the suite total @d8. V2 = −54.4%
(target −10%, met 5x over); every position except the two trivial endgames (krk, pawn_endgame —
unchanged at 0%) improves by ≥7.9%. V1 = −6.6% **misses** the target and regresses kiwipete
(+4.8%): SEE ordering alone reorders captures but still searches all of them, and on kiwipete the
new order happens to hurt at d8. V2's pruning is where the lever is, as pre-registered.

Direct UCI spot-check (sleep pattern, cross-validates the bench driver), kiwipete d6:

    { printf 'uci\nisready\nposition fen <kiwipete>\ngo depth 6\n'; sleep 5; printf 'quit\n'; } | <binary> | grep -E '^info depth|bestmove'
    ref → info depth 6 score cp 70 nodes 780305 / bestmove e2a6
    V2  → info depth 6 score cp 75 nodes 352059 / bestmove e2a6   (matches the bench table exactly)

Determinism check: a second independent V2 d8 bench run reproduced every node count exactly.

### Self-play sanity

    ~/.local/bin/uv run --with python-chess tools/match.py --engine <binary> --opponent greedy --games 8
    V2 → 8W 0D 0L 0E, 8.0/8 = 100% (all wins by checkmate, 17–55 plies; 4 as white, 4 as black)
    V1 → 8W 0D 0L 0E, 8.0/8 = 100% (all wins by checkmate; run on a separately built V1 binary
         whose d6 bench nodes were verified to reproduce the V1 table exactly)

No losses, no errors, no illegal moves (python-chess referee). movetime-based, so treated as a
sanity check only, not a strength metric.

## Problems and notes

1. **`BASELINE_E4.md` missing from the worktree** (only `BASELINE_E3.md` present). Read it
   read-only from `/Users/thibaut/ws/morue/BASELINE_E4.md`; the E4-c section matched the task
   prompt exactly. Nothing outside this worktree was modified. (Sibling e4b hit the same.)
2. **First version of the in-check test position accidentally contained a mate in one** (Rxf8#)
   — the new test failed with a legitimate mate score (999999) and python-chess confirmed the
   mate; the position was redesigned (b3 bishop as the f7 recapturer instead of the f1 rook) and
   re-verified (no mate in one; f8f7 the only evasion after Nf7+). The oracle suite catching my
   own test bug is a good sign for its sensitivity to exactly the phantom-mate failure mode V2
   could introduce.
3. **SEE pin blind spot is the main tactical risk of V2**: a capture whose only "defender" is
   pinned looks losing to SEE and gets pruned in quiescence, though it actually wins. The
   pre-registered guards (oracle suite, ≤50cp score deltas, self-play) are all green on this
   suite, but the risk is real on out-of-suite positions; the @200ms pookie gate and any
   tactical-suite measurement by the main agent should watch for it. V1 does not have this risk
   (ordering only).
4. **bookexit1 d8 cliff in the reference** (909,389 @d7 → 9,050,605 @d8, ~10x; sibling e4b
   observed the same cliff): V2 smooths it (−70.9%). Honesty check excluding bookexit1: V2 d8
   total without it = 6,616,968 vs reference 11,219,611 = **−41.0%**, still 4x past target. The
   gain is not an artifact of one position.
5. **V2b (prune SEE≤0) saves ~3% more nodes than V2 but drifts**: kiwipete d7 bestmove changes
   and bookexit1 d7 moves +10cp — pruning equal exchanges (SEE=0) starts costing accuracy.
   Measured and reported; not recommended over the pre-registered V2 threshold.
6. nps numbers in all runs are **noisy** (concurrent sibling builds; observed swing e.g. V2 d8
   startpos 1.36M–1.60M nps across identical-node runs) and were not used for any decision.
7. Arithmetic note: suite totals in this log were computed by script from the per-position
   counts (an earlier private note had mis-added totals; the per-position counts themselves were
   always correct and match e4b's independent reference column exactly).

## Cross-reading / merge-conflict points

- **e4b log exists** (`/Users/thibaut/ws/morue-e4b/E4-LOG.md`, read at cross-reading time);
  **e4a log does not exist yet** — e4a's uncommitted diff was read directly (read-only).
- **e4a (PVS)** — `src/search.rs` only (+32/−1): rewrites the `negamax` move loop (full window vs
  scout window). My diff touches `move_score`, the `order_moves` band comment, and the
  `quiescence` !in_check branch — **different regions of the same file; hunks should auto-merge**
  (re-check at merge time). Semantic: PVS gains more from better move ordering, and my V2 pruning
  shrinks the trees PVS scouts — combination must be re-benched per BASELINE_E4 merge policy.
  e4a's stopped-scout path returns before the cutoff branch; my quiescence pruning is inside
  quiescence only, so no interaction with stop-path correctness.
- **e4b (history)** — **direct textual conflict expected**: e4b changes `move_score`'s signature
  (adds `history: &History`) and adds a quiet-history branch exactly where my diff rewrites the
  capture branch and the band comment; both append tests at the end of `mod tests` in
  `src/main.rs` (tail conflict); both touch `src/search.rs` import blocks. Semantic composition
  notes for the merger:
  - Bands: my captures 956..=1049 sit above killers (500) and e4b's history quiets (≤499) —
    composes. **But**: e4b gives killers `500 + own history` (up to 999), which overlaps my
    capture band floor (956..999) — with both merged, a high-history killer can outrank a
    losing-SEE capture. Arguably fine (both are "good moves first" heuristics) but it is a
    behavior change vs either branch alone → re-bench.
  - e4b's history updates fire on negamax beta cutoffs; my V2 quiescence pruning changes which
    nodes are searched, so history values shift → re-bench the combination.
  - e4b adds a `history: &mut History` param to `search_with_tt` (call site `uci.rs::spawn_search`);
    my diff does not change any signature, so no conflict there.
- Reference cross-validation: e4b's independently measured reference bench column matches mine
  per-position exactly at d6/d7/d8.

## Recommendation

**KEEP V2** (leave the worktree diff as-is: SEE ordering in `move_score` + quiescence pruning of
captures with SEE < 0, promotions always kept, in-check branch untouched):

- Pre-registered target **met decisively**: −54.4% bench nodes @d8 (suite total), −32.2% @d7,
  −43.7% @d6; −41.0% @d8 even excluding the bookexit1 cliff.
- All guards green: oracle suite unchanged (148+4 tests, incl. all mate/stalemate/perft oracles,
  for V1/V2/V2b alike), clippy clean, eval.rs untouched, perft unaffected, score deltas ≤5cp with
  **bestmoves identical to reference on all 21 bench cells**, quiescence in-check behavior
  unchanged (dedicated test), 9 new SEE unit tests incl. pins/check-evasion documentation.
- Self-play 8/8 vs greedy (V2 and V1 both).
- **V1 is the designated fallback** (pre-registered rule: oracle failure would reject V2 → V1);
  it missed the target (−6.6% @d8, kiwipete +4.8%) but is score-exact (0cp, identical bestmoves)
  and carries no pruning risk. **V2b** (prune SEE≤0) is measured (−57.1% @d8) but not recommended:
  bestmove/score drift for ~3% more nodes.
- Residual risk to watch at the pookie @200ms gate: SEE's pin blind spot can prune a tactically
  winning capture in quiescence (out-of-suite positions); nps cost of SEE is unmeasured reliably
  under contention (fixed-depth wall time suggests a modest per-node cost, more than paid back by
  the node reduction).

## Reproduction

    cd /Users/thibaut/ws/morue-e4c
    cargo test --release                       # 148 passed + 6 ignored (+4 integration)
    cargo test --release -- --ignored          # 6 slow perft tests
    cargo clippy --release --all-targets       # clean
    cargo build --release
    ~/.local/bin/uv run --with python-chess tools/search_eval.py bench \
        --engine target/release/moruesec --depth 8
    ~/.local/bin/uv run --with python-chess tools/match.py \
        --engine target/release/moruesec --opponent greedy --games 8

Git diff (uncommitted, in-worktree only): `src/board/mod.rs` (attack-scan extraction, behavior
preserving), `src/search.rs` (V1 ordering + V2 pruning), `src/main.rs` (`mod see;` + 9 tests),
new `src/see.rs`. `src/eval.rs` untouched.
