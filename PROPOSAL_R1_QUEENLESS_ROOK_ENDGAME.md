# PROPOSAL R1 — Queenless rook-endgame king activity (single-pin term) — rev 4

> **STATUS: POST-HOC DERIVATION / PROPOSAL / NOT APPROVED / NO CODE.**
> Derived after the fact from merged PR #33 (merge commit `79f1364`,
> `REGENERATED_REPORT.md` hypothesis R1). **rev 4 = final clarifications after
> e6b GO and panel-stats GO at `49e1e63`** (MINOR-A per-side/net pin
> accounting, MINOR-B smooth-variant gate retention, panel-stats joint-
> probability wording). rev 3 incorporated e6b-review rev2 = CONDITIONAL GO
> for docs but NOT pre-registrable + the master PRACTICAL-BAR power decision.
> **This is not admission and no implementation is authorized.** **No engine
> evaluation has been run and none may run before the admission gate in §8.**
> No code is included or implied. **Panel manifest: V4 PENDING — do not cite
> the approved V3 manifest (`FRESH_HOLDOUT_PROTOCOL.md`) as final for this
> card.** Branch normalized in rev 4 (soft reset to latest main + single
> commit, exact two-line trailer).

## 1. Derivation source and preserved confound caveats

Source: PR #33 (merged) regenerated loss report — R1 "queenless rook-endgame
king/rook activity". All numbers below were re-verified by file processing
only (python-chess over the public historical artifacts and the live
`src/eval.rs` tables; no engine, no sealed data). **Confound caveats are
preserved in full and apply to this card:**

- **R2 confound (preserved):** the raw ~500 cp side-to-move swing is largely
  phase/material composition (black-to-move rows 39/41 endgame, mean −355.3 cp;
  white-to-move 79 middlegame +228.6 / 67 endgame +109.9); the residual
  within-endgame gap is **≈465 cp (465.1 from raw means; 465.2 from the
  rounded bucket means 109.9 − (−355.3))** and is itself material-confounded.
  **Any evaluation design must therefore be matched, color-reversed, and
  phase/material-stratified** — this card adopts exactly that design (§6).
- **R3 caveats (preserved):** n=1, SF1800 only, ply-cap artifact (unfinished
  game, no win/loss signal), opposite-colored-bishop drawish structure. R3 was
  not preferred for this card for those reasons.
- **R1's own caveat (preserved):** R1 is post-hoc and its supporting slice
  statistics come from a loss-derived sample; the slice statistics below are
  composition-confounded too (unbalanced material strata). Hence §6's matched
  design and §8's fresh-panel gate are mandatory, not optional.

## 2. Verified evidence (file processing only)

- PR #33 canonical-endgame reclassification: **2/5 losses** (games 2 and 11)
  are queenless rook endgames — game 2 `6k1/2B5/3P1n2/6bp/1r2pp2/7P/P1RN2PK/8 w - - 5 24`
  (queens=0, npm=2300, rooks=2) and game 11 `r5k1/ppp3b1/6R1/3n4/3P4/8/PP3PPP/5RK1 b - - 0 3`
  (queens=0, npm=2150, rooks=3). **Both satisfy the §3 slice predicate
  (verified mechanically).**
- Historical phase bucket (187 rows, `analysis/eval_compare.json`): endgame
  mean diff **−61.3 cp** (n=106) vs middlegame **+229.0 cp** (n=81).
- **Mechanical slice statistics** (§3 predicate on the 187 historical rows):
  **74/187 in-slice (39.6%), mean morue−SF diff −145.4 cp, in-slice MAE
  287.1 cp, sd(diff) 300.3 cp (n=74)**; material strata all negative:
  `white_up` n=51 mean −126.4, `black_up` n=19 mean −208.3, `even` n=4 mean
  −89.5 (unbalanced — see §1 caveat). Worst endgame disagreement
  `4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8 b - - 0 45` (morue +48 vs SF +656,
  **−608 cp**) is **in-slice** (queens=0, npm=1830, rooks=3 — verified).
- **Live king tables** (`src/eval.rs`, unchanged since `bb4e21b` E1-H1 and
  byte-identical at latest main `0c7da0d`): `KING_TABLE_MIDDLEGAME` spans
  **−50..+30 cp**, `KING_TABLE_ENDGAME` spans **0..+10 cp** over all 64
  squares — the live endgame king table gives almost no activity incentive.

## 3. Mechanical slice membership + reference-script requirement + rebase status

**Slice predicate (exact, mechanical, works on 4-field FENs):** a position is
in-slice iff

```
queens_on_board == 0
AND non_pawn_material(both sides, N=320 B=330 R=500 Q=900) <= 2400   # = live KING_TAPER_CAP
AND rooks_on_board >= 1
```

(`game_phase()` in live `src/eval.rs` equals this npm exactly — pawns and
kings contribute 0 — so the npm gate coincides with the live taper boundary.)

**Reference-script requirement (mandatory before any engine eval):** a
reference script implementing this predicate exactly (e.g.
`tools/slice_r1_queenless_rook_endgame.py`, stdlib+python-chess, no engine)
must be committed and run on the fresh panel **before any engine evaluation**
to fix the in-slice `n` and the matched-pair count mechanically. Slice
membership must never be judged by hand. (Docs-only card: the script itself is
NOT included — see NO CODE status.)

**Rebase/refresh status (rev 4):** card originally drafted on `origin/main` @
`79f1364` (PR #33 merge). Latest main is now **`2a07daf`** (PR #37
paired-se-calibrate merge, after PR #36/#29 docs merges); **`src/` is
byte-identical between `79f1364`, `0c7da0d` and `2a07daf`** (verified by
diff), so all live-table numbers in §2/§4 remain valid. **The branch was
normalized in rev 4 (soft reset to `2a07daf` + one commit) and a
rebase/refresh onto latest main is still required before admission** if main
moves again; all verified numbers refer to artifacts at `79f1364` and live
`src/eval.rs` (identical at `2a07daf`).

## 4. Proposed term — PROPOSED pin K=10 cp/ring, additive after the live tapered value

**Term (single additive term, one scalar pin):** `endgame_king_activity` —
when the §3 gate holds, add to each side, **after** the existing
`tapered_king_value` (existing term unchanged):

```
bonus(side) = K * centrality(king_square(side)),  K = 10 cp/ring (PROPOSED pin, max 3K = 30 cp)
centrality(sq) = 3.5 - max(|file-3.5|, |rank-3.5|)   # in {0,1,2,3}; a1/h1/a8/h8/d1 = 0, d4/e4/d5/e5 = 3 (verified)
```

color-symmetric, stack-only, allocation-free. Outside the gate the term is
**identically 0** (startpos has queens on → term = 0 exactly; verified).

**Per-side vs NET labeling rule (MINOR-A, applies to every pin claim in this
card):** the bonus is **per-side** — each side receives `K*centrality(own
king)` when the gate holds. All jump figures quoted in §7 are **NET
(white bonus − black bonus)**; every pin FEN in §7 has the black king at
centrality 0 (verified mechanically), so net jump = white per-side jump = 30
cp. If a black king sits at centrality c_b, the net jump is
`30 − 10·c_b` — e.g. the superseded ON FEN with black king g7 (c_b=1) gives
white **+30** / black **+10** / **NET +20**, not +30 (verified); the §7 ON pin
therefore uses black king **h7** (c_b=0).

**Exact combined min/max derivation (required):** combined value =
`tapered_king_value(idx, phase) + K*centrality(idx)`, existing term unchanged,
over **all 64 squares × phase 0..2400** with exact Rust truncation-toward-zero
semantics (full sweep; endpoint-only check matches by monotonicity):

- **Combined MIN = −50 cp** — at edge-rank d/e-file squares (e.g. **d8/e8**,
  centrality 0) at **phase ≥ 2400**: existing = MG table = −50, bonus = 0.
- **Combined MAX = +40 cp** — at central squares (**d4/e4/d5/e5**, centrality
  3) at **phase 0**: existing = EG table = +10, bonus = 3K = +30.
- **⚠️ Do NOT claim a simple "existing ≤ +10 plus new ≤ 3K" combined cap:** at
  **phase = 2400 the live table is fully middlegame** (`phase >= KING_TAPER_CAP`
  returns `KING_TABLE_MIDDLEGAME` exactly, max **+30** at b1/g1), so the
  existing term is NOT bounded by the EG table's +10 there. The derived
  combined envelope is exactly **−50 .. +40 cp**.

**Gate discontinuity (addressed, MINOR1-corrected framing):**

- Maximum jump at any gate crossing = **3K = 30 cp**.
- **Eval-material swings (not npm deltas):** the minimum eval-material swing
  of any gate-crossing move is **220 cp** (quiet knight underpromotion,
  320−100); in the promotion direction the queen gate minimum is **800 cp**
  (900−100) and the rook gate minimum is **400 cp** (500−100). Every gate
  crossing therefore accompanies an eval-material swing ≥ 220 cp vs a ≤ 30 cp
  bonus jump (≥ 7×).
- **npm deltas are a different metric and can be smaller:** real queens==0 npm
  crossings can be **170** via capture-promotions (e.g. capture bishop 330 +
  promote rook 500 → Δnpm = +170, eval swing 730), smaller than any pure
  capture (≥ 320). **npm = 2400 itself is NOT achievable with queens==0**
  (enumerated: achievable values straddle the boundary as **2330 ON / 2420
  OFF**, gap 90), so two-sided pins at exactly npm=2400 are impossible — use
  the §7 pin FENs instead.
- Precedent: the live E2-a bishop-pair bonus (commit `32e4ae1`) is exactly
  such a discrete +40 cp activation. **Judgment: defensible only with the
  mandatory discontinuity pins in §7.**
- **Smooth replacement (MINOR2 exact integer pin + MINOR-B gate retention) if
  the master finds the hard gate indefensible:** the smooth variant
  **RETAINS the full §3 gate** (queens==0 AND npm≤2400 AND rooks≥1) and only
  changes the in-gate formula to `bonus = (K * centrality * (2400 − phase)) / 2400`
  with **Rust integer division (truncation toward zero)** — multiply first,
  divide once. A naive `w = (2400−phase)/2400` computed in integer arithmetic
  is **degenerate** (0 for all 0 < phase < 2400, 1 only at phase 0) and must
  not be used. **Because the full §3 gate is retained, phase > 2400 is outside
  the gate and the term is identically 0 there; inside the gate phase ≤ 2400
  always, so the numerator is ≥ 0 and the bonus is ≥ 0 — there is no unclamped
  negative bonus and no extra clamp is needed** (verified by sweep: all
  in-gate bonuses ≥ 0). With the gate retained, the combined range over the
  gate domain (phase 0..2400 × 64 squares) is again exactly **−50 .. +40 cp**
  (derived; min at d8/e8 phase ≥ 2400 where the bonus is 0, max at
  d4/e4/d5/e5 phase 0 where the bonus is 3K). The queen/rook conditions remain
  discrete in both variants. **Master chooses the variant at admission; this
  card implements neither.**

**Pin status:** K=10 cp/ring (max 30) is the **PROPOSED pin** per e6b-review;
final value is fixed by the master in the implementation log before any
screening. Context: E4 §1.15 surveys endgame king centralization at typically
**+5..+15 cp** toward center squares — K=10/ring implies a 30 cp edge-to-center
spread, above that surveyed per-square delta; K=5 (15 cp spread) sits inside
the surveyed range. Only one term may be implemented per branch; the
rook-activity variant of R1 remains deferred.

## 5. Decision framework — PRACTICAL BARS primary (master power decision), α-test secondary

Historical in-slice statistics (n=74): **MAE 287.1 cp, sd(diff) 300.3 cp**;
SE(position, n=200) = 300.3/√200 = **21.2 cp**; SE(pair, 100 pairs) =
300.3/√100 = **30.0 cp**.

- **KEEP rule (PRACTICAL BARS, primary — master decision):** observed in-slice
  MAE improvement **≥ 55 cp at n ≥ 200** AND matched-pair improvement
  **≥ 75 cp at ≥ 100 pairs** — the pair bar is **exactly 75 cp** (the 74.7 cp
  MDE figure is not the bar; there is no 74.7/75 ambiguous zone) — **plus all
  §7 guards**.
- **Honest power statement:** at a true effect exactly equal to a bar
  (55 / 75 cp), the probability of clearing that bar is only **50%**
  (bar = true effect; symmetric sampling). **80% power requires a true effect
  of ≈ 72.9 cp position-level** (55 + 0.842·21.2) **and ≈ 100.3 cp
  pair-level** (75 + 0.842·30.0) at the stated n/SE. The bars are practical
  decision thresholds, not 80%-powered detection thresholds; no "coherent with
  80% power at 55/75" claim is made anywhere in this card.
- **Panel-stats wording (per-metric vs joint):** the 72.9 / 100.3 cp figures
  are **per-metric clearing probabilities under a normal approximation**
  (each metric individually has 80% power at those true effects). KEEP is an
  **AND over the same positions/twins** (position-level bar AND pair-level
  bar), so the **joint** clearing probability at true = (72.9, 100.3) is
  **0.64 if the two metrics are independent** (0.8 × 0.8) and **up to 0.80 if
  perfectly correlated**; per-metric 80% is **necessary but not a joint
  guarantee**. Limitation: this uses a normal approximation; the historical in-slice diffs (n=74) are bounded and mildly platykurtic (excess kurtosis ≈ −1.4, range −608..+401 cp), and the planning sd=300.3 derives from only n=74 historical rows — so all power figures are planning approximations under an assumed normal sampling distribution, not verified properties; treat them as approximate.
- **One-sided α=.05 test — reported SEPARATELY, not the KEEP rule:** critical
  observed improvement ≈ **34.9 cp** (n=200; 1.645·21.2) and ≈ **49.4 cp**
  (100 pairs; 1.645·30.0). This significance test may be reported as secondary
  evidence; it is **not** the KEEP rule and must not be called one.
- **Required n/pairs (mechanical, via the §3 reference script, fixed before
  any engine eval):** n ≥ 200 in-slice AND ≥ 100 matched color-reversed pairs;
  below → auto-withdraw as inconclusive. The removed "<3%" target (3% of
  287.1 = 8.6 cp) would need **approximately 7.5k positions, variant-dependent**
  (exact example: **7,522** at z=2.4866, sd=300.3, target 8.61) — undetectable
  at any feasible panel size, hence removed.

## 6. Evaluation design — matched, color-reversed, phase/material-stratified

Candidate vs reference static MAE on: (a) in-slice positions and (b) their
**color-reversed twins** (same board, colors swapped → side to move flipped),
**stratified by material bucket** (`white_up`/`black_up`/`even`, ±50 cp class
per the historical `mat_bucket` definition). Report **per-stratum** MAE
deltas and pair counts, not only pooled numbers; phase is endgame-by-
construction (npm≤2400 gate) — report npm-band sub-strata if the master
requires. This directly implements the preserved R2 confound lesson:
composition is held fixed by construction, so any residual delta is
attributable to the term.

## 7. Canonical buckets, guards, pin FENs, resources

- **Canonical buckets** (per `tools/static_mae.py` / `hl_measure.py`):
  **`|label|<100` (equal), `|label| 100-500`, `|label|>=500`**, plus
  piece-count buckets **`>=20` / `10-19` / `<10 (endgame)`**. **`|label|>=300`
  is NOT in the canonical list.** The in-slice ∩ decisive intersection is kept
  **only as a separately named intersection guard `additive_label_ge_300`**
  (pipe-free markdown name; formerly written with pipes, which break markdown
  tables), reported separately from the canonical buckets; its no-regression
  threshold is set by the master at admission (proposal: same +2%).
- Guards: full dev within **+0.5%**; **no canonical bucket regresses >+2%**
  (PR #12 rule 2) — canonical list as above.
- **Guards:** startpos term identically 0 (gate closed — verified);
  turn-independence; mirror symmetry under color swap; oracle suite unchanged;
  clippy clean; zero-alloc stack-only hot path; win-flip pins (mate-dominant
  scores preserved); combined-range pins asserting the derived **−50..+40 cp**
  envelope over phase 0..2400 × 64 squares.
- **Discontinuity pin FENs (all verified: valid FENs, gates, per-side bonuses
  and NET jumps computed mechanically; K=10, white king d4 centrality 3,
  black king centrality 0 in every pin so NET = white per-side):** 
  - npm boundary (npm=2400 not achievable queens==0; achievable straddle
    2330/2420): ON `R3R3/7k/8/8/3K4/8/8/R1BR4 w - - 0 1` (queens=0, npm=2330,
    rooks=4; white d4 +30, black h7 c=0 +0 → **NET +30**) vs OFF
    `6k1/8/8/8/3K4/8/8/RNNNNNN1 w - - 0 1` (queens=0, npm=2420, rooks=1,
    black g8 c=0 → **NET 0**) → NET jump **30**. (Superseded ON variant with
    black king g7: white +30 / black +10 / **NET +20** — labeled per the
    per-side rule above, not used as a pin.)
  - queen capture: BEFORE `6k1/8/8/8/3K4/8/8/R2Q4 w - - 0 1` (queens=1 → OFF,
    NET 0) vs AFTER `6k1/8/8/8/3K4/8/8/R2r4 w - - 0 1` (queens=0, npm=1000,
    rooks=2, black g8 c=0 → ON, **NET +30**) → NET jump **30**;
  - last-rook capture: BEFORE `6k1/8/8/8/3K4/8/8/R7 w - - 0 1` (rooks=1 → ON,
    black g8 c=0 → **NET +30**) vs AFTER `8/8/8/8/3K4/8/8/k7 w - - 0 1`
    (rooks=0 → OFF, black a1 c=0 → NET 0) → NET jump **30**.
- **Resources:** one CPU (`Threads=1`), **jobs≤2**, fast static screen
  **≤15 min** wall; movetime/winrate gates **only** in the master's exclusive
  pookie windows — never local.

## 8. Admission gate — strict, BEFORE ANY engine evaluation

1. **Master written admission** of this exact card (term shape + pin +
   variant choice + slice + decision rules frozen). **This document is not
   admission and authorizes no implementation.** e6b-review rev2 is a
   CONDITIONAL GO for docs only and explicitly **NOT pre-registrable** as-is.
2. **Fresh panel drawn and pre-registered by the master** from previously
   unused data (seed + hash fixed, zero dev/heldout overlap count-only,
   candidate commit + binary hashes fixed, decision rules fixed) per the
   PR #12/A7 pattern — the A7 panel does not admit this card.
3. **V4 PENDING:** the panel/exclusions manifest for this card is **V4,
   currently PENDING**. The approved **V3** manifest referenced in
   `FRESH_HOLDOUT_PROTOCOL.md` is **not final** for this card and **must not
   be cited as final**; the master must supply the V4 exclusions SHA-256/count
   before any panel draw.
4. **Branch normalized and rebased onto latest main** (rev 4: soft reset to
   `2a07daf` + single commit; `src/` byte-identical to `79f1364` — §3); re-verify
   if main moves again before admission.

**No static screen, search screen, fastgate, match, or any other engine
evaluation of this card may run until all four hold.**

## 9. Falsification (aligned with the §5 PRACTICAL-BAR framework)

- **KEEP iff:** observed in-slice MAE improvement **≥ 55 cp at n ≥ 200** AND
  matched-pair improvement **≥ 75 cp (exactly) at ≥ 100 pairs** AND all §7
  guards pass.
- **REJECT/PARK** if either practical bar is missed or any guard fails
  (failing a pre-registered target = REJECT/PARK for that exact hash, per
  batch rules).
- **Auto-withdraw as inconclusive** if n < 200 or pairs < 100 (§5); an
  underpowered null is not a KEEP (`experiments/e4/e4b-verdict.md`).
- The one-sided α=.05 test (critical ≈ **34.9 cp** position-level / ≈ **49.4
  cp** pair-level) is reported **separately as secondary evidence only** and
  is **never** the KEEP rule.

## 10. Prior art / de-dup (extended per e6b-review; master rulings recorded)

- **LIVE tapered king — direct interaction, designed explicitly (§4):**
  `src/eval.rs:134 tapered_king_value`, `KING_TAPER_CAP = 2400`, live tables
  MG −50..+30 / EG 0..+10, from commit `bb4e21b` (E1-H1). The new term is
  additive **after** this function with the existing term unchanged; the exact
  combined envelope **−50..+40 cp** over phase 0..2400 × 64 squares is derived
  in §4, including the phase=2400 fully-middlegame caveat.
- **Master adjacency ruling (recorded):** **E1 (tapered king) and Card A are
  related but NOT automatic duplicates**; the live `tapered_king_value`
  interaction is direct and is designed explicitly in §4 rather than waved
  away.
- **Card A (king ray/battery, BASELINE_E8.md)** — MG king-exposure
  *penalties*; this card is an EG king-*activity bonus* gated queens==0 —
  related per the ruling above, mechanism distinct; master confirms at
  admission.
- **E4 research-eval §1.15** — "Endgame: king activity (centralization +
  king-pawn tropism)": centralization via eg PST typically **+5..+15 cp**
  toward center; tropism 6:3:2; pitfall noted there: "morue already has a
  tapered king PST — verify the eg table actually rewards centralization"
  (done in §2: live EG table spans only 0..+10). This card implements only
  the centralization component, no tropism.
- **scout3 Card 8 (king-passer proximity)** — DEFERRED as duplicative of
  E5-c/E4 §1.15 (`experiments/scout3-cards.md`); this card has no passer-
  proximity term.
- **E5-c (`endgame_king_bonus` mop-up + king-pawn tropism, gated
  |material_balance| ≥ 300)** — verdict SCREEN WITH FIXES
  (`experiments/e5/e5c-mopup-review.md`: dead-draw gate violation up to +49 cp
  phantom in the label-equal bucket; screen order matters); per
  `experiments/scout3-cards.md` the E5-c line **failed screen**. **Not live on
  main** (`src/eval.rs` last changed by E2-a `32e4ae1` / E1-H1 `bb4e21b`).
  R1 differs: symmetric both-sides bonus, gate queens==0 AND npm≤2400 AND
  rooks≥1 (no material-imbalance gate), no tropism, no mop-up; master must
  rule on overlap with the failed E5-c line at admission.
- **Positive passer line closed** (E5-a/a2/a3, blocked-passer zeroing,
  blockade tables) — this card has **no passer term**. **Card C trade-down /
  Card T threat matrix** — different mechanisms. **E5-b OCB win guard
  (refuted)** — R3 adjacency only. **scout3 Card 7 flood-fill (REJECTED)** —
  no flood-fill here. **E2-d flat rook open-file (FAILED), E7-T1 rook-7th
  (REVERTED)** — no rook-file term in this card.
