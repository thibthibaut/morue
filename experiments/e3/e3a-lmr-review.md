# E3-a (LMR) — independent review

- **Reviewer:** independent review subagent (adversarial senior Rust reviewer role).
- **Target:** `/Users/thibaut/ws/morue-e3a`, branch `e3-a`, uncommitted diff vs `1b7ff65`
  (`src/search.rs` +44/−2, `src/main.rs` +82/−0; nothing else — verified `git status --short --ignored`).
- **Method:** full code trace of the diff in context; clean rebuild (`cargo clean` first, so the
  measured binary is provably the reviewed source); `cargo test --release`; `cargo clippy --release
  --all-targets`; both depth-8 benches re-run by me with the stock tool against
  `/Users/thibaut/ws/morue-main-ref/moruesec`; direct UCI spot-checks with the prescribed sleep
  pattern; independent ground-truth mate solver re-runs; sibling diffs read for merge risk.
  Local machine only; nothing run on pookie; no source modified; no commit/push.
- **Machine state during review:** loadavg 5.7–13.2 (sibling agents benchmarking). All node-count
  measurements are contention-immune; wall-clock timeouts were watched (stock bench 60 s/position).

---

## 1. Verdict

**MERGE WITH FIXES** — confidence **high**.

No code blocker exists: the LMR logic is correct on every path I traced, all pre-registered guards
that can be checked locally pass, and **every quantitative claim in E3-LOG.md was independently
reproduced byte-for-byte** (both benches 7/7 positions, KRK oracles, all four §6 mate probes, both
ground-truth DTM solves). The "fixes" required before merge are process items, not code defects:

1. **Run the pre-registered slow-loop gate @200 ms before merging** (acceptance rule item (e):
   search-eval MAE within +2 % / Spearman within −0.01, plus the 200 ms match z-test). It is
   entirely unrun; the KEEP recommendation is premature until it passes. This is the decisive gate
   (see §7).
2. **Amend `BASELINE_E3.md` §E3-a** "at identical scores" wording (see §6a) so the next batch
   doesn't re-litigate it.
3. **If merged together with e3b/e3c:** re-measure this diff's pinned test values and re-bench the
   combination (see §5) — effects are not additive and e3c voids the shallow-exactness invariant.

Optional code nits (can follow in a cleanup pass, none blocking): hoist/reuse `in_check`
(§4 MINOR-2), extract the reduce predicate into a helper (NIT-1), add an LMR-active stop-path test
(MINOR-3).

---

## 2. Independent verification record (all reproduced by me, not trusted from the log)

| Claim in E3-LOG.md | My independent result | Match |
|---|---|---|
| `cargo test --release` 142+4 pass, 6 ignored | 142 passed + 4 (tests/uci_cli.rs), 0 failed, 6 ignored (pre-existing; diff is pure addition) | ✅ exact |
| clippy clean | clean, 0 warnings, under the repo's `deny` lints (unwrap/expect/panic/unreadable_literal, Cargo.toml `[lints.clippy]`) | ✅ |
| `src/eval.rs` untouched | `git diff --stat src/eval.rs` empty; also `src/board/`, `src/tt.rs`, `src/uci.rs` empty | ✅ |
| Ref bench d8 total 20,270,216 | My stock-tool run, EXIT=0: 954,590 / 5,344,247 / 9,050,605 / 2,149,114 / 15,438 / 5,950 / 2,750,272 = **20,270,216**, all scores+moves identical to log | ✅ 7/7 byte-exact |
| V4 bench d8 total 9,311,991 (−54.1 %) | My run on clean-rebuilt binary, EXIT=0: 782,879 / 4,920,197 / 1,309,606 / 1,014,388 / 15,438 / 5,432 / 1,264,051 = **9,311,991 = −54.06 %**; max Δ +20 cp (startpos cp0→cp20, move e2e4→d2d4; bookexit1 cp20→cp40, same move); 5/7 scores, 6/7 moves identical; krk row byte-identical | ✅ 7/7 byte-exact |
| KRK mate-in-3 d5 byte-identical (15,438 / 9,503 nodes) | Direct UCI both binaries, both FENs: ref = V4 = `mate 3, 15438, e2f3` and `mate 3, 9503, b5b6` | ✅ exact |
| §6 FEN1 `k7/8/8/8/1K6/8/8/3R4 w`: ref d8 mate6; V4 d8 cp510, d9 mate6 | ref d8 `mate 6, 175495, d1d7`; V4 d8 `cp 510, 159401, d1d7`; V4 d9 `mate 6, 262077, b4c5` | ✅ exact |
| §6 FEN2 `8/8/8/8/5R2/8/7k/3K4 w`: ref d8 mate8; V4 d8 cp520, d9 mate7 | ref d8 `mate 8, 137922, d1e2`; V4 d8 `cp 520, 122224, d1c1`; V4 d9 `mate 7, 221297, d1e2` | ✅ exact |
| §6 ground truth: FEN1 DTM 9 plies (first visible d9); FEN2 DTM 11 plies (first visible d11) | Re-ran boolean forced-mate solver: FEN1 "forced mate in 9 plies = mate in 5, first visible at depth 9"; FEN2 "forced mate in 11 plies = mate in 6, first visible at depth 11" | ✅ exact |
| V4 kiwipete d6 = cp70 / 775,675 / e2a6 (§2 table) | My direct probe: `cp 70, 775675, e2a6` | ✅ exact |
| Cross-validation: e3b/e3c logs report identical ref numbers | Verified: e3b log lists 954,590 / 9,050,605 / 2,750,272; e3c log same reference binary | ✅ three-way agreement |

**Measurement-honesty assessment:** no cherry-picking detected. The implementer's raw /tmp outputs
match their tables; their negative results (V1–V3 mate misses, with mechanism) are documented;
the §6 mate-delay finding is reported against their own interest and is accurate in every particular
I checked. Weaknesses that remain (none hidden): (i) the @200 ms gates are unrun (MAJOR-1);
(ii) the aggregate −54.1 % is dominated by one position (MINOR-5); (iii) the self-play guard was
run under load (their own note) — sanity-only, I did not re-run it (movetime under contention is
meaningless and the batch protocol reserves movetime measurements for exclusive windows).

---

## 3. Correctness trace of the LMR logic (src/search.rs)

Sites: consts `LMR_MIN_DEPTH=5 / LMR_REDUCTION=1 / LMR_LATE_INDEX=4` at **search.rs:64-66**;
reduce predicate **search.rs:321-328**; reduced search **:330**; re-search guard **:334-338**;
loop header **:314**; `in_check` hoist **:312**; cutoff block **:344-356**.

1. **Root moves are never reduced.** `root()` (**search.rs:194-230**) has its own move loop calling
   `negamax(&child, depth-1, 1, -INF, -alpha, true)`; the LMR code exists only in `negamax()`'s
   loop. Matches the pre-registered scope and the log's claim. ✅
2. **Depth arithmetic cannot underflow.** `depth == 0` diverts to `quiescence()` before the move
   loop (**search.rs:246-248**), so the loop only runs at `depth >= 1`. The reduced call
   `depth - 1 - LMR_REDUCTION` (** :330**) is guarded by `depth >= LMR_MIN_DEPTH` (5) in the same
   expression → minimum 3, never near 0, never wraps (u32). Null-move stacking is likewise guarded
   (`depth >= NULL_MOVE_MIN_DEPTH=3` → null call at `depth-3 >= 0` → quiescence). The reduced search
   never drops a move straight into quiescence (min reduced depth 3), as the const comment claims. ✅
3. **A stopped reduced search is never used, and stores no garbage.** Trace: reduced search stopped
   → returns 0 up the stack via each level's post-move `if self.stopped { return 0; }`; back in the
   loop the re-search is skipped by the `!self.stopped` guard (** :334**); then `self.path.pop()` and
   `if self.stopped { return 0; }` (** :340-342**) fire **before** any use of `score`, any killer
   update, or any TT store in that iteration. All TT stores (cutoff Lower at ** :352-354**, end-of-
   function Exact/Upper at ** :366-376**) sit after the per-iteration stopped check, and
   `enter_node()` (** :560-575**) returns early once `stopped` is set, so no node that noticed the
   stop reaches its own store. Root discards the interrupted iteration (`root()` returns None →
   previous depth kept, **search.rs:160-166**). **Empirically confirmed at LMR-active depths** (the
   suite does not cover this — see MINOR-3): startpos `go movetime 400` completed depth 6 →
   `cp 0 / b1c3`, byte-identical to fixed `go depth 6` (`cp 0 / b1c3`); `go movetime 1500` completed
   depth 7 → `cp 20 / g1f3`, byte-identical to fixed `go depth 7` (`cp 20 / g1f3`, 265,944 nodes;
   the movetime info line's 339,968 is the cumulative count including the partial depth-8 iteration
   — single end-of-search info line per uci.rs:433). No garbage score, no wrong move, no poisoned
   result. ✅
4. **Re-search window is correct.** The re-search (** :336**) uses the same current `(-beta, -alpha)`
   as a full-depth search of that move would get in this loop (alpha may have been raised by earlier
   moves — correct). The re-searched score replaces the reduced one in **both** directions: a reduced
   fail-high that full depth refutes is revised *down* before any use. Trigger `score >= beta` with
   finite beta corresponds (after negation) to the child failing low — i.e. the move looks strong —
   which is the standard fail-high re-search semantics. ✅
5. **TT interplay is sound.** Depth-preferred replacement (tt.rs:80-86) means the full-depth
   re-search store (depth d−1) supersedes the reduced store (d−2). At corresponding nodes the
   re-search requests exactly one more depth than the reduced search stored, so reduced-search
   entries never satisfy `entry.depth >= depth` and cannot cut the re-search — they only aid ordering
   via `tt_best`. Entries stored inside reduced subtrees are valid for their recorded depths.
   Mate scores are ply-normalized on store/probe (tt.rs:95-111) and both branches use the same
   `ply+1`, so reduction cannot corrupt mate-distance labels. One inherent property, not a bug:
   when a reduced score raises alpha without failing high, the end-of-function store can write
   `Flag::Exact` carrying a heuristic (reduced) score (search.rs:366-369) — this is the standard
   LMR approximation channel, inside the pre-registered "known risk" envelope, and it is the
   mechanism behind the observed ±cp deltas. ✅ (with noted property)
6. **Draw / repetition / 50-move interplay.** `path.push(child.key())` (** :316**) wraps both the
   reduced and the re-search, `pop` after both (** :339**) — identical path state for both, so
   repetition detection sees the same ancestors; `is_draw` is checked at node entry before the TT
   probe (** :258-261**), so no TT entry can override a draw; the 50-move clock travels with the
   child board. The null-move `NULL_PATH_MARKER` path discipline is untouched. ✅
7. **MAX_PLY / killers.** `ply_index` clamp (pre-existing, ** :306**) is reused for the killer
   exemption (** :327**); LMR does not alter ply arithmetic (`ply+1` in both branches), so no new
   clamping exposure. ✅
8. **Null-move interplay.** LMR can fire inside null subtrees (stacking up to ~4 effective plies:
   2 null + 1 LMR + 1 normal) — heuristic depth loss, standard, not a correctness issue;
   `allow_null = true` is passed identically in the reduced and re-search calls (** :330, :336**),
   so no double standard. ✅
9. **Exemption list completeness.** Present: TT move (`Some(m) != tt_best`), killers
   (`killers[ply_index].contains`), captures (`board.is_capture` — verified it **includes en
   passant**, board/mod.rs:365-367), promotions, gives-check (`is_in_check(&child)`, placed last so
   it short-circuits only after all cheap exemptions pass — cost ordering as claimed), in-check
   (`!in_check`). **Not exempt: PV nodes** (root excepted) — see MINOR-1. Nothing else in the
   pre-registered gene list is missing (no history heuristic / singular extension exists in this
   engine to exempt). ✅ with MINOR-1 caveat.

---

## 4. Findings (classified, with evidence)

**BLOCKER: none.**

### MAJOR-1 — The pre-registered slow-loop gate @200 ms is unrun; KEEP is premature
Acceptance rule (BASELINE_E3.md §3, fixed before implementation) requires item (e): search-eval MAE
@200 ms within +2 % / Spearman within −0.01 **and** the 200 ms match gate (two-proportion z-test,
p > 0.05). No @200 ms number exists anywhere in E3-LOG.md (Caveat 2 admits it). LMR is
score-inexact by construction, so this gate — not the fixed-depth bench — is the real strength
evidence. It must also answer the wall-clock question the node metric cannot: −54 % nodes minus
the extra per-node `is_in_check` cost (MINOR-2) is not automatically −54 % time. **Required before
merge.** Evidence: BASELINE_E3.md §1 table + §3 rule (e); E3-LOG.md §10 Caveat 2.

### MINOR-1 — PV-spine channel: on full-window nodes the re-search can never fire
`score >= beta` (**search.rs:334**) is unsatisfiable when `beta = INF` (INF = 10⁹ > MATE_SCORE =
10⁶, search.rs:20-22), which holds on the all-first-move PV spine (root's first child gets
`beta = -alpha = +INF`, search.rs:208). There, reduced moves are kept without re-search even when
the reduction hid a mate — exactly the V1 mate-miss mechanism the implementer documented
(E3-LOG.md §2), still present at depths ≥ 6 by design (LMR_MIN_DEPTH=5 protects iterations ≤ 5
only). I verified the consequence is real but bounded: FEN1/FEN2 probes (§2) show a ~1-iteration
delay in mate *claims*, and the raw A/B data shows deltas are bidirectional (V4 sometimes scores
*higher*, e.g. `8/8/3R4/8/1k6/8/8/5K2 w` d8: ref cp516 vs V4 cp518) — no systematic degradation
direction. Acceptable for a heuristic batch **pending MAJOR-1**; mitigations if the gate disappoints:
PV-node exemption, V2-style re-search on alpha-raise, or +1 LMR_MIN_DEPTH (large node headroom).
Evidence: search.rs:334, :208, :20-22; E3-LOG.md §2/§6/Caveat 3; my probes §2.

### MINOR-2 — Extra per-node cost: `in_check` computed where LMR can never fire, and duplicated
`let in_check = is_in_check(board);` (**search.rs:312**) runs at **every** interior node, including
depths 1–4 where `reduce` is statically false — pure overhead there. It also duplicates the
null-move guard's `!is_in_check(board)` (**search.rs:283**) at every `allow_null && depth >= 3`
node (two attack detections per node). Node-count metrics are unaffected; wall-clock at 200 ms
pays it. Suggest hoisting the computation above the null-move block and reusing it in the guard.
Evidence: search.rs:283 vs :312.

### MINOR-3 — Test-coverage gap: no test exercises the LMR-active stop path or depth ≥ 6 behavior
All pre-existing stop/time tests stop at depths < 6, where LMR never fires: `test_search_stop_flag`
(main.rs:2115, comment: "the flag hits during depth 4"), `test_search_time_stop_keeps_last_completed_
depth` (main.rs:1672, stalemate FEN, depths 1–2), `test_search_time_limit` (main.rs:1620, reaches
~depth 5). The new `!self.stopped` re-search guard (search.rs:334) and the depth ≥ 6 mate-delay
behavior (MINOR-1) have **no suite coverage** — my empirical movetime probes (§3.3) pass today, but
a future regression there would not be caught by `cargo test`. Suggest one deterministic stop test
at an LMR-active depth (e.g. a large position with `Duration::ZERO`-style engineered deadline that
lands mid-iteration ≥ 6) and, optionally, a documented known-limitation note for depth ≥ 6 mates
rather than a pinned heuristic value. Evidence: main.rs:1672/2115; search.rs:334.

### MINOR-4 — New tests are meaningful but brittle; merge with e3c breaks them by construction
The three new tests (main.rs:1717/1743/1773) are good: the KRK depth-5 pin genuinely closes a hole
the pre-existing `test_search_deep_mate` (main.rs:2343, max_depth 6) cannot catch — that test passes
even when the mate is missed at its first-visible depth, because ID breaks early on the winning mate
and the score is ply-based (the implementer's V1 passed it for exactly this reason, E3-LOG.md §2
footnote). The node bounds sit between measured with/without LMR, so disabling LMR fails them.
**But** the exact node-count pins (15,438 / 9,503) and tight one-sided bounds (< 60,000 / < 150,000)
break on *any* future search/ordering/eval change — including an e3c merge, which changes in-search
evals at all depths (e3c modifies pre-existing `test_search_iterative_deepening` 50→51, verified in
its diff) and thereby voids this diff's core "iterations ≤ 5 identical to reference" invariant. The
test comments say "re-measure if…", which mitigates; flag for merge planning (see §5). Evidence:
main.rs:1717-1800; e3c `git diff src/main.rs` @@ -1606,7.

### MINOR-5 — Aggregate −54.1 % is one-position-dominated; per-position spread is wide
bookexit1 alone contributes 7,740,999 of the 10,958,225 saved nodes (70.6 %). Excluding it, the
aggregate is still **−28.7 %** (11,219,611 → 8,002,385), so the −15 % target is robust to the
outlier — but the per-position range is wide (kiwipete −7.9 %, pawn_endgame −8.7 %, krk 0 %,
bookexit1 −85.5 %); 3/7 positions sit individually below the −15 % line. The target reads as
aggregate ("on the bench suite") and is met on that reading; worth stating explicitly in
EXPERIMENTS.md so the number isn't later quoted as uniform. Evidence: my bench runs §2; arithmetic
in this review.

### NIT-1 — Reduce predicate could be a helper
The 8-clause boolean at search.rs:321-328 inline in the hot loop hurts readability; repo philosophy
favors small focused functions. A `fn should_reduce(...)` (or a comment-block extraction) would fit
conventions better. Non-blocking.

### NIT-2 — Self-play guard run under load
E3-LOG.md §5 states the 8-game greedy self-play ran "under load from the sibling E3 agents" —
sanity-only, fine as stated, but it carries no evidential weight and I did not re-run it (movetime
under contention is meaningless per the batch protocol). No action.

---

## 5. Merge risk (sibling diffs read directly; anchors verified)

- **`src/main.rs` — direct textual conflict e3a ↔ e3b.** Both insert test blocks at the *same*
  anchor: e3a `@@ -1713,6 +1713,88 @@`, e3b `@@ -1713,6 +1713,82 @@`. Manual merge required.
  e3c appends at end-of-tests (`@@ -2759,5 +2763,230 @@`) and modifies `test_search_iterative_
  deepening` (`@@ -1606,7 @@`, score 50→51) — no textual overlap with e3a, but see MINOR-4:
  **e3a+e3c semantically breaks e3a's pinned values** (corrhist changes in-search evals at all
  depths → scores 0/5/MATE_SCORE−5, node counts 15,438/9,503/55,515/129,966 and the 60,000/150,000
  bounds all shift; the "iterations ≤ 5 identical" invariant is void under corrhist). Re-measure
  after any combination merge.
- **`src/search.rs` const region — three-way manual merge.** e3a inserts the LMR block before
  `FIFTY_MOVE_LIMIT` (`@@ -46,6 @@`); e3b (`@@ -49,6 @@`) and e3c (`@@ -49,6 @@`, a 120-line
  corrhist block) insert after it at the *same* anchor — e3b/e3c conflict directly with each other;
  all three land in one neighborhood.
- **`src/search.rs` negamax loop — same function, ~15 lines apart.** e3a rewrites the loop header +
  score/re-search (`@@ -290,11 @@`); e3c inserts `record_correction` in the beta-cutoff block
  (`@@ -305,6 @@`). Textual auto-merge is plausible, but the **semantic interaction is real**:
  under e3a+e3c, cutoff scores for reduced moves are post-re-search (full depth — good), while
  reduced *subtrees* contain their own cutoffs at reduced depth that would feed corrhist updates
  (flagged in E3-LOG.md §8; confirmed by reading e3c's diff). Combined behavior must be re-benched.
- **`search_with_tt` — e3b/e3c conflict with each other, not with e3a.** e3b restructures it into
  `search_impl(..., aspiration: bool)` + `root_aspiration`; e3c renames it `search_with_state(...,
  corrhist)`. e3a doesn't touch it.
- **`root()` — e3b changes semantics that interact with e3a.** e3b adds alpha/beta params and
  changes the child window from `(-INF, -alpha)` to `(-beta, -alpha)`; under e3b, depth-1 nodes get
  a finite beta from the first root move, so e3a's fail-high re-search (search.rs:334) can fire
  there for the first time — combined node savings are not additive (both logs say this; confirmed
  by reading both diffs). Re-bench any e3a+e3b combination.
- **Untouched by all three:** `src/eval.rs`, `tests/uci_cli.rs`. e3c uniquely touches
  `src/board/mod.rs`, `src/board/zobrist.rs`, `src/uci.rs`.

---

## 6. Adjudications requested by the task

**(a) "at identical scores" wording.** BASELINE_E3.md §E3-a says "−15 % or more **at identical
scores** on the bench suite, OR search-eval MAE @200 ms improvement". My adjudication: the
"identical scores" clause is **unsatisfiable for LMR as a class** — reduced searches change which
bounds get established (alpha-raises from reduced scores, PV-spine reductions with no re-search,
MINOR-1), so fixed-depth scores move by small amounts even in a correct implementation; byte-
identity is the right correctness proof only for exact techniques (which is why E3-b's target
demanded it and E3-a's should not have). The baseline's own E3-a guards already anticipate score
movement ("fixed-depth scores on tactical suite not degraded (horizon-effect check)"), and the
task brief operationalizes them as the oracle suite + >100 cp delta flag. **The guards (oracles +
delta threshold + the @200 ms MAE gate) are the right correctness criteria**; the phrase should be
read as "not achieved by degrading scores" and the baseline text amended. Under the strict literal
reading the target is not met (2/7 positions +20 cp, startpos best move differs at d7 *and* d8 —
my d7 probe: ref cp35/e2e4 vs V4 cp20/g1f3); under the operational reading it is met decisively
(−54.06 %, max +20 cp ≪ 100 cp flag, oracles byte-exact, deltas bidirectional and scattered). Note
the target's OR-clause means the MAE route could satisfy it independently — that measurement is
equally unrun (MAJOR-1), so under **any** reading the slow-loop gate is the decisive open item.

**(b) The mate-delay finding.** Verified accurate in every particular (§2): 4/4 engine probes and
2/2 ground-truth DTM solves reproduce the log exactly. One nuance the log understates: V4 also
makes its *own* pre-visible-depth mate claims via bound propagation (FEN2: mate7 claimed at d9,
true first-visible depth 11) — so LMR changes the **timing and labels** of an approximation that
already exists in the reference (ref claims mate8 at d8 on FEN2, two full moves slow and three
iterations early), rather than introducing a new error class. Both engines' fixed-depth mate labels
are approximate; V4's are later and closer to true DTM in both probes. Acceptability: this is a
documented heuristic exposure inside the pre-registered "known risk: tactical blindness from
over-reduction" envelope, with the mitigation (re-search + exemptions + LMR_MIN_DEPTH=5 protecting
all oracle depths ≤ 5) in place and verified. It is **acceptable for a heuristic batch conditional
on MAJOR-1** — the @200 ms gate is exactly the right instrument to price it, because in real games
ID continues past the first-visible depth and the question is whether one iteration of delay costs
winnable positions at 200 ms.

---

## 7. Decisive pookie-side gate (what it must check)

Run in the exclusive window per the batch protocol, against the new @200 ms baseline:

1. **search-eval MAE @200 ms**, first 2000 of `sample_dev.tsv` — guard: MAE within +2 %, Spearman
   within −0.01. This prices the +20 cp-class fixed-depth score shifts and the startpos best-move
   changes (e2e4→d2d4 @d8, e2e4→g1f3 @d7) that LMR introduces.
2. **40-game book-exit paired match @200 ms** vs SF19 `--opponent-elo` 1800 and 2500, z-test
   p > 0.05 at both levels and pooled — this prices the depth ≥ 6 mate-discovery delay (MINOR-1)
   in real time-controlled play, where it actually matters.
3. **Wall-clock sanity:** confirm the −54 % node reduction translates to a real time/depth win at
   200 ms despite the extra per-node `is_in_check` (MINOR-2) — e.g. mean depth reached at fixed
   movetime vs baseline. Node count is not time.

If (1) and (2) pass: merge (with the §5 re-measurement caveats for any combination). If either
fails: the cheapest mitigations, in order of expected cost — raise `LMR_MIN_DEPTH` by 1 (protects
one more iteration; large node headroom at −54 %), add the PV-node exemption or V2-style
alpha-raise re-search, or revert per the pre-registered rule.

---

## 8. Repo-philosophy fit (dimension 2)

Compliant: comments explain **why** (the LMR const block, search.rs:49-63, is exemplary — it states
the measured oracle-protection rationale); no bitboards introduced (offset-array board untouched);
no unwrap/expect/panic/unreachable in non-test code (only `Board::from_fen(...).unwrap()` inside
tests, exempt per clippy.toml; repo `deny` lints pass); numeric literals use underscores
(15_438, 9_503, 60_000, 150_000); tests live in `src/main.rs` mod tests; diff is small and focused
(2 files, +126/−2). Deviations are the NIT-1 readability point and MINOR-2 perf point above.
Pre-existing oracle tests (mate-in-1/2/3, stalemate, perft suite, stop-flag, TT normalization) are
**untouched** (main.rs diff is pure addition, verified hunk-by-hunk) and all pass.
