# Pre-registration card — TT Upper/fail-low best-seen move storage (research idea #3)

**Status: PROPOSAL / NOT APPROVED / NO CODE / NO ENGINE RUN.**
Base: `origin/main@0c7da0d` (includes `c19ce26`/PR #36 and `0c7da0d`/PR #29; `src/`
unchanged since `eca4137`, verified `eca4137..0c7da0d -- src/` empty).
Line citations below are against this base. This card is docs-only; it authorizes
nothing. No engine evaluation of any kind (including the dev fast loop) may occur
before master admission plus the fresh-panel amendment (see §5). No dev, sealed, or
fresh-holdout data was used to produce this card.

## 1. The mutation, conceptually (NO code)

Exactly **one boolean behavior** changes: *does a `Flag::Upper` TT entry carry a
move-ordering hint?*

- Site: the Upper store at `src/search.rs:323-325` (negamax loop exhaustion,
  fail-low path). Today it passes `None` as the move field — the boolean is
  hard-false.
- Proposed: the boolean becomes true — the store passes the node's **best-seen
  move**: the argmax-scoring move over *all* searched moves (including moves that
  did not raise alpha), tracked in one local `Option<Move>` plus one local score,
  updated on every searched move, tie-break pre-registered as **first strict
  maximum**.
- Nothing else changes: the stored score (clamped `alpha`), the flag (`Upper`),
  the depth, depth-preferred replacement (`src/tt.rs:76-79`), probe cutoff logic
  (`src/search.rs:248-255`), killers (`:305-306`), and the root store (`:207`)
  are all untouched. No new struct fields, no new state beyond the two locals,
  no dependencies, zero dynamic allocation (`Move` is `Copy`).
- Size: ~4-6 lines in `src/search.rs` only.

## 2. Why the move field is distinct from score-bound policy (and from E10 §4 q1)

A TT `Entry` (`src/tt.rs:27-33`) carries two independent payloads:

- **score + flag = bound policy.** Consumed only at probe time for cutoffs:
  `src/search.rs:248-255` (depth check `:248`; `Exact` early return `:250`;
  `Lower` raises alpha `:251`; `Upper` lowers beta `:252`; window-cutoff early
  return `:253-255`). The move field is never read on these paths.
- **best = ordering hint only.** Consumed only as `tt_best`: interior probe
  `:246` feeding `prioritize` at `:291`; root probe `:182-183`. `prioritize`
  (`:486-502`) looks the hint up by equality in the *currently generated* move
  list and silently skips it if absent, so a stale hint is harmless; the probe
  itself validates `entry.key == key` (`src/tt.rs:53-61`).

**Adjacency flag — E10 §4 q1:** `experiments/e10/search-research.md` §4 question 1
(status BLOCKED pending design) concerns the **score value** stored as Upper on
this same site (`:323-325`) — the fail-soft low-side question of *what value* is
stored and whether it is a valid upper bound. This card concerns only the **move
field** on that site. Different field, different purpose, different risk profile.
Because both touch `src/search.rs:323-325`, **joint review is required if either
proposal ever proceeds**; this card does not change score/flag semantics and does
not unblock E10 §4.

## 3. Expected gain: LOW (honest prior)

Fail-low nodes have already searched every move; the hint only pays on **re-probe**
(later iterative-deepening iterations, or re-search at shallower depth via
depth-preferred replacement, `src/tt.rs:76-79`). PERF-1 (E10 perf ledger) measured
TT probe/ordering as non-hotspots, and E3 verdicts found node savings frequently
do not convert at 200 ms. Prior: small fixed-depth node reduction possible; Elo
expectation ≈ 0. The card exists because the mutation is tiny and falsifiable —
not because a win is expected.

## 4. Risks and guards

- **Fixed-depth score/bestmove drift.** Ordering changes alter cutoff patterns, so
  fixed-depth scores can shift; morue treats >50 cp fixed-depth deltas as anomalies
  (BASELINE_E4 pattern). Guarded by the pre-registered tolerance in §5.
- **TT-cutoff interaction.** Score/flag are unchanged, so probe cutoffs
  (`:250-255`) are legally untouched; but move order at re-probed nodes changes
  which child is searched first, so node count and scores can move either
  direction. Not predictable a priori — measured, not assumed.
- **Tracker correctness.** Best-seen must be the argmax over *all* moves with the
  pre-registered first-strict-max tie-break. Path precision: the Upper store fires
  only when `alpha == alpha_orig` (`:323` condition; no probe raise via `:251`, no
  move raise via `:312-314`; documented at `:317-319`) — exactly the true fail-low
  nodes — where best-seen is the argmax of moves all scoring ≤ alpha_orig. Early
  returns (probe `:253-255`, null `:282`, cutoff `:310`, stopped `:278`/`:299`)
  bypass the Upper store entirely, so no tracker maintenance is needed there.
- **Mate scores.** Move selection compares raw scores including the mate band; the
  move field only — `store_score`/`probe_score` (`src/tt.rs:92-100` / `:103-111`)
  are untouched.
- **No allocation.** Two locals; verified by inspection; `allocation_audit` ledger
  row if ever run.

## 5. Pre-registered admission and decision rules

**Admission (before ANY engine run, including the dev fast loop):** master approval
**plus** the fresh-panel amendment per `FRESH_HOLDOUT_PROTOCOL.md` (V4 exclusions
still pending) — the same rule recorded in the PR #29 merge body. Until both exist:
no runs, no dev/sealed/fresh data.

**If admitted — one-shot experiment vs a fresh main-reference at the same base,
release-default profile, one CPU / jobs ≤ 2:**

1. **Oracle identity** (required, zero tolerance): perft, mate-in-N, and UCI e2e
   suites produce byte-identical outcomes.
2. **`bench_nodes_d8`** (`tools/search_eval.py bench --depth 8`, 7-position suite,
   METRICS.md row 5, depth-based hence contention-immune): KEEP only if ≥ **1%**
   node reduction vs main-reference (pre-registered minimum effect worth keeping);
   0 ± noise → REVERT as "no effect".
3. **Score-delta tolerance (pre-registered):** on the fixed-depth-8 bench suite,
   |Δscore| ≤ **25 cp** per position and bestmove identity on all oracle positions;
   any |Δscore| > **50 cp** → automatic REVERT plus an anomaly report.
4. **`search_mae_200ms`** (`tools/search_eval.py mae --limit 2000 --movetime 200`,
   METRICS.md row 3) **only in an exclusive pookie window**: guard only, never
   admission evidence; regression beyond a **+2% MAE** band (BASELINE_E4 A4-style)
   → REVERT.
5. Static metrics are invariant by construction (no eval change) — not applicable.
6. Match gates (METRICS.md row 4, movetime-200 only) are **not** used as admission
   evidence; any clock-protocol match would require a NEW pre-registered panel row
   (E10 rev3 rule) and is out of scope for this card.

**Merge criteria (all required):** zero new dynamic allocation; no regression on
any guard above; simplicity — single-file diff in `src/search.rs`, ≤ 8 lines, no
new state, fields, or dependencies.

## 6. Stop / revert rule

- No master admission → no runs at all (stop; this card remains a proposal).
- One-shot design: any guard failure (oracle change, |Δscore| beyond tolerance,
  node regression or < 1% effect, MAE band breach) → **immediate revert**, with no
  tuning iterations to rescue the idea.
- Also revert if independent review finds any path where the move field influences
  cutoff legality or returned scores.

## 7. Independent review questions (for e4a-review)

1. Confirm `best` is consumed only for ordering (`:246`→`:291`, `:182-183`) and
   never in bound/cutoff logic (`:248-255`) — i.e., no path from `entry.best` to a
   returned score exists.
2. Confirm stale hints are impossible-or-harmless: probe key check
   (`src/tt.rs:53-61`) plus `prioritize` membership check (`src/search.rs:486-502`).
3. Confirm tracker semantics on the only Upper-store path (`:320-325`): fires iff
   `alpha == alpha_orig`; best-seen is the first-strict-max argmax over all moves;
   early returns (`:253-255`, `:282`, `:310`, `:278`, `:299`) bypass the store.
4. Confirm zero allocation, no new state, diff ≤ 8 lines in `src/search.rs` only.
5. Confirm no overlap with E10 §4 q1 (BLOCKED fail-soft, score field) beyond the
   shared store site `:323-325`; joint review required if either proceeds.
6. Confirm depth-preferred replacement (`src/tt.rs:76-79`) hint-reuse semantics at
   shallower re-probe depth are as described and cannot create cutoffs (an `Upper`
   flag only lowers beta at `:252`).
7. Confirm the cited METRICS.md rows and tools exist at base `0c7da0d` (row 3
   exclusive window; row 5 depth-based) and that no clock-protocol evidence is
   smuggled in as admission data.

## 8. Deferred ideas (master triage — preserved as future ideas only; NOT part of this card)

- **#1 fianchetto-structure bishop bonus** (CPW: https://chessprogramming.org/Fianchetto;
  morue `BISHOP_TABLE` at `src/eval.rs:169-170`) — deferred while the panel is
  stopped and R1/PST adjacency is unresolved.
- **#2 queen endgame-activity PST taper** (extending the `tapered_king_value`
  plumbing at `src/eval.rs:105-141`) — deferred; adjacency with the king-activity
  family (E5-c / PR #35) and PST-change caveats (scout4 §1.2 / E6-b).

Both are future ideas only: no code, no runs, no data, no pre-registration here.

---

Sources: https://chessprogramming.org/Transposition_Table ·
https://chessprogramming.org/Fail-Soft · https://chessprogramming.org/Fail-Hard ·
`experiments/e10/search-research.md` §0.1/§4 (on main) · `METRICS.md` rows 3/5 ·
`FRESH_HOLDOUT_PROTOCOL.md` · BASELINE_E4 anomaly-flag pattern.
