# E6-REVIEW — E6-b (Texel-style joint weight tuner) — adversarial independent review

Reviewer: independent adversarial reviewer (read-only on source; local only; no ssh;
no commit/push; this file is the only file created). Worktree: `/Users/thibaut/ws/morue-e6b`,
branch `e6-b`, base main @ 4973875. Pre-registration: `/Users/thibaut/ws/morue/BASELINE_E6.md` §E6-b.
Implementer log: `E6-LOG.md`. Review date: 2027-01-01 (session date).

Method: every quantitative claim below was **re-derived independently** — my own MAE/bucket
script (shares no code with `tools/tune_weights.py`), my own hand-computation of test pins
from the raw tables in `src/eval.rs`, adversarial tests of the patcher run against a /tmp
copy of `eval.rs` (worktree source never modified), regeneration of the data slices from
`/tmp/sample_dev.tsv`, and re-runs of tests/clippy/bench/oracles/self-play on both binaries.

---

## 0. Verdict

**SCREEN WITH FIXES** — confidence **HIGH (≥0.9)** on all correctness/verification findings
(every claim reproduced exactly, independently); **MODERATE (0.6)** on the playing-strength
risk of `PST_SCALE=50` (no local strength evidence exists by design — that is what the
screen is for).

No BLOCKERs. The engine diff is correct, lean, and honestly documented; the tuner is
mechanically sound; every number in `E6-LOG.md` reproduces to 4 decimals under my
independent pipeline. The "fixes" are **screen conditions, not code changes**:

1. **Full dev is burned for model selection** (MAJOR-1) — the pookie screen must treat the
   **SEALED heldout as the primary accept/reject signal**, full dev as confirmation only.
2. **`PST_SCALE 100→50` carries an untested playing-strength risk and a quantified
   shrink-toward-zero signature** (MAJOR-2) — the repo's own ship rule (PLAN.md:92:
   "an eval edit stays only if held-out MAE improves AND slow-loop winrate does not
   regress") requires a **slow-loop winrate gate + fixed-depth A/B before any merge**.
3. Watch the **decisive bucket and static Spearman on the sealed heldout** (shrinkage
   signature, §5) and enforce the **composition guard** if any E6-a/E6-c term merges (§6).

If the sealed heldout or the winrate gate fails: revert `PST_SCALE` to 100 (keep
`BISHOP_PAIR_BONUS=29` — verified real on all slices, §1 — plus the refactor and tools,
which stand alone).

---

## 1. Independent verification results (claim → my result)

| # | Claim (E6-LOG.md) | My independent result | Status |
|---|---|---|---|
| 1 | `cargo test --release` 140+4 pass, 6 ignored perft, clippy 0 warnings | Re-ran: 140 passed + 4 passed (uci_cli), 6 ignored pass, clippy clean | ✅ exact |
| 2 | Baseline full dev 138.6132, equal 107.3045 (n=38,921), endgame 158.4295 (n=11,844), decisive 403.6245 (n=4,327) | My script + reference binary `/Users/thibaut/ws/morue-main-ref/moruesec` on `/tmp/sample_dev.tsv` (sha256 `beeb97…` verified): **identical to 4 decimals, all ns identical**; matches canonical `experiments/metrics.csv` rows (main-pre-E3: 138.6 / 107.3 n=38921 / 158.4 n=11844) | ✅ exact |
| 3 | Baseline subsample 139.2260 / heldout-local 141.4225 (+ all buckets) | Reproduced exactly (139.2260; 109.1473/160.0396/392.5140 n=2505/757/286; 141.4225; 108.6081/152.7708/425.1230 n=1661/506/187) | ✅ exact |
| 4 | V2b: subsample 135.8087, heldout-local 137.5745 (dec 433.00, +1.85%), full dev 135.0403 (−2.58%; equal 101.99 −4.95%, endgame 156.78 −1.04%, decisive 409.88 +1.55%) | Reproduced exactly with the e6b binary: 135.8087 / 137.5745 (dec 433.0000) / 135.0403 (101.9940 / 156.7837 / 409.8787); all Δ% arithmetic checks out | ✅ exact |
| 5 | Subsample 3000 seed 42, heldout 2000 seed 43 from complement, disjoint; sha256s pinned | Regenerated from `/tmp/sample_dev.tsv` with `make_tune_subsample.py` → **sha256 identical** (`37037570…`, `db1007c4…`; idx sha `2657f5af…` matches log). FEN-level overlap sub∩heldout = **0**; no duplicate FENs anywhere; no conflicting labels | ✅ exact |
| 6 | Labels White-perspective, no turn adjustment needed | Pearson r vs engine scores positive for **both** sides to move (full dev: w 0.280, b 0.265); exact canonical reproduction would be impossible with flipped labels | ✅ verified |
| 7 | 138 candidates, 57 accepts (B10 R10 Q10 N9 PST7 PAIR6 CAP5), 0 cache hits, V0={N274 B268 R438 Q838 PAIR29 CAP2406 PST50}, V1=pass-1 endpoint | Reconstructed **both V0 and V1 from the DECIDE rows alone**; all 70 accept/reject decisions consistent with the documented strict-improvement rule (incl. tie-rejects); accepts per gene sum to 57; `candidates_evaluated: 138`, cache_hit count 0 | ✅ exact |
| 8 | Marker-verified patching (by name, exactly-one-match, inside markers, re-parse, pristine start, restore on exit, backup) | Adversarial tests on a /tmp copy: duplicate gene line, missing end marker, out-of-bounds value, fake `const` line inside a comment → **all fail loud** (RuntimeError); round-trip and re-patch-from-patched show no drift; backup file exists with start genes (PAIR 40, PST 100); `build_s` mean 0.724 s over 138 builds (real recompiles; no-op build is 0.02–0.03 s) | ✅ robust |
| 9 | ~20 updated test pins (hand-computed via oracle) | I hand-computed ~20 pins **from the raw tables in `src/eval.rs`** (not from comments): cap boundary 2417 and the cap=2401 counterfactual 2416; promotion 125/903/308/−125/−903; en passant 2/115; castling 12/6/−12/−6; Ruy Lopez 7; bishop pair 669/−669/320/999/349; king EG 5/0; MG endpoint 20; intermediate 6; taper cases −5/−15/9; piece values 322/335/502/902/98/102; turn-independence 440; depth-3 search 25 (= 5+5−5+20 entry-by-entry) — **all match the new test values** | ✅ honest |
| 10 | eval_oracle.py validated 5000/5000 vs both binaries | On my own 628-FEN sample (479 random dev + 149 test FENs): **622/622 valid FENs match** both old-genes-oracle vs reference and current-oracle vs e6b. (6 "mismatches" were malformed FENs from my own crude extraction — engine says ERROR, oracle doesn't validate input; see MINOR-3.) Oracle with V2b genes vs reference binary matches only 65/628 → confirms the genes semantically differ between binaries | ✅ verified |
| 11 | Mirror symmetry + turn-independence preserved under PST_SCALE=50 | Binary-level: 61/61 exact negations on random dev positions + kiwipete via python-chess `Board.mirror()`; same FEN with `w`/`b` to move → identical scores (322/322, 52/52, −11/−11); new test `test_eval_pst_scale_preserves_mirror_symmetry` passes | ✅ verified |
| 12 | Bench d6: max \|Δ\| 22 cp, no bestmove flips, mate preserved | Re-ran both binaries: ref and e6b columns reproduce the log **exactly** (startpos 63444→59776 cp0; kiwipete 780305→639914 cp70→cp48; bookexit1 cp35→cp18; bookexit2 cp−15→cp−7; krk mate3 e2f3 both; pawn_endgame cp95→cp97; tactical cp5→cp3). Max \|Δ\| = 22 (kiwipete), zero flips | ✅ exact |
| 13 | UCI oracles preserved (KRK mate3; stalemate cp0 bestmove e6f7 at d4/6/8) | Reproduced byte-for-byte: stalemate ref nodes 258/974/2568 vs e6b 258/1011/2479, scores cp0 and bestmove e6f7 identical at all depths; KRK identical | ✅ exact |
| 14 | Self-play vs greedy 8W 0D 0L (seed 42) | Re-ran: 8W 0D 0L, all checkmates | ✅ reproduced — but **weak evidence class** (greedy opponent; see MAJOR-2) |
| 15 | BISHOP_PAIR_BONUS 40→29 "small" (log: ΔMAE ≈ −0.05 cp) | My exact counterfactual (PAIR enters linearly: eval(40) = eval(29) + 11·(W2−B2)): PAIR=29 beats 40 on **all three slices** — full dev 135.0403 vs 135.2930 (−0.25), subsample −0.33, heldout-local −0.40; 5,053 pair-imbalance positions in full dev → the change is **real, generalizing, small** (log understated it) | ✅ justified |
| 16 | KING_TAPER_CAP 2406 "unreachable", kept at 2400 | Verified sound: phases are sums of {320,330,500,900} → always multiples of 10, so `phase == 2406` never occurs; CAP still enters the taper division (V2a vs V2b differ by 0.001 cp full-dev MAE — measured); keeping 2400 preserves the cap-boundary test's semantics (`phase == CAP` reachable at Q+3R) | ✅ sound |

**No claim failed verification.** The implementer's measurement pipeline is honest and
accurate; the log's disclosures are complete.

---

## 2. Findings

### BLOCKERs
None.

### MAJOR-1 — Full dev (and heldout-local) were used for variant selection → full dev is burned; sealed heldout must be the primary screen signal
- **Evidence**: `E6-LOG.md` §4: *"Disclosure: variant selection used local full-dev and
  heldout-local evidence (the brief explicitly permits running the full dev locally…)"*;
  §4 table shows V0/V1/V2a/V2b all measured on full dev with bucket Δ, and V2b chosen
  partly because its full-dev decisive Δ (+1.55%) passes the +2% guard while V1's (+2.07%)
  fails. `BASELINE_E6.md` §E6-b guards: *"tune on the subsample ONLY; main agent verifies
  on full dev + sealed heldout spot-check"*.
- **What is clean**: the coordinate descent itself saw subsample MAE only — verified from
  the code path (`Tuner.evaluate` evals only `self.fens` from `--tsv`; `--verify-tsv`
  scoring happens **after** the descent loop, so it cannot influence the path) and from the
  log structure. The 138.61 baseline number comes from the canonical panel
  (`experiments/metrics.csv`, main-pre-E3 138.6 clean) and my exact reproduction; it
  influenced gene choices **only through variant selection**, not the descent.
- **Consequence**: the pookie full-dev re-measurement is confirmatory only (deterministic —
  I reproduced it exactly), not an independent test. The selection leaked a small number of
  bits (choice among {V0, V1, V2a, V2b} on the pre-registered guard metric), but the
  pre-registered protocol assigned that decision to the main agent.
- **Mitigations (why not BLOCKER)**: explicit honest disclosure; tiny variant set; sealed
  heldout (11,694) never touched and remains fully independent; everything deterministic
  and reproduced. **Required screen behavior**: sealed heldout = primary accept/reject;
  full dev = confirmation. Also confirm on pookie that sealed heldout ∩ sample_dev.tsv = ∅
  (not verifiable locally — the sealed set is not present locally).

### MAJOR-2 — PST_SCALE 100→50: shrink-toward-zero signature quantified; playing-strength impact untested
- **Evidence for the degeneracy reading** (my measurements + log):
  - The descent moved **every material gene down monotonically** and `PST_SCALE` hit its
    lower safety bound (50) **while still improving** (`E6-LOG.md` §3, §6.2; `tune_log.tsv`
    pass-2 PST rows show bound-skips) — the objective wanted to keep shrinking toward 0.
  - On these labels the **predict-0 floor beats the engine**: mean|label| = 73.35
    (subsample) vs engine MAE 139.23 (`E6-LOG.md` §1.4) — MAE on an 84%-equal sample
    mechanically rewards shrinkage (the degeneracy `EXPERIMENTS.md` already documented).
  - **My Spearman measurement**: full-dev static Spearman **degrades** 0.2995 → 0.2929
    (−0.0066) and sign-agreement slightly (0.3305 → 0.3287) while MAE improves −2.58%.
    MAE-up/Spearman-down is the shrinkage fingerprint; Spearman is shrinkage-robust.
  - Decisive bucket regresses on **all slices including train** (subsample +1.78%,
    heldout-local +1.85%, full dev +1.55%) — systematic shrinkage effect, not overfitting.
- **Evidence for the genuine-calibration reading**: the PST_SCALE signal is monotone across
  step sizes and both passes, and generalizes across train/heldout-local/full-dev; Texel-style
  fitting against depth-≥30 cloud labels (PLAN.md hygiene rules: deepest "cp" eval, depth≥30,
  |cp|≤2000) legitimately down-weights static PSTs that double-count what search already prices.
- **Why this must gate the merge**: PSTs are the eval's *only* positional term (development,
  king safety via the MG king table). Halving them weakens positional discrimination at every
  search node; static MAE vs deep cloud labels is **not a strength proxy**. Local strength
  evidence is absent by construction: bench d6 shows no bestmove flips (shallow, 7 positions),
  and self-play 8/8 vs **greedy** cannot detect PST-halving damage. The repo ship rule
  (PLAN.md:92) requires slow-loop winrate non-regression — **not yet measured anywhere**.
- **Demand**: fixed-depth fastgate A/B (e.g. `match.py --depth` mode vs fresh main reference)
  **and** the @200 ms slow-loop gate (METRICS.md panel #4) on pookie before merge. If winrate
  regresses → revert PST_SCALE to 100; PAIR=29 + refactor + tools stand alone (§1 row 15).

### MINOR-1 — PST_SCALE truncation plateau: 50 and 51 are semantically identical
For every table entry with |raw| < 100 (all entries; tapered king values are bounded by
max|MG|=30), `trunc(raw·50/100) == trunc(raw·51/100)`. Verified analytically and empirically:
`tune_log.tsv` seq 204 (PST 50) and seq 210 (PST 51) both score MAE 129.1027. The log's
step-1 "+1" probes at the bound were **semantic no-ops interpreted as measurements**
("reject" on a tie). The binding-bound conclusion itself rests on real step-16/8 moves
(69→53→50), so it stands — but the gene's effective resolution near 50 is ~2 percent-units,
and future sweeps should use steps ≥2 there. (`tools/tune_weights.py` GENES bounds;
`src/eval.rs` `piece_square_value`.)

### MINOR-2 — MAE-protocol equivalence with `hl_measure.py` verified only indirectly
`hl_measure.py` is pookie-only (PLAN.md:100: `~/hl_measure.py`), not present locally, so I
could not diff formulas directly. Indirect verification is strong: my independent script
reproduced the canonical full-dev numbers **exactly** (138.6132 / 107.3045 n=38,921 /
158.4295 n=11,844 / 403.6245 n=4,327 — matching `metrics.csv` canonical rows and bucket ns),
which pins the bucket edge definitions (|label|<100, <10 pieces, |label|≥300) on this data.
Residual risk low but nonzero; the pookie screen re-runs the canonical tool anyway.

### MINOR-3 — `eval_oracle.py` is not fully independent and will silently stalen after sibling merges
- It **parses tables and genes out of `src/eval.rs`** (`tools/eval_oracle.py:36-60`) — independent
  of the Rust *logic*, but shares the *data*; a table-content error would be invisible to
  oracle-vs-binary validation (mitigated by the pre-existing full-table EG pin and my
  hand-computations, §1 row 9).
- It models **only** material + PST + bishop pair. After any E6-a (KPK blend) or E6-c
  (recognizer) term merges, the oracle is silently wrong on those positions — `check` mode
  will fail loud (good), but pins *derived* from it would be wrong. Re-validate/re-extend
  the oracle at any composition merge.
- No input validation: malformed FENs produce scores (or an `IndexError` crash) where the
  engine prints ERROR — observed on 6 invalid FENs from test-source extraction. Tool-robustness
  nit only; never bit the implementer's valid-FEN workflow.

### MINOR-4 — No post-build canary that the rebuilt binary reflects the patched constants
`Tuner.evaluate` (`tools/tune_weights.py`) does patch → build → batch-eval with re-parse
verification of the *file*, but never probes the *binary* (e.g., one canary FEN whose score
must move as the oracle predicts). Empirically mitigated: mean build 0.724 s (real
recompiles), 138 distinct vectors → distinct MAEs except the explained plateaus/ties
(MINOR-1, CAP-noise ties), and my end-to-end reproduction of every logged MAE. Suggest a
one-FEN probe in `evaluate()` as cheap insurance for future runs.

### NIT-1 — Log phrasing: "138 CAND rows" vs actual 141
`tune_log.tsv` has 141 CAND rows = 138 evaluated + 3 bound-skip rows (empty MAE), plus 70
DECIDE + 1 BASE = 212 data rows. Substance is correct (`candidates_evaluated: 138`, 0 cache
hits — both verified); the "138 CAND rows + 70 DECIDE rows + baseline" phrasing in
`E6-LOG.md` §1.3/§3 is imprecise.

### NIT-2 — `.gitignore` does not cover `tools/tune_*.tsv`
`git add -A` would sweep in ~290 KB of dev-panel data (tune_subsample.tsv 146 KB,
tune_heldout_local.tsv 97 KB, tune_log.tsv 45 KB). Decide deliberately (see §3); don't let
it happen by accident.

### NIT-3 — Positive notes worth recording
Honest negative result reported (V0 protocol endpoint fails its own bucket guard); binding
bound disclosed; CAP-unreachability reasoning sound and verified; variant fallbacks
documented; nps correctly flagged as contested and not interpreted; no remote access; nothing
committed/pushed.

---

## 3. SIMPLICITY assessment (dedicated)

**Engine core — excellent, philosophy-aligned.** `git diff --numstat`: `src/eval.rs` +73/−31,
`src/main.rs` +140/−74. Of the eval.rs delta, the **actual logic change is ~10 net lines**:
9 `const` declarations (the gene block, mostly WHY-comments in repo style), rerouting six
`material_value` match arms through named constants, moving `KING_TAPER_CAP`, and one
multiply-wrap `(raw * PST_SCALE) / 100` in `piece_square_value` (`src/eval.rs:166-176`).
**All** main.rs changes are inside `mod tests` (pin updates + one new, well-designed test).
Small functions, explicit constants, eval-first: this is what the philosophy asks for.

**PST_SCALE gene — lean and correctly chosen over the alternative.** One const + one multiply;
the truncation odd-symmetry subtlety is documented in the code and pinned by a dedicated test
(odd raw entries + turn-independence at PST≠100). The simpler-looking alternative — baking
the 50% into the six 64-entry tables — was correctly rejected: it loses tunability, churns
384 table entries, and loses precision anyway (odd raw values truncate). Lasting complexity
is minimal; the gene is a permanent, documented knob future tuners must know about (and
siblings inherit inside `piece_square_value` — see §6). Keep it.

**Tools — proportionate, with one maintenance caveat.** 763 lines of Python
(`tune_weights.py` 494, `make_tune_subsample.py` 80, `eval_oracle.py` 189) + ~290 KB data.
The pre-registered guard explicitly requires the tuner + search log in `tools/`, so this is
sanctioned machinery, not scope creep; the patching robustness requirements (markers,
re-parse, bounds, restore, backup, per-candidate logging) justify most of the 494 lines.
Caveat: `eval_oracle.py` is a **second implementation of the eval** that must be re-validated
whenever eval.rs logic changes (MINOR-3) — acceptable for a tools/ oracle, but it is the one
piece of machinery with ongoing maintenance cost.

**Commit policy recommendation**: commit `tune_weights.py`, `make_tune_subsample.py`,
`eval_oracle.py`, `tune_log.tsv`, `tune_result.json` (pre-registered: "tuner script itself
committed to tools/ with its search log"). For `tune_subsample.tsv` / `tune_heldout_local.tsv`:
they are deterministically reproducible from `/tmp/sample_dev.tsv` via pinned seeds+sha256,
but that source lives on pookie, not in the repo — so committing the slices (≈240 KB) buys
repo-local reproducibility of the exact tuning run at the cost of publishing dev-panel
subsets. Either is defensible; **decide explicitly and add a `.gitignore` entry if not
committing** (NIT-2).

**Would a simpler approach have captured most of the benefit? Yes.** The dominant surviving
signal is one gene (PST_SCALE); a PST_SCALE-only (or PST_SCALE+PAIR) sweep — ~10–20
candidates instead of 138 — would have found 100→50 **without** the material-shrinkage
excursion (V0) that had to be post-hoc reverted via rule-5 variants. Process recommendation
for future tuning rounds: given the documented predict-0 degeneracy on this label
distribution, pre-register "material values fixed" (or add a shrinkage-robust objective —
Spearman or Huber — alongside MAE) so the descent cannot win by shrinking. This is a
process simplification, not a defect of the left-in diff (V2b is already the simple endpoint).

---

## 4. Overfitting / leakage deep-dive (review question a)

1. **Subsample vs heldout-local disjointness: VERIFIED clean.** Seeds 42/43, complement
   drawing, sha256-pinned, regenerated bit-identically by me; FEN-level overlap 0; no
   duplicate FENs; no conflicting labels. Both slices are subsets of full dev (disclosed).
2. **Provenance of 138.61**: canonical panel value (`metrics.csv` main-pre-E3 138.6 clean;
   E2-a 138.6), reproduced exactly by my own pipeline from `/tmp/sample_dev.tsv`
   (sha256-verified). It influenced gene choices **only via variant selection** (MAJOR-1);
   the descent itself is subsample-only (verified from code + log structure).
3. **Decisive-bucket +1.55% residual: yes, a warning sign.** It is present on train too
   (+1.78% subsample, +1.85% heldout-local, +1.55% full dev) → systematic shrinkage, not
   classic overfitting; expect ~+1.5–2.0% on the sealed heldout against a +2% guard.
   Corroborated by my Spearman degradation measurement (−0.0066 full dev). The pookie screen
   must check the **sealed-heldout decisive bucket specifically** and reject if >+2%
   (pre-registered guard), and should record static spearman/sign heldout (panel metric #2)
   with an A4-style Spearman band (−0.01) applied as a transparent amendment.
4. **Sealed heldout disjointness from sample_dev.tsv: NOT verifiable locally** (sealed set
   not present locally) — pookie must confirm before interpreting heldout numbers.
5. **Search-MAE slice note**: METRICS.md panel #3 uses the *first 2000 of sample_dev.tsv* —
   inside the (now burned) dev universe. Fine per protocol for a search-MAE screen, but
   interpret with the MAJOR-1 caveat; it is not an independent generalization check.

---

## 5. PST_SCALE 100→50 deep-dive (review question b)

- **Semantics**: halves every PST entry including both king tables (applied after tapering);
  truncating division is odd-symmetric → mirror symmetry exact (verified 61/61 at binary
  level); reads no turn state → turn-independence exact (verified). Win-flip protection:
  material unchanged, mate scores untouched (KRK mate3 and stalemate oracles identical);
  bench max |Δ| 22 cp, no flips. Contract preserved.
- **Genuine calibration or label artifact?** The MAE evidence **cannot distinguish** the two
  (MAJOR-2): binding lower bound, monotone material shrinkage in the same run, predict-0
  floor below the engine's own MAE, Spearman down while MAE up, decisive bucket up on all
  slices. Labels are depth-≥30 cloud evals; fitting them with a static eval is inherently
  lossy, and MAE-vs-deep-labels is not a strength proxy. The honest statement is: *the
  direction (PSTs over-weighted relative to deep labels) is plausible and consistent; the
  magnitude (exactly half, bound-limited) is suspect.*
- **Playing strength**: untested locally and untestable vs greedy. PSTs are the only
  positional guidance in search (development, king safety). Demand before merge:
  (i) fixed-depth fastgate A/B vs fresh main reference (`match.py --depth`, paired
  book-exit FENs, colors reversed); (ii) the @200 ms slow-loop winrate gate (ship rule,
  PLAN.md:92; METRICS.md panel #4: 40 games vs SF19 + fresh-reference A/B in the same
  exclusive pookie window). If either regresses → revert PST_SCALE to 100.

---

## 6. Composition risk with E6-a / E6-c (review question e)

- **Textual**: all three diffs are against the **same base blob** (`eval.rs` index 5719a40 in
  all three worktrees) → merging any two produces conflicts in `src/eval.rs` (E6-b's gene
  block sits exactly where E6-a restructures `impl Evaluate` and where E6-c adds the material
  census) and in `src/main.rs` tests (all three update pins). Conflicts are certain but
  localized; resolution must preserve all three pin sets.
- **Semantic**:
  - **E6-a** (KPK bitbase, `Blend{cap:300}` live gene) wraps `evaluate` as
    `classical_evaluate` + bitbase blend. Its blend cap was calibrated against **unscaled**
    classical scores; under PST_SCALE=50 the classical component shrinks → blend behavior
    shifts. Must be rebased onto the gene-block layout and re-measured.
  - **E6-c** (KQKP/KBNK/fortress recognizers) adds terms **outside** `piece_square_value`
    → they do **not** inherit the ×0.5 scale (as E6-LOG §7 predicts), but their caps/bonuses
    (KQKP_WIN_BONUS, FORTRESS_DRAW_CAP, KBNK distance scale) were calibrated against
    unscaled scores → relative meaning shifts.
  - **Stale weights**: E6-b's tuned constants were fit on the pre-E6 term set. If any
    E6-a/E6-c term merges, **re-run `tools/tune_weights.py tune` (with the new terms added
    to GENES) before trusting the tuned values** — E6-LOG §7 says the same. Additionally
    `eval_oracle.py` becomes stale on recognizer/bitbase positions (MINOR-3).
- **Merge-order recommendation**: screen and merge **E6-b first** (most protocol-complete;
  its gene block gives siblings a stable, name-based patching target), then re-base E6-a/E6-c
  onto the gene-block layout, then re-run the tuner + the full canonical panel after any
  combination. Never merge sibling eval terms while keeping E6-b's constants un-retuned.
  Prefer at most one E6 eval-term change per screen cycle, with metrics.csv re-baselined
  between (METRICS.md rule 4).

---

## 7. What the pookie screen must check (checklist)

1. **SEALED heldout (11,694) — PRIMARY signal** (full dev burned, MAJOR-1): static MAE +
   equal/endgame/decisive buckets + spearman + sign. Pre-registered rule: accept only if
   heldout does not regress. Specifically: decisive bucket (expect ~+1.5–2.0%; **>+2% →
   reject**), static spearman (my full-dev delta −0.0066; apply A4-style −0.01 band as a
   logged amendment), sign agreement.
2. Confirm **sealed heldout ∩ sample_dev.tsv = ∅** before interpreting (not locally verifiable).
3. **Full dev confirmation** (deterministic; I reproduced): expect 135.0403 full / 101.99
   equal / 156.78 endgame / 409.88 decisive (+1.55%); target "beyond +0.5% band" met at
   −2.58%; no bucket >+2%.
4. **Search MAE@200 ms** (`search_eval.py mae --limit 2000 --movetime 200`, first 2000 of
   sample_dev, reset-per-position, exclusive window) within **A4 band**: MAE within +2% AND
   Spearman within −0.01 of a fresh main reference (BASELINE_E4.md Amendment A4).
5. **Playing-strength gates for PST_SCALE=50 (ship rule, PLAN.md:92)** — mandatory before
   merge: (i) fixed-depth fastgate A/B vs fresh main reference (`match.py --depth`, paired
   book-exit FENs, colors reversed); (ii) @200 ms slow-loop gate: 40 games book-exit paired
   vs SF19 + fresh-reference self-contained A/B in the same session (METRICS.md panel #4),
   with two-proportion z/p. Self-play vs greedy is not a substitute.
6. **Bench d8** (panel #5) + nps @100 ms in an exclusive window (nps contested locally).
7. **Overfitting checks**: train vs sealed-heldout gap; decisive-bucket trend across
   subsample/heldout-local/full-dev/sealed; static spearman/sign heldout vs dev.
8. **Composition guard**: if any E6-a/E6-c term is merged in the same cycle → re-run the
   tuner (new genes) + full panel before trusting constants; re-validate `eval_oracle.py`.
9. **On merge**: append panel rows to `experiments/metrics.csv` in the same commit
   (METRICS.md rule 4); execute the tools/*.tsv commit policy deliberately (§3, NIT-2).

---

## 8. Summary classification

| Severity | Count | Items |
|---|---|---|
| BLOCKER | 0 | — |
| MAJOR | 2 | MAJOR-1 full dev burned by variant selection (disclosed; sealed heldout must be primary); MAJOR-2 PST_SCALE=50 shrinkage signature + untested playing strength (winrate gate required) |
| MINOR | 4 | MINOR-1 PST_SCALE 50≡51 truncation plateau; MINOR-2 hl_measure.py equivalence indirect only; MINOR-3 oracle shared-data/staleness/no-validation; MINOR-4 no post-build canary |
| NIT | 3 | NIT-1 log row-count phrasing; NIT-2 .gitignore gap for tune TSVs; NIT-3 positive honesty notes |

**Verdict: SCREEN WITH FIXES** (screen conditions in §0/§7; no code changes required).
Confidence: HIGH (≥0.9) on correctness/verification — every claim independently reproduced;
MODERATE (0.6) on strength risk — unresolved by design until the pookie gates run.
