# E4-REVIEW — E4-b (history heuristic) — independent adversarial review

- Worktree: `/Users/thibaut/ws/morue-e4b` (branch `e4-b`, base main @ ebfe1bd, diff uncommitted)
- Implementer log: `/Users/thibaut/ws/morue-e4b/E4-LOG.md`
- Pre-registration: `BASELINE_E4.md` §E4-b (read-only from `/Users/thibaut/ws/morue/BASELINE_E4.md`; the file is absent from this worktree because e4-b branched at ebfe1bd, one commit before the doc-only pre-registration commit 3c3eb35 — code bases verified identical, see §4)
- Reviewer: independent adversarial reviewer. Date: 2026-12-31. Read-only on source; no commits; local machine only; all scratch output kept in `/tmp/e4b-review/` (outside the worktree).
- Target (pre-registered, not renegotiated): bench nodes **−10% @d8**; guards: oracles unchanged, eval.rs untouched, score deltas flagged >50cp, history reset on `ucinewgame`.

## VERDICT

**SAFE TO MERGE (standalone, V1 exactly as shipped in the worktree)** — with two **mandatory merge-time conditions** (M1, M2 below) that belong to the combination step, not to this diff alone.

**Confidence: HIGH.** Every pre-registered number was independently reproduced byte-exactly (bench d6/d7/d8, tests, clippy, reference validity); the state lifecycle was verified empirically over UCI, not just by reading; and I actively hunted for counterexamples to the identity claims (one found, explained, and scoped — it does not violate any pre-registered guard).

**What the decisive pookie @200ms gate should check:** see §8. In short: MAE within the Amendment-A4 band (+2% / Spearman −0.01) vs reference; score stability, **not** bestmove identity (counterexample in M2); and explicit coverage of the cross-move persistence/aging path, which bench and default MAE screens **cannot see** (they reset state per position).

---

## 1. Empirical reproduction (independent, this review)

All commands run locally in the worktree (cargo writes only to `target/`); bench via `~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine <binary> --depth N`.

| check | implementer claim | this review | result |
|---|---|---|---|
| `cargo test --release` | 144 passed / 0 failed / 6 ignored + 4/4 uci_cli | 144 / 0 / 6 + 4/4 | **match** |
| pre-existing tests untouched | oracles unchanged | `git diff --numstat`: main.rs **134/0** (pure append); pristine HEAD build in /tmp = **139** passed → exactly +5 new tests, all 139 pre-existing green | **match** |
| `cargo clippy --release --all-targets` | clean | 0 warnings | **match** |
| eval.rs / board/ untouched | yes | diff touches only `src/main.rs`, `src/search.rs`, `src/uci.rs` | **match** |
| reference binary valid | base build byte-identical to ref | pristine `git archive HEAD` build in /tmp vs `/Users/thibaut/ws/morue-main-ref/moruesec` @d6: all 7 positions byte-identical (nodes/scores/bestmoves) | **match** |
| bench d6 total | 1,492,019 → 1,276,834 (−14.4%) | reproduced **exactly, every cell** | **match** |
| bench d7 total | 5,574,761 → 4,718,234 (−15.4%) | reproduced **exactly, every cell** | **match** |
| bench d8 total | 20,270,216 → 11,578,190 (**−42.9%**) | reproduced **exactly, every cell** | **match — target −10% MET** |
| d8 excl. bookexit1 cliff | −19.2% | 11,219,611 → 9,060,439 = **−19.2%** | **match** |
| score/bestmove deltas d6–d8 | 0cp / identical everywhere on the 7 bench positions | verified: 0cp and identical bestmoves in all 21 bench cells | **match** |
| V2/V3 variant numbers | in log tables | not independently reproducible read-only (gene consts were flipped at measurement time); raw files in `e4b-raw/` are internally consistent with the log tables | noted |
| self-play 8/8 vs greedy | sanity | not re-run (movetime-based, noisy under sibling load, not a pre-registered gate; log itself labels it sanity-only) | noted |
| determinism | two runs byte-identical | my runs (different time/load) reproduce their runs exactly | **match** |

Per-position d8 (ref → V1, all reproduced): startpos 954,590→673,639; kiwipete 5,344,247→4,833,953; bookexit1 9,050,605→2,517,751; bookexit2 2,149,114→1,695,628; krk 15,438→14,421; pawn_endgame 5,950→5,312; tactical 2,750,272→1,837,486. Honest disclosure in the log confirmed: kiwipete (−9.5%) and krk (−6.6%) are individually below −10%; the target reads on the suite total, which is met 4x over, and 1.9x over even excluding the bookexit1 cliff.

## 2. Correctness traces

### (a) Update gating — CORRECT
- Bonus is awarded in exactly one place: the negamax move-loop beta-cutoff branch, `src/search.rs:348` (`self.history.bonus(board, &m, depth)`), next to the pre-existing killer update (`:341-345`; the killer quiet-gate `!is_capture && promotion().is_none()` is **pre-existing** in HEAD — verified via `git show HEAD:src/search.rs`, not introduced by this diff).
- `bonus()` itself re-checks quietness (`src/search.rs:605-607`: `is_capture` — which includes en passant per `src/board/mod.rs:365-367` — or `promotion().is_some()` → return). Table invariant in one place, as claimed.
- **TT cutoffs and null-move cutoffs earn no bonus**: the TT probe return (`src/search.rs:262-273`) and the null-move `return beta` (`:316`) both happen before the move loop. Intended and correct (the TT move already earned its bonus when it originally cut off; the null move is not a real move).
- Magnitude: `depth*depth` with `depth` = remaining depth at the cutoff node (≥1, since `depth==0` diverts to quiescence at `:243-244`); per-entry saturation `.min(HISTORY_CAP)` (`:617`, `:622`); no overflow reachable (depth ≤ 64 via `UNLIMITED_DEPTH`, see NIT n2).
- `board` passed to `bonus`/`score` is the parent position and `m.start()` holds the moving piece — verified consistent between update (`:614-618`) and read (`:631-635`); no from/to or board-state confusion.
- Stop paths: the `if self.stopped { return 0; }` check (`:336-338`) precedes the cutoff branch, so an in-flight aborted move earns nothing; bonuses from already-completed cutoffs of an aborted search persist (same policy as partial TT entries — standard, not a bug).
- Observation (MINOR m6): quiescence cutoffs never award bonuses, while in-check quiescence *orders* quiet evasions by history (`order_moves` call in quiescence, `src/search.rs:439`) — asymmetric but consistent with killers (also not updated in qsearch).

### (b) Move-score bands — CORRECT within E4-b; **OVERLAP with E4-c (MAJOR M1)**
`move_score` (`src/search.rs:673-701`) is **additive across separate `if`s**: killer +500 (`:675-677`), promotion +100+rank (`:679-681`), then capture XOR quiet-history (`:683-699`). Resulting bands (legal moves):

| class | score range | source |
|---|---|---|
| TT move | front via `prioritize`, above all | `:325-326`, `:290` |
| capture-promotions | 1105..1154 | `:679-681` + `:695` |
| captures (MVV-LVA) | 1004..1049 | `:695` |
| **killer quiets** | **500 + history = 500..999** | `:677` **+** `:699` (additive!) |
| quiet promotions | 101..106 (no history: else-if excludes promotions) | `:679-681`, `:696` |
| history quiets | 0..499 (clamp `HISTORY_SCORE_MAX`, `:639`, `:70`) | `:699` |
| zero-history quiets | 0 | — |

- Within E4-b alone: **no overlap**. Killer max 999 < capture floor 1004 (margin 5); killer min 500 > history max 499 (strict). The log's "killers 500 (+own history, max 999)" is accurate.
- Disclosed deviation (MINOR m4): a history quiet >106 outranks a quiet promotion (base ordered promotions above all quiets). The pre-registration fixed only TT/captures/killers/history order, so this is within tolerance, but endgame-heavy screens should watch it.
- **E4-c combination (the flagged concern) — CONFIRMED, precise answer:** E4-c's capture branch (e4c `src/search.rs`, `move_score`) is `1000 + (see/10).clamp(-44,44) + (10*victim-attacker)/10` → band **956..1049** (their comment confirmed). Combined with E4-b as shipped:
  - **Non-killer history quiets (≤499) can never outrank a capture** (floor 956). 
  - **Killer quiets (500..999) overlap the capture band at 956..999**: a killer quiet with history ≥457 outranks captures scoring 956..~998, i.e. captures with SEE ≲ −430cp (losing ≥ ~4.3 pawns). So yes — combining E4-b+E4-c as-is lets a (killer) history quiet outrank a (badly losing) capture, breaking the pre-registered class ordering "captures > killers". Both implementers flagged this independently (e4c `E4-LOG.md` cross-reading section); it is **unresolved** as of this review and **unmeasured**.
  - Correct band layouts, in order of preference: **(a)** make E4-b's killer branch exclusive (killer → flat 500, no history add; restores exact base killer semantics, keeps 500 < 956 in every combination, keeps killers > history quiets since 500 > 499) — smallest, local to `move_score`; **(b)** raise E4-c's capture base from 1000 to ≥1050 (floor ≥1006 > 999); **(c)** lower `HISTORY_SCORE_MAX` to ≤455. Note (a) changes E4-b's measured numbers (killers lose their history tiebreak) → any fix requires re-benching E4-b and the combination. Argue empirically whether outranking hopeless (SEE ≤ −430) captures is even harmful before choosing; the invariant breach is the concrete issue.

### (c) The 0cp score-delta claim — REPRODUCED on the bench; bestmove identity does NOT generalize (MAJOR M2)
- Reproduced: 0cp score deltas and identical bestmoves in all 21 bench cells (7 positions × d6/d7/d8), plus 0cp on 8 extra positions × 3 depths I probed (24 more cells).
- **Why score identity holds (mostly structural):** the root never cuts off — every root move is searched, and any move beating the current alpha gets an *exact* child value because the child window is `(-INF, -alpha)` (`src/search.rs:283`: fail-high impossible for a truly-better move, fail-low impossible since child alpha = −INF). TT probe/store is bound-sound (Exact only when a move raised alpha, `:368-376`), so interior TT cutoffs cannot change the root's exact max. **Caveat:** null-move pruning is unsound in general, so identity is ultimately *empirical*, not guaranteed — the pre-registration says exactly this and sets the guard at >50cp, which is met with margin (observed: 0cp).
- **Counterexample found (bestmove):** FEN `rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R b KQkq - 1 1` (after 1.Nf3, black to move): reference picks **d7d5**, V1 picks **g8f6**, at **d6, d7 and d8**, with **identical scores** (cp−20 / cp0 / cp−20). Mechanism: exact root tie — the root keeps the first *strictly* best move (`score > best_score`, `src/search.rs:287-291`), and history reorders root moves across iterative-deepening iterations, flipping the tie-break. (Logically an exact tie: both engines report the same root score while preferring different moves, and best is chosen by strict `>`.) The log's claim is accurately scoped to the 7 bench positions and is true there; it is **not** a general property.
- **Merge consequence (M2):** E4-a's pre-registered target demands *byte-identical scores+bestmoves* vs reference. E4-b alone already breaks bestmove identity on tied positions, so any E4-a+E4-b combination cannot satisfy that literally — merge policy must relax it to score-identity + the A4 MAE band.

### (d) ucinewgame reset wiring — CORRECT, verified empirically
- Code: `uci.rs:80` creates `Arc<Mutex<History>>` next to the TT; `ucinewgame` handler stops the worker then clears **both** (`uci.rs:96-100`); `go` passes `Arc::clone(&history)` through `spawn_search` (`uci.rs:127`, `:201`) into `search_with_tt` (`uci.rs:213-221`); lock order is always tt→history, never nested in reverse → no deadlock; poisoned-lock recovery matches the pre-existing TT idiom. `position` does not clear history (persists within a game, like the TT — intended). `search()` (test path) creates a fresh `History` per call (`src/search.rs:102-110`) → tests deterministic.
- Empirical (sleep-pattern UCI spot-checks, startpos `go depth 6`, both binaries):
  - Fresh single search: V1 = **44,155** nodes (matches bench d6 startpos exactly — cross-validates the bench driver), ref = 63,444.
  - Two searches, **no** ucinewgame: V1 2nd search = **1,237** nodes vs ref 2nd = **1,483** → history demonstrably **persists across `go` commands within a game** and is active (halved once by age-on-new-search; both differ from fresh because the TT is warm too).
  - **ucinewgame between** searches: V1 2nd search = **44,155 exactly** (ref: 63,444 exactly) → TT **and** history fully reset. Guard **MET** empirically, not just by reading.

### (e) Aging gene — age-on-new-search ACTIVE; node-interval aging implemented but DISABLED; neither measured in isolation (MINOR m3)
- `HISTORY_AGE_ON_NEW_SEARCH = true` (`src/search.rs:74`) → `history.age()` at the start of **every** `search_with_tt` (`:126-127`): in real play, all entries halve at each `go` command. **Active, not disabled.**
- `HISTORY_AGE_NODE_INTERVAL = 0` (`:75`) → `history_age_due` (`:578-580`) always false; the per-node check in `enter_node` (`:465-466`) is dead. Implemented-but-disabled, kept out-of-line to dodge clippy's const-comparison lint (disclosed in log problem #2 — verified: inline const guard would trip `absurd_extreme_comparisons`).
- **Never swept:** all variants V1/V2/V3 ran aging-on / interval-off, so the aging effect was never isolated by measurement. The bench **cannot see it** (`cmd_bench` calls `new_game()` — ucinewgame — before *every* position, `tools/search_eval.py:218-219`, and each position is a single `go` → age is a no-op on a zeroed table); the default MAE screen also resets per position (`--no-reset` exists only for `mae`, `:247-250`). Only real games exercise persistence+aging. Self-play 8/8 ran with it active but is movetime-noisy sanity evidence only.

### (f) Test quality — would the 5 new tests catch the classic from/to bug? PARTIALLY (MINOR m2)
New tests (all in `src/main.rs` mod tests, pure append at `:2762-2897`): `test_history_bonus_only_for_quiets` (`:2771`), `test_history_entries_are_move_specific` (`:2795`), `test_history_bonus_accumulates_and_caps` (`:2819`), `test_history_aging_halves_entries` (`:2858`), `test_history_clear_resets_tables` (`:2885`).
- **Sign bug** (bonus subtracted / score negated): **caught** — `after_one > 0` and the linear-doubling assert (`:2831-2837`).
- **Index bug in the ENABLED `[piece][to]` table — from/to confusion keyed on start instead of target:** **caught** — `knight_e4` (c3→e4) and `knight_b5` (c3→b5) share the start square; start-keyed entries would collide and fail the `score(knight_b5) == 0` assert (`:2812-2817`). Asymmetric read/write transposition: caught by the `> 0` assert (or an OOB panic, since the first dimension is 12 < 64).
- **Index bug in the DISABLED `from_to` butterfly:** **NOT catchable** — `HISTORY_USE_FROM_TO = false` (`src/search.rs:60`) makes those code paths dead in the engine *and* in the tests (tests run with the same const genes). The classic butterfly from/to swap lives exactly in that dead code. The pre-registration's namesake table is untested in the shipped configuration.
- **Color-blind/colliding `piece_index`** (`src/search.rs:560-562`, relies on `Color`/`Kind` declaration order — verified today: `Kind` = Pawn..King exactly 6 variants, `Color` = White,Black, `src/board/piece/mod.rs:5-19`, so the index is bijective): **NOT caught** — every test move is made by a *white* piece; no test exercises a black piece, so white/black conflation is invisible.
- **`HISTORY_SCORE_MAX` clamp** (`:639`): **vacuous in V1** — entry cap 400 < band 499, so the clamp never binds; the cap test computes `expected = min(CAP*tables, SCORE_MAX)` = 400 (`:2850-2856`). Gene-aware design is good (it would catch a missing clamp in the V3 config, 800→499), but the shipped config doesn't exercise it.
- **ucinewgame wiring:** `test_history_clear_resets_tables` tests `History::clear()` directly, **not** the uci.rs wiring; none of the 4 pre-existing `tests/uci_cli.rs` integration tests sends `ucinewgame` (they cover handshake/depth, stop, malformed go, stale-result discard). The wiring is covered only by my empirical probe (§2d). Suggest one integration test.
- Pre-existing oracle tests (mate-in-N, stalemate, perft): untouched (numstat 134/0) and passing (139 base + 5 new = 144).

### Other edge cases traced
- Mate scores: `mated_score` / TT ply-normalization untouched; krk mate3 identical ref/V1 at all depths. Draw detection (`is_draw`, repetition path, 50-move, `NULL_PATH_MARKER`): untouched. MAX_PLY: history has no ply dimension; killer clamping unchanged. Castling/en-passant: castling is a quiet (earns history — standard); en passant is a capture (no bonus) via `is_capture`. Root fallback path (no completed depth) orders with history — fine. Quiescence interplay: see m6.

## 3. Findings summary

**BLOCKER: none.**

**MAJOR**
- **M1 — E4-b+E4-c band overlap (merge-time).** Killer quiets score 500+history ≤ 999 (`src/search.rs:677` + `:699`, additive) vs E4-c capture floor 956 → a killer quiet with history ≥457 outranks captures with SEE ≲ −430cp; breaks the pre-registered "captures > killers" class ordering in the combination; unmeasured. Fix at merge time (prefer exclusive killer branch, option (a) in §2b) + re-bench. Non-killer history quiets (≤499) never outrank captures.
- **M2 — bestmove identity does not generalize (merge-policy).** Counterexample: after 1.Nf3 (black to move), ref `d7d5` vs V1 `g8f6` at d6/d7/d8, identical scores (exact root tie, tie-break flipped by history). No guard violated (guard is score-based, 0cp observed), but E4-a's pre-registered "byte-identical scores+bestmoves" target is unsatisfiable in any combination with E4-b — relax to score-identity + A4 band at merge time.

**MINOR**
- **m1 — dead butterfly table + wrong log memory claim.** `from_to` is disabled (`:60`) but unconditionally allocated (`:550-555`), cleared (`:591-594`) and aged (`:597-600`) — 16 KB of the 19,456-byte struct is dead weight in V1, halved every `go` command. The log's "V3 uses 19KB vs 3KB" is incorrect: the struct is 19 KB in **all** variants; only lookup/update work differs. Correct the log; consider gating the field.
- **m2 — test gaps** (detail in §2f): no black-piece test (color-blind `piece_index` uncaught); disabled `from_to` table uncatchable; `HISTORY_SCORE_MAX` clamp vacuous in V1; no integration test drives `ucinewgame` through the UCI loop.
- **m3 — aging active but never isolated**; invisible to bench and default MAE screens (per-position ucinewgame); only real games exercise it (§2e).
- **m4 — history quiets (≤499) outrank quiet promotions (101..106)**; disclosed in log; deviation from base ordering; watch endgame-heavy screens.
- **m5 — gain not universal outside the suite** (my probes): kiwipete-btm d7 **+11.1%** nodes (720,808→801,017), d8 +0.5%; KRvK d6 +1.6%. Suite target met decisively, but position-dependent — the 2000-position pookie screen is the real test.
- **m6 — quiescence asymmetry**: in-check qsearch orders quiet evasions by history but never awards bonuses (consistent with killers; observation only).

**NIT**
- **n1** — band comments assume king-capture victim rank: "captures 1004..=1059", "capture-promotions 1105..=1165" (`src/search.rs:660-663`); legal moves never capture the king (actual 1004..1049 / 1105..1154). Pre-existing sloppiness carried forward.
- **n2** — `(depth*depth) as i32` (`:609-611`) inherits the pre-existing unclamped `go depth N` u32 parse (`uci.rs` `parse_go`); wrap needs depth > 65535, where stack overflow occurs first — unreachable in practice.
- **n3 — process flags for the main agent:** (i) `BASELINE_E4.md` absent from this worktree (doc-only commit gap; code bases verified identical via byte-identical base binary); implementer handled it read-only, correctly. (ii) `morue-e4d` (futility pruning, `src/search.rs` +54/−2, same negamax loop → textual conflict with E4-b) and `morue-e4e` (in-place make/unmake, `src/board/mod.rs` +168/−38, same file as E4-c) exist but are **not in BASELINE_E4.md** (only E4-a/b/c pre-registered) — clarify their status before merge ordering.

**Repo philosophy: PASS.** Array board preserved (board/ untouched, no bitboards); eval.rs untouched; no new unwrap/expect/panic in non-test code (indexing style matches pre-existing `move_score`; `lock().unwrap_or_else(into_inner)` mirrors the TT idiom); tests in `src/main.rs` per convention; small functions (`bonus`/`score`/`age`/`clear`/`halve_entries`/`piece_index`/`history_age_due`); genuine WHY-comments throughout (band rationale, lifecycle, gene docs, lint workaround); literal underscores respected.

## 4. Reference validity (independent)
Pristine base built from `git archive HEAD` (ebfe1bd) in /tmp: byte-identical to `/Users/thibaut/ws/morue-main-ref/moruesec` at d6 on all 7 positions (nodes/scores/bestmoves), and both match the log's reference column at d6/d7/d8. The −42.9% delta is therefore attributable to the diff, not to a stale reference. e4c's log independently reports the same reference column — cross-validated.

## 5. Guards vs pre-registration
| guard | status |
|---|---|
| target −10% @d8 | **MET** (−42.9% suite; −19.2% ex-cliff), independently reproduced |
| oracle suite unchanged | **MET** (pure append; 139 pre-existing green; +5 new) |
| eval.rs untouched | **MET** |
| score deltas >50cp flagged | **MET** (0cp observed on all bench cells and 24 extra probe cells; nothing to flag) |
| history reset on ucinewgame | **MET** (code + empirical UCI probe, §2d) |
Measurement-weakness flags: nps correctly excluded (noisy under sibling load); V2/V3 not independently reproducible read-only (raw logs consistent); self-play is sanity-only; aging never isolated (m3); gain position-dependent outside the suite (m5); bookexit1 cliff honestly disclosed with ex-cliff number.

## 6. Merge risk (sibling diffs read-only)
- **E4-a (PVS, `src/search.rs` +32/−1):** textual conflict expected in `negamax` — E4-a's hunk (base lines 290-300, loop head + scout windows) overlaps E4-b's `order_moves` hunk (base 285-291) and sits ~5 lines above E4-b's bonus hunk (base 305-310). Semantics verified compatible: a scout fail-high re-searched full-window reaches the cutoff branch once per move → bonus once per cutoff; a stopped scout returns before the cutoff branch → aborted searches never update history (E4-b log's analysis confirmed correct). PVS changes cutoff structure → history values shift → **re-bench the combination**. Plus M2 (E4-a's identity target unsatisfiable with E4-b).
- **E4-c (SEE):** direct textual conflict in `move_score` (signature `:673`, capture branch `:683-695`, quiet else-if `:696-699`, band comment `:658-665`, `order_moves` signature `:666`) and a **tail conflict** in `src/main.rs` mod tests (both append ~134 lines after the same final line; e4c main.rs is also +134). E4-c adds `src/see.rs` (new file, clean) and rewrites `board/mod.rs` `attackers_to` (E4-b touches no board file → no textual conflict, but `attackers_to` underpins `is_in_check` → combined oracle run + re-bench mandatory). Band overlap = **M1**. E4-c's V2 quiescence SEE pruning changes which nodes are searched → history updates shift → re-bench.
- **E4-d (futility, not pre-registered):** inserts inside the same `for m in moves` loop → textual conflict with E4-b's bonus hunk; pruned quiets are never searched → never earn history; re-bench. Status vs BASELINE_E4.md unclear (n3).
- **E4-e (make/unmake, not pre-registered):** board/mod.rs only so far; no direct textual conflict with E4-b, but any later search.rs call-site migration conflicts with all search.rs diffs; conflicts with E4-c's board rewrite.
- **`search_with_tt` signature** (`src/search.rs:116-123`, new `history: &mut History` param; call sites `search()` `:102-110` and `uci.rs::spawn_search`): siblings keep the old signature → merge edit needed only if another branch touches `search_with_tt`; E4-b's log documents this correctly.

## 7. Recommendations to the implementer (non-blocking)
1. Correct the log's memory claim (m1) and scope the bestmove-identity claim explicitly to the bench suite (M2 counterexample exists outside it).
2. Add a black-piece move to `test_history_entries_are_move_specific` (catches color-blind `piece_index`) and one `tests/uci_cli.rs` integration test that sends `ucinewgame` between two searches of the same position and asserts identical node counts (locks the wiring, §2d).
3. At merge time with E4-c: choose a band layout (§2b, prefer exclusive killer branch) and re-bench E4-b + combination.

## 8. What the decisive pookie @200ms gate should check
1. **MAE@200ms on the 2000-position screen vs reference within the Amendment-A4 band** (MAE ≤ +2%, Spearman ≥ −0.01) — the pre-registered decisive strength criterion. This is the real test of m5 (my probes show the node gain is position-dependent).
2. **Score stability, not move identity.** Bestmove identity will not hold in real play (M2: exact-tie positions flip). Compare MAE/scores only; do not gate on bestmove equality.
3. **Cover the state path the screens cannot see.** Bench and default MAE screens send `ucinewgame` per position, so cross-move history persistence + age-on-new-search (m3) are invisible to them. If the gate includes real games (slow loop), that is the only exercise of the aging/persistence path — watch game results there; optionally run one `--no-reset` MAE pass to measure persistence effects explicitly.
4. **Depth-at-200ms / nps sanity:** expect same-or-deeper depth at 200ms; confirm the per-quiet-move history lookup didn't cost meaningful nps (the 19 KB struct fits L1; V1 over V3 remains right for lookup cost — though per m1, V1 carries the full 19 KB struct too).
5. **Post-merge:** re-run the oracle suite + the d6-d8 identity sweep on any combination (E4-a/E4-c/E4-d) per BASELINE_E4 merge policy, with M1 resolved and M2's relaxed identity expectation.

---
*Review method note: all bench/test/clippy numbers above were produced by this reviewer's own runs on the local machine; sibling worktrees were read only (diffs/logs); no source file was modified; no commit or push was made; the remote measurement machine was not touched. Scratch outputs: `/tmp/e4b-review/` (base build, bench logs, probe script).*
