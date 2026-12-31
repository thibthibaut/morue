# E3-c REVIEW — correction histories (independent adversarial review)

- **Review target:** worktree `/Users/thibaut/ws/morue-e3c`, branch `e3-c`, uncommitted diff vs main `1b7ff65` (5 files: `src/search.rs`, `src/board/mod.rs`, `src/board/zobrist.rs`, `src/uci.rs`, `src/main.rs`).
- **Reviewer role:** independent reviewer per `BASELINE_E3.md` acceptance rule (f). Read-only on source; no commits/pushes; local machine only; no ssh to pookie.
- **Pre-registered target (not renegotiated):** search-eval MAE @200ms **−3% or Spearman +0.02** vs the new @200ms baseline, measured later on pookie. Guards: static eval untouched, oracle suite unchanged, no wild score swings, ucinewgame resets state; acceptance rule (a)–(f) in `BASELINE_E3.md` §3.
- **Method:** full diff read; every code path traced in source (not trusting the implementer's summary); independent rebuild + test + clippy; independent fixed-depth benches vs the reference binary at d6 and d8 (stock `tools/search_eval.py`); UCI spot-checks incl. fingerprint and ucinewgame-reset reproduction; cross-read of e3a/e3b diffs and logs.

---

## 1. Independent verification results (my own runs, this machine)

| Check | Result |
|---|---|
| `cargo build --release` | OK |
| `cargo test --release` | **145 passed, 0 failed, 6 ignored** (unit) + **4 passed** (integration `tests/uci_cli.rs`) — matches implementer's 145+4 claim exactly; all 6 new tests present and green; all oracle tests (mate-in-1/2/3, stalemate, terminal, perft ×7, draw, stop-path) green |
| `cargo clippy --release --all-targets` | clean, exit 0, zero warnings |
| `git diff --stat -- src/eval.rs` | **empty** — static eval untouched (guard verified) |
| Pre-existing tests modified | exactly **one**: `test_search_iterative_deepening` (src/main.rs:1602–1614); no oracle test touched (diff verified hunk-by-hunk) |
| Fingerprint spot-check, startpos `go depth 3` | REF binary: `cp 50, nodes 1235, bestmove b1c3` (old test value); NEW binary: `cp 51, nodes 1296, bestmove g1f3` (new test value + the log's bestmove-change claim). The modified test accurately describes both binaries. |
| ucinewgame reset, end-to-end (bookexit2 `go depth 5` ×3 in one session) | fresh **78773** nodes → warm **350** nodes (TT persistence works) → after `ucinewgame` **78773** nodes, byte-identical to fresh. Reproduces the log exactly; reset wiring verified independently. |
| Fixed-depth bench d6, full suite, both binaries | **all 7 reference rows and all 7 V4 node-ratios/score-deltas reproduce the implementer's tables to the exact node** (startpos 1.12×/+10, kiwipete 1.00×/0, bookexit1 1.48×/−7, bookexit2 1.55×/+5, krk 1.08×/mate3, pawn 1.20×/−8, tactical 1.46×/+2) |
| Fixed-depth bench d8, full suite, both binaries | **all 14 rows reproduce exactly** (REF: 954590/cp0, 5344247/cp25, 9050605/cp20, 2149114/cp−10, 15438/mate3, 5950/cp95, 2750272/cp5; NEW: 1519131/cp14, 5440963/cp34, 6510771/cp26, 4678085/cp−4, 16659/mate3, 8272/cp88, 4637266/cp5). My computed ratios match the claimed V4 d8 row exactly: 1.59×, 1.02×, 0.72×, **2.18×**, 1.08×, 1.39×, 1.69×; score deltas +14/+9/+6/+6/mate/−7/0; max \|Δscore\| = 14 cp; mates preserved; bestmove changes 1/7 (bookexit1 d4b3→e2e4). |
| Tactical d6 UCI spot-check | REF `cp5/195752/b1c3`, NEW `cp7/285379/b1c3` — reproduces log exactly |

**Measurement-honesty assessment: excellent.** Every checkable number in E3-LOG.md reproduced exactly under independent measurement; all gene variants (V1–V5) are published with raw outputs; weaknesses are self-flagged (bookexit2 >2× at d8, node-growth headwind, stock-bench timeout). No cherry-picking, no unrun gates hidden, no noise presented as signal. The one spin noted: the 8–0 self-play vs `greedy` under loadavg 15 is called "strong evidence" — greedy is a trivial opponent and this says little about the @200ms MAE target (MINOR-3 below).

---

## 2. Correctness trace (dimension 1) — adversarial paths, all traced in source

I tried to prove the change wrong on each pre-listed risk. Result: **no correctness bug found.**

1. **Pawn-key incremental updates** (`src/board/mod.rs:406,413,434,443`; init at :149–152 via `compute_pawn_key`, `src/board/zobrist.rs:115`): pawn XORed out at start square; captured pawn XORed out at target; placed piece XORed in **only if `placed.kind == Pawn`** — so a promotion correctly removes the pawn from the structure (placed is the promoted non-pawn); en-passant captured pawn XORed out behind the target (:443, color = mover's opposite ✓); castling moves only king+rook and touches only the full key ✓; `make_null_move` (:513) never touches `pawn_key` — correct, no pawns move (full key correctly drops ep and flips `SIDE_KEY`). `is_en_passant` (:350) requires an empty target, so no double-XOR with the `captured_piece` branch. Single `Board` struct literal exists (`mod.rs:140`, in `from_fen`) — no other construction site can skip initialization. Copy-make; no unmake path exists. Oracle-tested by `test_pawn_key_incremental` (main.rs:2770: double push, ep, promotion ±capture, pawn/non-pawn captures, castling, null move) and `test_pawn_key_random_playouts` (main.rs:2828: 400 deterministic LCG plies, asserted every ply) — both green in my run.
2. **`full ^ pawn` derivation** (`search.rs:151,163`): arithmetically exact — full key = all pieces + castling + ep + side-to-move (`zobrist.rs:106`); XOR with the pawn-only key leaves non-pawn pieces + castling + ep + **side to move**. Intended per design; see MINOR-1 for the misleading "side-agnostic" comment.
3. **Sign conversion (the classic corrhist bug) — hunted at both call sites:**
   - Lookup `evaluate_corrected` (`search.rs:556–563`): `eval.evaluate` (White perspective) + `correction()` (White perspective, `search.rs:148–153`) summed in White perspective, negated once for Black — correct.
   - Update `record_correction` (`search.rs:569–579`): White arm `score − static` (:575), Black arm `−score − static` (:576). Verified with a concrete case (Black to move, fail-high score +80 STM, static +50 White ⇒ White-perspective error = −80 − 50 = −130 ✓, and lookup then reproduces +80 for Black ✓). **Code is correct** — but see MAJOR-1: this line has no direct test.
4. **Mate-score skipping:** single update site only (`search.rs:439–441`, inside the move-loop beta cutoff); guard `is_mate_score` (:613–615) uses ±`MATE_SCORE/2` = ±500 000 with `MATE_SCORE = 1_000_000` (:23) and `MAX_PLY = 100` (:30), so every real mate score (\|s\| ≥ 999 900) is detected; threshold consistent with TT `store_score`/`probe_score` (`tt.rs:92–107`). Non-mate scores are eval-bounded (≪ 500k). Null-move and TT-probe cutoffs do not update (documented gene). Fixed-point math cannot overflow: error clamped to ±128 cp then ×16 (:158–160), entries EMA-clamped to ±2048 (:168–172), correction = (pawn+non_pawn)/32 clamped to ±32 (:148–153); max intermediate ≈ 4 352, far inside i32.
5. **Stop/interrupt paths:** `enter_node` returns 0 when stopped; **every** caller checks `self.stopped` before using a child score (root :321–323, negamax move loop :428–430, null move :407–409, quiescence loop :538–540). The cutoff branch containing `record_correction` + TT store (:432–445) is therefore unreachable on a stopped search — no garbage stored or returned. Pre-existing stop tests green in my run.
6. **Quiescence / MAX_PLY / draw interplay:** corrected eval now used at stand-pat (:496), MAX_PLY not-in-check (:494, stalemate checked first), MAX_PLY in-check (:528, mate checked first at :520–523). Stalemate exactness preserved (β≤0 early cutoff returns β ≤ 0 ≤ true 0; β>0 does the terminal check first). Draw returns (repetition/50-move/insufficient material, `is_draw` :631–640) happen before any eval and are untouched. Applying the correction at stand-pat is the pre-registered hypothesis itself; bounded by the ±32 cp weight cap. Mate scores never flow through `evaluate_corrected`.
7. **TT interplay:** TT stores search scores that now include corrections; TT and corrhist persist across `go` and are cleared together on `ucinewgame` (`uci.rs:94–98`); within-search staleness is bounded by the cap. Root stores `Exact` but never beta-cuts (no β at root), so `record_correction` never fires at the root. Acceptable and standard for corrhist.
8. **Depth arithmetic / bucket clamping:** filter `depth >= CORRHIST_MIN_DEPTH` (:439) is a plain u32 compare — no underflow; no new depth arithmetic. `bucket()` (:137–139): width = 100/8 = 12, `min(BUCKETS−1)` clamp — index max 131 071 = len−1, no OOB; clocks ≥ 96 clamp into bucket 7 (documented). No MAX_PLY-indexed new arrays.
9. **ucinewgame wiring** (`uci.rs:78,94–98,125,199,211`): `Arc<Mutex<CorrectionHistory>>` created once, cleared on `ucinewgame` **after** `stop_worker` (which sets the stop flag and **joins** the worker, :179–185 — no clear-during-search race, no deadlock), cloned into `spawn_search`, locked for the whole search under the single-worker invariant; poison recovery via `unwrap_or_else(|e| e.into_inner())` matches the pre-existing TT convention. Verified end-to-end (§1).

---

## 3. Findings (classified, with file:line evidence)

**BLOCKER: none.**

### MAJOR-1 — `record_correction`'s perspective conversion has no direct test; the White-to-move branch has zero coverage
`src/search.rs:569–579` (arms at :575/:576) is the experiment's single production update path and the classic corrhist sign-bug location. All 6 new tests bypass it: they call `CorrectionHistory::update()` directly (main.rs:2853, 2896, 2936) or search at depth 1 where no depth≥2 cutoff can exist (main.rs:2936 — root has no β, children go straight to quiescence), and `test_corrhist_skips_mate_scores` (main.rs:2924) tests only the `is_mate_score` predicate. Indirect coverage is partial: the modified fingerprint (main.rs:1602–1614, depth 3, White root) exercises **only the Black-to-move arm** (at d3 the only nodes with remaining depth ≥2 are the root's children, which are Black to move), and only via one pinned aggregate number (51). The **White-to-move arm (:575) fires only at depth ≥4 searches, and no test pins an exact non-mate score at depth ≥4** (mate tests skip updates; `test_search_score_perspective`/`test_search_wins_hanging_queen`/`test_search_pruning_and_ordering_reduce_nodes` use depth ≤3 or bounds only; the stop tests compare two corrhist-enabled searches, which cannot catch a systematic sign error). A sign flip in :575 would be **silent locally** — scores stay sane, learning goes anti-correlated, and it would surface only as a failed pookie gate. The code traces correct today; the finding is coverage. **Fix:** add a directed test, e.g. a depth≥4 search from a Black-root position with a pinned score (exercises the White arm at depth-2 White-to-move nodes), or a crafted cutoff position asserting the stored entry's sign via `correction()`.

### MAJOR-2 — the pre-registered MAE@200ms harness resets corrhist before every position; the gate measures only within-search learning
`tools/search_eval.py` `cmd_mae` calls `eng.new_game()` (ucinewgame) **before every position** (verified in source: `new_game` at :92, called per row in the `cmd_mae` loop), and `cmd_bench` does the same per position (:217). Consequence: at the pookie gate each position is searched with a **fresh, empty corrhist** — cross-move persistence (corrhist's main expected benefit in real play) is structurally excluded; only within-single-search learning (updates at depth≥2 cutoffs feeding later evals in the same search/iteration) is measured. The implementer's log does not mention this. The target itself is fixed and I do not renegotiate it — but a gate failure may reflect harness semantics rather than corrhist's value, and a gate pass would understate it. **The decisive pookie-side gate should therefore also run an auxiliary measurement without per-position `ucinewgame`** (e.g. per-game move sequences, or the same dev split with state carried across positions) to separate "corrhist doesn't help" from "the harness prevents corrhist from helping". (TT is reset per position too, so baseline comparability is preserved — this is an interpretation caveat, not an unfairness.)

### MINOR-1 — misleading "side-agnostic" comment on the non-pawn table
`src/search.rs:66–68` and `:566–568` state errors are stored White-perspective "so the keys can stay side-agnostic". The non-pawn key (`full ^ pawn`) **includes the side-to-move key** (`zobrist.rs:106`), so that table keeps separate entries per side to move (halved sharing vs the comment's implication). Behavior is still consistent (values are always White-perspective; lookup converts once), but the comment misstates the core invariant and could mislead a future maintainer into "fixing" the conversion. Fix the comment.

### MINOR-2 — gene selection partly biased toward null effect
V4 was chosen partly for "smallest score deltas vs main" and node behavior on the 7-position bench suite (E3-LOG §1/§3). Selecting genes for similarity to main biases toward a null MAE effect, and 7 positions is mild suite-overfitting risk. Mitigating: all variants V1–V5 are published with raw numbers and the selection rationale is documented — transparency is good; flagging as a measurement weakness, not misconduct.

### MINOR-3 — verification completeness of claims
- The cap=0 byte-identity control is claimed only for startpos + kiwipete at d3–d5 (2 positions); I could not independently re-verify it (requires a source edit, forbidden to the reviewer). The mechanism is sound (clamp to ±0 ⇒ `correction()` ≡ 0 ⇒ `evaluate_corrected` ≡ old path), and my d3/d6/d8 reproductions are consistent with it, but the control's coverage is narrower than the full suite.
- The 8–0 self-play vs `greedy` under loadavg 15 is spun as "strong evidence"; greedy is a trivial opponent — weak evidence for the @200ms MAE target.

### MINOR-4 — concrete merge-conflict points if combined with e3a/e3b (verified by reading both diffs)
- **e3b × e3c, const block:** e3b inserts `ASPIRATION_*` consts immediately after `FIFTY_MOVE_LIMIT` — the same insertion point as e3c's entire corrhist block (`search.rs:56–110`). Textual conflict, certain.
- **e3b × e3c, entry point:** e3b rewrites `search_with_tt` into `search_with_tt` + `search_impl(..., aspiration: bool)` + test-only `search_full_window`; e3c renames it to `search_with_state` and adds a `corrhist` parameter (`search.rs:196–235`). Direct conflict on the signature, the `Searcher` struct literal (e3c adds the `corrhist` field at :230/:293; e3b changes `root()`'s signature to take α/β and adds `root_aspiration`), and the iterative-deepening loop body.
- **e3a × e3c, negamax move loop:** e3a rewrites the loop header and score computation (`for (index, m) in moves.into_iter().enumerate()`, LMR reduce + fail-high re-search) immediately adjacent to e3c's `record_correction` insertion at `search.rs:439–441` — likely contextual conflict. Semantic note for the combination: e3a re-searches reduced fail-highs at full depth, so cutoff scores stay full-depth, but cutoffs *inside* reduced subtrees record shallower evidence under the same `depth ≥ 2` filter (the filter sees remaining depth, not "was reduced").
- **All three × main.rs:** all append tests at the end of `mod tests` — certain (trivial) append-order conflicts.
- **No conflict:** e3c uniquely touches `src/board/mod.rs`, `src/board/zobrist.rs`, `src/uci.rs` (verified: e3a/e3b diffs touch only `search.rs` + `main.rs`).
- **Cross-validity caveat:** e3b's acceptance evidence is *byte-identical scores vs reference* and e3a's is *iterations ≤5 identical to no-LMR* — both are invalidated by e3c (corrhist changes scores at all depths ≥3). Any combination must be re-measured from scratch per the batch protocol.

### NIT-1 — `bucket()` division by zero for out-of-documented gene values
`src/search.rs:138`: `FIFTY_MOVE_LIMIT / CORRHIST_BUCKETS` = 0 if the gene is ever set > 100 → divide-by-zero panic. Documented genes are 4/8; robustness note only.

### NIT-2 — end-to-end cap test is gene-fragile
`test_search_corrhist_shifts_score_by_weight_cap` (main.rs:2936–2990) asserts exact node-count identity; under different genes a stand-pat/β boundary crossing would fail it spuriously. Fine for the current genes; it fails loudly rather than passing wrongly, which is the right direction.

### NIT-3 — stock bench `--depth 8` timeout risk (harness limitation, not the diff)
The reference itself took 44.5s on bookexit1 d8 in my run (implementer measured 59.99s under heavier load) against the harness's 60s/position timeout — the stock d8 bench can crash with `TimeoutError` on slow variants/loaded machines. Implementer flagged this honestly (E3-LOG §4.1); main agent should know when running gates.

---

## 4. Repo philosophy fit (dimension 2) — PASS

Simple/explicit/readable; small focused functions (`CorrectionHistory` methods, `evaluate_corrected`, `record_correction`); comments explain WHY extensively and accurately (except MINOR-1); offset-based array board — **no bitboards introduced**; **no new `unwrap`/`expect`/`panic` in non-test code** (uci.rs uses the pre-existing `unwrap_or_else` poison-recovery convention); numeric literals use underscores (`0x1234_5678u64`, `6_364_136_223_846_793_005`, …); all new tests in `src/main.rs`; `manual_range_contains` (denied repo-wide) respected via the range form in `is_mate_score`. The `search_with_tt`→`search_with_state` rename is justified and documented at both ends.

## 5. Test coverage (dimension 3) — good, with one real gap (MAJOR-1)

- The 6 new tests are meaningful and would catch real bugs: pawn-key incremental drift (directed special moves + 400 random plies vs from-scratch oracle), EMA/cap/clear math, bucket separation by halfmove clock, mate-score predicate boundaries, and an end-to-end exact ±weight-cap shift for **both** root colors proving the lookup-side perspective conversion, cap saturation, and update→lookup path.
- Pre-existing oracle tests (mate-in-N, stalemate, perft, draw, stop paths): **untouched** (diff verified) and **green** in my independent run.
- The one modified pre-existing test (fingerprint, main.rs:1602–1614) is **legitimate and properly documented**: the comment records the pre-E3-c value (50), the new value (51), and the cap=0 control; my independent spot-check confirms REF=50/b1c3 and NEW=51/g1f3 exactly, the shift is small (+1 cp, +4.9% nodes), consistent with mid-search learning at depth≥2 cutoffs, and consistent with my sign trace and the end-to-end cap test. It is not masking a regression — with the caveat that it is the *only* exact non-mate score pin and it anchors only the Black-to-move update arm (MAJOR-1).
- Gap: no test isolates `record_correction` (MAJOR-1).

## 6. Guard compliance (dimension 4) — PASS

`src/eval.rs` untouched (verified: empty diff); `BasicEval` pure and reached by search only through `evaluate_corrected`; `--eval`/demo static paths never touch corrhist → static MAE identical by construction. Oracle suite unchanged. ucinewgame resets both TT and corrhist (verified end-to-end). Score swings sane: max \|Δscore\| = 10 cp at d6 and 14 cp at d8 in my independent benches; mate scores preserved (krk mate3 in every row, both binaries); best moves stable (6/7 at d6, 6/7 at d8).

## 7. Merge risk (dimension 5) — see MINOR-4

Certain textual conflicts with e3b (const block, entry-point rename/signature, `Searcher` struct literal, `root()`), likely contextual conflict with e3a (negamax move loop adjacent to the `record_correction` insertion), certain trivial test-append conflicts in `main.rs`; no overlap on `board/`/`uci.rs`. Semantic interactions are manageable (e3a re-search keeps cutoff scores full-depth; e3b's narrower root windows increase cutoff frequency and thus update frequency) but any combination invalidates e3a's and e3b's identity-based acceptance evidence and must be re-measured.

## 8. Honest metric assessment (dimension 6)

- **Target (MAE@200ms −3% or Spearman +0.02): not measured locally — correctly deferred to the pookie gate** per the batch protocol. The implementer's own assessment (target unlikely given +20–30% node growth) is honest and supported by my independent measurements: node ratios 1.00–1.55× at d6 and 0.72–2.18× at d8 (bookexit2 2.18× confirmed and self-flagged), +4.9% nodes even at d3 startpos. At a fixed 200 ms movetime this growth costs roughly half a ply — a real headwind for the MAE target unless calibration gains outweigh it.
- **Guards:** (a) tests + clippy pass — verified independently; (b) oracle suite unchanged — verified; (c) static eval untouched, score swings sane, ucinewgame resets — verified; (d) target — pending pookie; (e) slow-loop z-test — pending pookie; (f) this review — no blockers.
- **Measurement quality:** exemplary reproducibility (every number I could check reproduced to the exact node); all variants published; weaknesses self-flagged. Weaknesses found: gene selection partly biased toward null effect (MINOR-2), narrow cap=0 control coverage and greedy self-play spin (MINOR-3), and the harness's per-position ucinewgame semantics that the log doesn't discuss (MAJOR-2).
- **Not a guard violation but decision-relevant:** node growth is not a pre-registered E3-c guard, but it directly threatens target (d); per the acceptance rule, if the pookie MAE gate fails, the honest outcome is REVERT (diff stays uncommitted for combination experiments) — the implementer says the same.

---

## 9. Verdict

**MERGE WITH FIXES** — confidence: **high**.

- **No BLOCKERs.** Every adversarial trace (pawn-key incrementality incl. castling/ep/promotion/null, full^pawn derivation, both sign conversions, mate skipping at the single update site, fixed-point bounds, bucket clamping, stop paths, quiescence/MAX_PLY/draw interplay, TT interplay, ucinewgame wiring) came back correct, and every checkable claim in the implementer's log reproduced exactly under independent measurement (tests, clippy, d6+d8 benches on both binaries, fingerprint, reset sequence).
- **Required fix before or immediately after merge:** MAJOR-1 — add a directed test for `record_correction`'s perspective conversion (especially the White-to-move arm, `search.rs:575`, which currently has zero coverage). One focused test closes the classic corrhist sign-bug hole.
- **Should fix:** MINOR-1 (correct the "side-agnostic" comment), and resolve the certain e3a/e3b textual conflicts manually if/when combining (MINOR-4) — per protocol the diffs stay uncommitted for combination experiments anyway.
- **For the main agent / pookie gate:** the target is unlikely per the implementer's own (verified) node-growth data; that is a KEEP/REVERT decision for the gate, not a correctness veto. See below for what the gate should check.

**What the decisive pookie-side gate should check:**
1. The pre-registered search-eval MAE @200ms (−3% or Spearman +0.02) vs the new @200ms baseline, with the acceptance-rule z-test (p>0.05) on the slow loop — **while knowing that `tools/search_eval.py mae` sends `ucinewgame` before every position, so corrhist starts empty per position and only within-search learning is measured** (MAJOR-2).
2. An **auxiliary run without per-position ucinewgame** (state carried across a game/sequence) to capture cross-move learning — this separates "corrhist doesn't help" from "the harness prevents it from helping" and is the single most informative additional measurement.
3. Depth reached / node growth at 200 ms movetime vs baseline (the verified +20–30% node headwind costs ~half a ply at fixed movetime).
4. Score sanity on the oracle/bench positions (no wild swings; mates preserved) and ucinewgame reset behavior in the real match harness.
5. If combined with e3a/e3b later: re-run all identity-based gates from scratch — e3a's and e3b's acceptance evidence does not survive combination with e3c.

---

*Review conducted read-only on source; no files modified other than this log; no commits or pushes; all builds/tests/benches ran locally in the worktree's `target/`; pookie untouched.*
