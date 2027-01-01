# Pre-registration card — TT Upper/fail-low best-seen move storage (research idea #3)

**Status: PROPOSAL / NOT APPROVED / NO CODE / NO ENGINE RUN.**
Base: `origin/main@0c7da0d` (includes `c19ce26`/PR #36 and `0c7da0d`/PR #29; `src/`
unchanged since `eca4137`, verified `eca4137..0c7da0d -- src/` empty).
Line citations are against this base and were re-verified by grep.
This card is docs-only; it authorizes nothing. No engine evaluation of any kind
(including the dev fast loop) may occur before master admission plus the
fresh-panel amendment (see §5). No dev, sealed, or fresh-holdout data was used.

**Rev 2** (e4a-review of `8b7e109`): R1 — single unambiguous score threshold,
§5/§6 aligned; R2 — NOT-hotspot attribution corrected to E3-perf /
`EXPERIMENTS.md` "Performance analysis (2026-12-31)"; precision fixes M1–M6 —
`prioritize` is `src/search.rs:486-497`; probe depth check `:247`, Exact early
return `:250`, window cutoff `:254-255`; literal Upper condition
`alpha <= alpha_orig` at `:323`; `BISHOP_TABLE` declaration `src/eval.rs:167`;
V4-pending status cited to `PAPER_METHODS.md:18-19`/`:174-175`; best-seen
described as argmax of RETURNED scores with fail-hard bound mixing documented
(§4). Ordering-only/membership/stale-hint analysis, E10 score-field adjacency,
zero-alloc ≤8-line scope, and strict admission are unchanged.

## 1. The mutation, conceptually (NO code)

Exactly **one boolean behavior** changes: *does a `Flag::Upper` TT entry carry a
move-ordering hint?*

- Site: the Upper store at `src/search.rs:323-325` — literal condition
  `alpha <= alpha_orig` at `:323`, store at `:324-325` passing `None` as the move
  field. Today the boolean is hard-false.
- Proposed: the boolean becomes true — the store passes the node's **best-seen
  move**: the argmax of **RETURNED scores** over *all* searched moves (including
  moves that did not raise alpha), tracked in one local `Option<Move>` plus one
  local score, tie-break pre-registered as **first strict maximum**. Returned
  scores are fail-hard window clamps on cutoff children (§4) — this is an argmax
  of returned scores, not of true scores.
- Nothing else changes: the stored score (clamped `alpha`), the flag (`Upper`),
  the depth, depth-preferred replacement (`src/tt.rs:76-78`), probe cutoff logic
  (`src/search.rs:245-258`), killers (`:305-306`), and the root store (`:207`)
  are all untouched. No new struct fields, no state beyond the two locals, no
  dependencies, zero dynamic allocation (`Move` is `Copy`).
- Size: ~4-6 lines in `src/search.rs` only.

## 2. Why the move field is distinct from score-bound policy (and from E10 §4 q1)

A TT `Entry` (`src/tt.rs:27-33`) carries two independent payloads:

- **score + flag = bound policy.** Consumed only at probe time for cutoffs,
  `src/search.rs:245-258`: probe `:245`, hint read `:246`, depth check `:247`,
  score normalization `:248`, `Exact` early return `:250`, `Lower` raises alpha
  `:251`, `Upper` lowers beta `:252`, window-cutoff return `:254-255`. The move
  field is never read on these paths.
- **best = ordering hint only.** Consumed only as `tt_best`: interior probe
  `:246` feeding `prioritize` at `:291`; root probe `:182-183`. `prioritize`
  (`src/search.rs:486-497`) looks the hint up by equality in the *currently
  generated* move list (membership check `:492`) and silently skips it if
  absent, so a stale hint is harmless; the probe itself validates
  `entry.key == key` (`src/tt.rs:53-60`).

**Adjacency flag — E10 §4 q1:** `experiments/e10/search-research.md` §4 question 1
(status BLOCKED pending design) concerns the **score value** stored as Upper on
this same site (`:323-325`) — the fail-soft low-side question of *what value* is
stored and whether it is a valid upper bound. This card concerns only the **move
field** on that site. Different field, different purpose, different risk profile.
Because both touch `src/search.rs:323-325`, **joint review is required if either
proposal ever proceeds**; this card does not change score/flag semantics and does
not unblock E10 §4.

## 3. Expected gain: LOW (honest prior)

- Fail-low nodes have already searched every move; the hint only pays on
  **re-probe** (later iterative-deepening iterations, or re-search at shallower
  depth via depth-preferred replacement, `src/tt.rs:76-78`).
- **Attribution (R2):** the measured NOT-hotspots list comes from the **E3-perf
  performance analysis** — `EXPERIMENTS.md:440`, "Performance analysis
  (2026-12-31) — move generation is 92% of search time" — which lists **TT
  probes** among the measured NOT-hotspots (`EXPERIMENTS.md:471-474`; "TT
  probes" at `:473`; move-ordering sort 1%). It is not an E10-ledger result.
- E3 final gate verdicts were NO MERGE (`EXPERIMENTS.md:704`): node savings
  frequently do not convert at 200 ms.
- **Reinforced by §4 (M6):** because best-seen is an argmax of returned
  (fail-hard clamped) scores and first-strict-max often degenerates to the first
  fail-low move in ordered order, the hint frequently adds little beyond existing
  move order.
- Prior: small fixed-depth node reduction possible; Elo expectation ≈ 0. The card
  exists because the mutation is tiny and falsifiable — not because a win is
  expected.

## 4. Risks and guards

- **Fixed-depth score/bestmove drift.** Ordering changes alter cutoff patterns,
  so fixed-depth scores can shift; morue treats >50 cp fixed-depth deltas as
  anomalies (BASELINE_E4 pattern). Guarded by the single pre-registered
  threshold in §5.
- **TT-cutoff interaction.** Score/flag are unchanged, so probe cutoffs
  (`:250-255`) are legally untouched; but move order at re-probed nodes changes
  which child is searched first, so node count and scores can move either
  direction. Not predictable a priori — measured, not assumed.
- **Tracker correctness and literal store condition.** The Upper store fires only
  under the literal condition `alpha <= alpha_orig` at `:323`. `alpha` never
  falls below `alpha_orig` (`:243`; it rises only via the probe Lower branch
  `:251` or a move raise `:312-314`), so the literal condition means "no raise
  occurred" — exactly the true fail-low nodes (documented at `:317-319`).
  Best-seen is the first-strict-max argmax of returned scores over all moves.
- **Fail-hard bound mixing (M6).** morue is fail-hard on both sides (E10 §0.1):
  the move-loop cutoff stores and returns `beta` (`:309-310`), the null cutoff
  returns `beta` (`:282`), and the final return is `alpha` (`:327`). A child that
  fail-highs therefore returns its window clamp `beta_c`, so the parent's
  returned score for that move is exactly the parent's current alpha — **a tie at
  `alpha_orig` whenever alpha is unraised**. On a true fail-low node every
  returned score is ≤ `alpha_orig`, and every move whose child fail-highs ties at
  exactly `alpha_orig`; with the pre-registered first-strict-max tie-break the
  tracked best-seen therefore **often degenerates to the first move in ordered
  order that reaches the maximum — frequently just the first fail-low move in
  ordered order**. The stored hint thus often carries little information beyond
  existing move order, which reinforces the LOW prior (§3). Independent review
  must confirm this degeneration analysis.
- **Bypass paths (M2).** Early returns bypass the Upper store entirely, so no
  tracker maintenance is needed on them: entry stop `:223-225`, terminal
  `:232-235`, draw `:239-241`, probe Exact early return `:250`, probe
  window-cutoff `:254-255`, null-move stop `:278-279` / cutoff `:282`, move-loop
  stop `:299-300` / cutoff `:310`.
- **Mate scores.** Move selection compares raw returned scores including the mate
  band; the move field only — `store_score`/`probe_score` (`src/tt.rs:92-100` /
  `:103-111`) are untouched.
- **No allocation.** Two locals; verified by inspection; `allocation_audit`
  ledger row if ever run.

## 5. Pre-registered admission and decision rules

**Admission (before ANY engine run, including the dev fast loop):** master
approval **plus** the fresh-panel amendment — the same rule recorded in the
PR #29 merge body. Protocol reference: `FRESH_HOLDOUT_PROTOCOL.md`;
**current status (M5): LAUNCH STOPPED, with exclusion V4 and paired-SE
calibration pending — cited to `PAPER_METHODS.md:18-19` and `:174-175`** (the
status banner source, not the protocol doc). Until both admission conditions
exist: no runs, no dev/sealed/fresh data.

**If admitted — one-shot experiment vs a fresh main-reference at the same base,
release-default profile, one CPU / jobs ≤ 2:**

1. **Oracle identity** (required, zero tolerance): perft, mate-in-N, and UCI e2e
   suites produce byte-identical outcomes (this includes bestmove identity on
   oracle positions).
2. **`bench_nodes_d8`** (`tools/search_eval.py bench --depth 8`, 7-position
   suite, METRICS.md row 5, depth-based hence contention-immune): KEEP only if
   ≥ **1%** node reduction vs main-reference (pre-registered minimum effect);
   0 ± noise → REVERT as "no effect".
3. **Score-delta guard — single unambiguous threshold (R1):** on the
   fixed-depth-8 bench suite, **ANY |Δscore| > 25 cp on ANY bench position →
   REVERT**. **|Δscore| > 50 cp additionally files a BASELINE_E4-style anomaly
   report.** |Δscore| ≤ 25 cp on all positions passes this guard; **there is no
   25–50 cp intermediate zone**.
4. **`search_mae_200ms`** (`tools/search_eval.py mae --limit 2000 --movetime 200`,
   METRICS.md row 3) **only in an exclusive pookie window**: guard only, never
   admission evidence; regression beyond a **+2% MAE** band (BASELINE_E4
   A4-style) → REVERT.
5. Static metrics are invariant by construction (no eval change) — not applicable.
6. Match gates (METRICS.md row 4, movetime-200 only) are **not** used as
   admission evidence; any clock-protocol match would require a NEW
   pre-registered panel row (E10 rev3 rule) and is out of scope for this card.

**Merge criteria (all required):** zero new dynamic allocation; no regression on
any guard above; simplicity — single-file diff in `src/search.rs`, ≤ 8 lines, no
new state, fields, or dependencies.

## 6. Stop / revert rule

- No master admission → no runs at all (stop; this card remains a proposal).
- One-shot design: any guard failure → **immediate revert**, with no tuning
  iterations to rescue the idea. Score guard restated identically to §5 (R1
  alignment): **ANY |Δscore| > 25 cp on ANY bench position → REVERT; |Δscore|
  > 50 cp additionally files the BASELINE_E4-style anomaly report.**
- Also revert if independent review finds any path where the move field
  influences cutoff legality or returned scores.

## 7. Independent review questions (for e4a-review re-review)

1. Confirm `best` is consumed only for ordering (`:246`→`:291`, `:182-183`) and
   never in bound/cutoff logic (`:245-258`) — i.e., no path from `entry.best` to
   a returned score exists.
2. Confirm stale hints are impossible-or-harmless: probe key check
   (`src/tt.rs:53-60`) plus `prioritize` membership check (`src/search.rs:486-497`,
   check at `:492`).
3. Confirm tracker semantics on the only Upper-store path (`:320-325`): literal
   condition `alpha <= alpha_orig` at `:323`; best-seen is the first-strict-max
   argmax of **returned** scores; bypass list (`:223-225`, `:232-235`, `:239-241`,
   `:250`, `:254-255`, `:278-279`, `:282`, `:299-300`, `:310`); and confirm the
   fail-hard bound-mixing / degeneration analysis in §4.
4. Confirm zero allocation, no new state, diff ≤ 8 lines in `src/search.rs` only.
5. Confirm no overlap with E10 §4 q1 (BLOCKED fail-soft, score field) beyond the
   shared store site `:323-325`; joint review required if either proceeds.
6. Confirm depth-preferred replacement (`src/tt.rs:76-78`) hint-reuse semantics at
   shallower re-probe depth are as described and cannot create cutoffs (an
   `Upper` flag only lowers beta at `:252`).
7. Confirm the revised citations exist at base `0c7da0d`: METRICS.md rows 3/5 and
   the cited tools; the R2 attribution (`EXPERIMENTS.md:440`, NOT-hotspots
   `:471-474`, verdicts `:704`); the M5 status citation (`PAPER_METHODS.md:18-19`,
   `:174-175`); and that no clock-protocol evidence is smuggled in as admission
   data.

## 8. Deferred ideas (master triage — preserved as future ideas only; NOT part of this card)

- **#1 fianchetto-structure bishop bonus** (CPW: https://chessprogramming.org/Fianchetto;
  morue `BISHOP_TABLE` declared at `src/eval.rs:167`) — deferred while the panel
  is stopped and R1/PST adjacency is unresolved.
- **#2 queen endgame-activity PST taper** (extending the `tapered_king_value`
  plumbing at `src/eval.rs:105-141`; `game_phase` `:84`; `KING_TAPER_CAP` `:127`) —
  deferred; adjacency with the king-activity family (E5-c / PR #35) and
  PST-change caveats (scout4 §1.2 / E6-b).

Both are future ideas only: no code, no runs, no data, no pre-registration here.

---

Sources: https://chessprogramming.org/Transposition_Table ·
https://chessprogramming.org/Fail-Soft · https://chessprogramming.org/Fail-Hard ·
`experiments/e10/search-research.md` §0.1/§4 (on main) · `METRICS.md` rows 3/5 ·
`FRESH_HOLDOUT_PROTOCOL.md` (protocol reference) · `PAPER_METHODS.md:18-19`,
`:174-175` (LAUNCH STOPPED / V4-pending status) · `EXPERIMENTS.md:440`,
`:471-474`, `:704` (E3-perf performance analysis, NOT-hotspots, final verdicts) ·
BASELINE_E4 anomaly-flag pattern.
