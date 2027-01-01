# E6-LOG — E6-b: Texel-style joint weight tuner

Branch `e6-b`, worktree `/Users/thibaut/ws/morue-e6b`. Base: main @ 4973875
(same commit as BASELINE_E6.md's reference). Pre-registration:
`/Users/thibaut/ws/morue/BASELINE_E6.md` §E6-b (read from the main worktree;
the file lives there, not in this worktree). Idea source:
`experiments/icca-scout.md` idea #5/#6 (Texel's tuning method; Frank-Walter
and Myrddin precedents). Date: 2027-01-01. Local only; nothing committed,
nothing pushed; no ssh anywhere.

**TL;DR / recommendation:** the pre-registered coordinate descent ran exactly
as specified and its endpoint (V0) improves headline static MAE on train AND
test (−7.3% subsample, −6.7% heldout-local, −7.0% full dev — no overfitting
on the headline metric) **but violates the pre-registered "no bucket
regresses >+2%" guard via the decisive bucket (+3.6% full dev, +3.9%
heldout-local)** — the known MAE shrink-toward-zero degeneracy. Per experiment
rule 5 two variant vectors were tried; the left-in diff is **V2b**
{material N/B/R/Q unchanged at 320/330/500/900, BISHOP_PAIR_BONUS 40→29,
KING_TAPER_CAP unchanged 2400, new gene PST_SCALE 100→50}, which **meets the
pre-registered target locally**: full dev −2.58% (beyond the +0.5% band),
equal −4.95%, endgame −1.04%, decisive +1.55% (within +2%), heldout-local
−2.72% with decisive +1.85%. **KEEP, pending the main agent's pookie screen** —
the MAE targets are screened later by the main agent on pookie (full dev +
sealed heldout spot-check); all local numbers below are deterministic and
should reproduce exactly there. The pure protocol endpoint V0 and its guard
failure are reported honestly below as the negative result for the
unmodified protocol.

---

## 1. Design

### 1.1 Genes (pre-registered list, fixed)

| gene | start | unit | role |
|---|---|---|---|
| `KNIGHT_VALUE` | 320 | cp | material (was an inline literal in `material_value`) |
| `BISHOP_VALUE` | 330 | cp | material |
| `ROOK_VALUE` | 500 | cp | material |
| `QUEEN_VALUE` | 900 | cp | material |
| `BISHOP_PAIR_BONUS` | 40 | cp | flat pair bonus |
| `KING_TAPER_CAP` | 2400 | cp (phase) | king-table taper cap |
| `PST_SCALE` | 100 | percent | **new gene** — no global PST scale existed; added in E6-b |

Pawn stays 100 and king 20000 (not genes; now named `PAWN_VALUE` /
`KING_VALUE` constants outside the marker block). Material values feed
`game_phase`, so N/B/R/Q also move the king taper — part of the joint fit.

### 1.2 Engine-side refactor (behavior-preserving, verified)

`src/eval.rs` was restructured so every gene is one
`const NAME: i32 = <literal>;` line inside a marked block
(`// === TUNABLE GENES ... ===` / `// === END TUNABLE GENES ===`):

- material literals in `material_value` → named constants;
- `BISHOP_PAIR_BONUS` and `KING_TAPER_CAP` moved (with their WHY-comments)
  into the gene block;
- `piece_square_value` now wraps its result: `(raw * PST_SCALE) / 100`.
  Rust i32 division truncates toward zero, which is **odd-symmetric**
  (`trunc(-x) = -trunc(x)`), so the scale preserves mirror symmetry exactly;
  it reads no turn state, so turn-independence holds. Both properties are
  pinned by tests (§5).

Verification that the refactor alone changes nothing: `cargo test --release`
139+4 pass, clippy clean, and full-dev MAE **identical** (138.6132 before
and after; canonical main value 138.6).

### 1.3 Tuner mechanism (pre-registered)

`tools/tune_weights.py` (stdlib only). To score a candidate vector:
patch the gene literals in `src/eval.rs` → `cargo build --release` → one
`target/release/moruesec --eval` process over the subsample FENs on stdin
(one White-perspective cp score per line) → MAE vs the TSV labels.
Measured cost here: build mean 0.72 s (max 0.77 s), batch eval mean 0.16 s
→ **~0.9 s/candidate** (faster than the brief's ~5 s estimate; sibling load
was present throughout, load avg ~4–7).

Patching robustness (design requirement): regex matches **by constant name**
(`const NAME: i32 = <literal>;`), never by value; exactly one match required
per gene; the match must lie inside the TUNABLE GENES markers (markers
re-located after every edit since literal lengths change); the patched file
is re-parsed and must equal the intended vector; patching always starts
from the pristine original content (no drift); literals are formatted with
repo-style underscores (`2_400`) so clippy `unreadable_literal` stays
clean; the original `eval.rs` is restored + rebuilt on every exit path and
a backup copy is written to a temp file (path printed at start). Safety
bounds per gene (rails against degenerate vectors, not expectations):
material [100,1500], pair [0,200], cap [200,6400] (cap must stay > 0 —
`tapered_king_value` divides by it), PST_SCALE [50,150] percent.

Search: coordinate descent, **2 passes × steps [16,8,4,2,1] × 7 genes ×
2 directions**, both directions evaluated from the same base, best accepted
if strictly better (ties keep current). Every candidate logged to
`tools/tune_log.tsv` (138 CAND rows + 70 DECIDE rows + baseline); result in
`tools/tune_result.json`. Subcommands: `genes`, `mae --tsv`, `tune`,
`apply --set NAME=VALUE --check-tsv`.

### 1.4 Data and labels (fixed before tuning)

- Labels: `/tmp/sample_dev.tsv` (exists locally; **not** copied into the
  worktree), 46,553 rows `fen(4-field)\tcp`, sha256
  `beeb97c70cfb9da93073ed682572edd2855889b7bd12089f3c6b9e3af2108fc6`.
  Labels are White-perspective cp (confirmed against
  `tools/search_eval.py`'s convention: engine side-to-move scores are
  negated for Black to compare against White-perspective labels; `--eval`
  prints White-perspective directly, so MAE = mean|eval − label| with no
  turn adjustment).
- **Pipeline validation against the canonical panel**: with the start
  vector, my `--eval`-batch MAE reproduces the canonical `static-v1`
  numbers **exactly**: full dev 138.6132 (canonical 138.6), equal bucket
  107.3045 n=38,921 (canonical 107.3), endgame bucket 158.4295 n=11,844
  (canonical 158.4, <10 pieces). Bucket definitions used throughout:
  equal |label|<100, endgame <10 pieces (FEN letter count), decisive
  |label|≥300.
- Tuning subsample: `tools/make_tune_subsample.py --src /tmp/sample_dev.tsv`
  → `tools/tune_subsample.tsv`, 3000 rows, `random.Random(42).sample(range(n), 3000)`
  over line indices, sorted back to file order; sha256
  `37037570a767121f165c7cb7cb20c6922ebd4e90b949d9390bfb106006a81afd`
  (index-list sha256 `2657f5af6fc9ca0d767e12eda0b31ea5a123cf25c885b288baca67d99f3a5241`).
- Local held-out slice (never tuned on): `tools/tune_heldout_local.tsv`,
  2000 rows drawn with seed 43 from the **complement** (disjoint by
  construction); sha256 `db1007c4e45f9e48aea7bc0ab9da86d3dcf1e668118222927c2159e30e169f03`.
- Predict-0 floor (context for the degeneracy discussion): mean|label| =
  73.35 (subsample) / 74.76 (heldout-local) / 72.13 (full dev); equal-bucket
  labels average only ~10.5 cp while decisive labels average ~540 cp.

## 2. Baseline measurements (start vector, current binary)

Command: `~/.local/bin/uv run --with python-chess tools/tune_weights.py mae --tsv <slice>`

| slice | n | FULL | equal | endgame | decisive |
|---|---|---|---|---|---|
| subsample (train) | 3000 | 139.2260 | 109.1473 (2505) | 160.0396 (757) | 392.5140 (286) |
| heldout-local | 2000 | 141.4225 | 108.6081 (1661) | 152.7708 (506) | 425.1230 (187) |
| full dev | 46553 | **138.6132** | 107.3045 (38921) | 158.4295 (11844) | 403.6245 (4327) |

## 3. The pre-registered tuning run

Command (background process, exit 0, wall 122.9 s):

```
~/.local/bin/uv run --with python-chess tools/tune_weights.py tune \
  --verify-tsv tools/tune_heldout_local.tsv --verify-tsv /tmp/sample_dev.tsv
```

- 138 unique candidate vectors evaluated (0 cache hits), 70 gene-step
  decisions, **57 accepts**. Accepts per gene: B 10, R 10, Q 10, N 9,
  PST_SCALE 7, PAIR 6, CAP 5.
- Full log: `tools/tune_log.tsv` (every candidate's vector + MAE + build/eval
  times + accept/reject). Result: `tools/tune_result.json`.
- Trajectory: baseline 139.2260 → pass-1 endpoint 133.3253 → pass-2 endpoint
  **129.1027 (−7.27%)**. Every material gene and PST_SCALE moved **down**
  monotonically; PST_SCALE hit its lower safety bound (50) in pass 2 while
  still improving — the bound was binding at the end of the pre-registered
  schedule (see §6).
- **V0 = descent endpoint**: {N 274, B 268, R 438, Q 838, PAIR 29, CAP 2406,
  PST_SCALE 50} (movements: N −46, B −62, R −62, Q −62, PAIR −11, CAP +6,
  PST −50).

### 3.1 V0 verification (tuner's own verify step + one extra apply cycle)

| slice | FULL (Δ vs base) | equal | endgame | decisive (Δ) |
|---|---|---|---|---|
| subsample | 129.1027 (−7.27%) | 94.940 | 146.875 | 410.234 (+4.52%) |
| heldout-local | 131.9320 (−6.71%) | 95.230 | 142.494 | 441.781 (**+3.92%**) |
| full dev | 128.9088 (**−7.00%**) | 94.020 (−12.4%) | 145.900 (−7.9%) | 418.275 (**+3.63%**) |

**Train/test gap (headline): small.** Train 129.10 vs heldout-local 131.93
vs full dev 128.91; relative improvement is consistent across all three
(−7.3/−6.7/−7.0%). The gain **generalizes** — this is not classic
overfitting. **But the pre-registered bucket guard fails**: decisive
 regresses +3.63% on full dev and +3.92% on heldout-local (guard: no bucket
>+2%). Mechanism: shrinking all weights moves predictions toward 0, which
mechanically helps the equal bucket (84% of positions, mean |label| ≈ 10 cp)
and hurts the decisive bucket (mean |label| ≈ 540 cp) — the degeneracy
`EXPERIMENTS.md` already documented ("the trivial predict-0 baseline beats
BasicEval because MAE mostly rewards saying equal").

## 4. Variants (experiment rule 5: 1–2 gene-value variants, all reported)

Because V0 missed its target (bucket guard), two variants were constructed
and measured on all three slices with the engine binary
(`tune_weights.py apply --set ... --check-tsv <slice>`):

- **V1** = pass-1 endpoint (a point on the pre-registered descent path, zero
  post-hoc construction): {N 305, B 299, R 469, Q 869, PAIR 26, CAP 2412,
  PST 69}.
- **V2** = material values restored to the pre-registered start values, other
  genes at their descent values — isolates the material-shrinkage effect on
  the decisive bucket. Two sub-variants: **V2a** (CAP 2406 as tuned) and
  **V2b** (CAP kept at 2400, see §6).

| vector | subsample FULL | heldout-local FULL (decisive Δ) | full dev FULL (Δ) | full-dev buckets: equal / endgame / decisive (Δ) |
|---|---|---|---|---|
| baseline | 139.2260 | 141.4225 | 138.6132 | 107.30 / 158.43 / 403.62 |
| V0 (protocol endpoint) | 129.1027 | 131.9320 | 128.9088 (−7.00%) | 94.02 / 145.90 / 418.28 (**+3.63% ✗**) |
| V1 | 133.3253 | 135.5725 | 132.8908 (−4.13%) | 99.43 / 152.19 / 411.97 (**+2.07% ✗**) |
| V2a | 135.8077 | 137.5790 | 135.0392 (−2.58%) | 101.99 / 156.78 / 409.88 (+1.55% ✓) |
| **V2b (left in diff)** | **135.8087** | **137.5745 (−2.72%; dec +1.85%)** | **135.0403 (−2.58%)** | **101.99 (−4.95%) / 156.78 (−1.04%) / 409.88 (+1.55% ✓)** |

Heldout-local buckets for V2b: equal 102.77 (−5.4%), endgame 151.56 (−0.8%),
decisive 433.00 (+1.85%). Subsample buckets for V2b: equal 103.93, endgame
158.79, decisive 399.49 (+1.78% vs train baseline 392.51).

**Reading:** the decisive-bucket regression is driven by the *material*
shrinkage (V2 with original material keeps decisive within +2% while keeping
most of the equal-bucket gain); the robust signal in the run is the
**PST_SCALE reduction** (large, monotone, consistent accepts at every step
size in both passes). V1 shows even a mild material shrink (+2.07%) crosses
the guard. **Disclosure:** variant selection used local full-dev and
heldout-local evidence (the brief explicitly permits running the full dev
locally and asks for the best non-overfitting vector to be left); the sealed
heldout (11,694) was never touched and remains the main agent's screen on
pookie.

## 5. Final diff, test pins, and verification

### 5.1 Applied vector (V2b) — the e6-b diff

`src/eval.rs`: gene-block refactor (§1.2) + `BISHOP_PAIR_BONUS = 29`,
`PST_SCALE = 50` (new), material and `KING_TAPER_CAP` at start values.
`src/main.rs`: test pins updated (below) + one new test. Tools added:
`tools/tune_weights.py`, `tools/make_tune_subsample.py`,
`tools/eval_oracle.py`, `tools/tune_subsample.tsv`,
`tools/tune_heldout_local.tsv`, `tools/tune_log.tsv`, `tools/tune_result.json`.
Nothing committed.

### 5.2 Pin updates — method (independent oracle)

Pins were re-derived with an **independent Python reimplementation of the
eval** (`tools/eval_oracle.py`; tables parsed out of `src/eval.rs`, not
transcribed; Rust truncating division replicated). The oracle was validated
before use:

- old genes (PST_SCALE=100, PAIR=40 overrides) vs the **reference binary**
  `/Users/thibaut/ws/morue-main-ref/moruesec`: **5000/5000** random dev
  positions + **617/617** test-FEN extractions match;
- new genes (as in eval.rs) vs this worktree's binary: **5000/5000 + 617/617**
  match;
- the oracle reproduces **all 48 pre-existing static-eval pins exactly**
  (old values), then emits the new ones; every new pin was additionally
  confirmed by `cargo test` against the real binary.

Updated pins (old → new; raw table entries are scaled by PST_SCALE 50 with
truncation toward zero, e.g. raw +5→+2, −5→−2, +25→+12, −31→−15):

- `test_eval_after_pawn_moves`: 40→**20** (e2 raw −20→−10, e4 raw +20→+10)
- `test_eval_piece_values`: 325→**322**, 340→**335**, 505→**502**, 905→**902**,
  95→**98**, 105→**102**, king case 10→**5**, black knight −325→**−322**
- `test_eval_capture`: 125→**112** (d5 raw +25→+12)
- `test_eval_promotion`: 150→**125**, 908→**903**, 296→**308**, −150→**−125**,
  −908→**−903** (king taper nets raw +18/+6 → scaled +8/+3)
- `test_eval_castling`: 25→**12**, 13→**6**, −25→**−12**, −13→**−6**
- `test_eval_en_passant`: 5→**2**, 130→**115**
- `test_eval_turn_independence_and_kingless`: 460→**440** (both turns);
  1000 and −19_500 unchanged (zero raw PST entries)
- `test_eval_quiet_middlegame`: 15→**7** (bishop f1→b5 raw +15 → s(5)−s(−10))
- `test_eval_bishop_pair`: 660→**669**, −660→**−669**, 310→**320**,
  990→**999**, 350→**349**, 2v2 = 0 unchanged (pair bonus now 29)
- `test_eval_king_endgame_rewards_centralization`: 10→**5**, corner 0 unchanged
- `test_eval_king_taper_endpoints`: 40→**20**
- `test_eval_king_taper_intermediate_phase`: 12→**6**
- `test_eval_king_endgame_table_full_pin`: `EXPECTED_EG` raw 5→**2**, 10→**5**
  (all 128 white/black cases re-verified through the oracle, mirror holds)
- `test_eval_king_taper_endgame_term_at_intermediate_phase`: −10→**−5**,
  −31→**−15**, 18→**9**
- `test_eval_king_taper_cap_boundary`: 2435→**2417** (material 2400 + R e1
  raw +5→+2 + K g1 raw +30→+15; the cap=2401 counterfactual 2434→2416 also
  re-verified via oracle override)
- `test_search_iterative_deepening`: 50→**25**. Mechanism verified by
  reconstructing the depth-3 PV from both binaries (identical: 1.Nc3 Nc6
  2.Nf3, no captures): the endpoint's static eval is purely knight-PST
  asymmetry, raw +50 → scaled +25 (oracle: 50 old-genes / 25 new-genes on
  the endpoint FEN; both binaries' search scores match their oracle evals).
- Unchanged pins re-confirmed by the passing suite: startpos 0, KRvK 500,
  mirror-symmetry battery, kingless 1000/−19_500, 2v2 pairs 0, all mate /
  stalemate / draw / quiescence / pruning search tests.
- **New test** `test_eval_pst_scale_preserves_mirror_symmetry`: locks the
  odd-symmetry of the truncating scale on positions with **odd** raw table
  entries (N b3 raw +5, P b3 raw −5, Q b3 raw +5 — where floor division
  would break negation) plus turn-independence at PST_SCALE≠100.

### 5.3 Verification results (final state)

- `cargo test --release`: **140 + 4 pass**, 0 fail; `cargo test --release
  -- --ignored`: 6 perft tests pass. `cargo clippy --release --all-targets`:
  **0 warnings**.
- Bench d6 vs reference (`tools/search_eval.py bench --engine <bin> --depth 6`):

  | position | ref nodes | e6b nodes | ref score | e6b score | \|Δ\| | bestmove flip |
  |---|---|---|---|---|---|---|
  | startpos | 63444 | 59776 | cp0 | cp0 | 0 | no (b1c3) |
  | kiwipete | 780305 | 639914 | cp70 | cp48 | 22 | no (e2a6) |
  | bookexit1 | 224920 | 255572 | cp35 | cp18 | 17 | no (d4b3) |
  | bookexit2 | 209849 | 229141 | cp−15 | cp−7 | 8 | no (b1c3) |
  | krk | 15438 | 15438 | mate3 | mate3 | mate preserved | no (e2f3) |
  | pawn_endgame | 2311 | 2315 | cp95 | cp97 | 2 | no (e2e3) |
  | tactical | 195752 | 244084 | cp5 | cp3 | 2 | no (b1c3) |

  **No \|Δ\| > 100 cp, no bestmove flips.** Node counts differ (deterministic
  at fixed depth; eval changes alter cutoffs — expected). nps is noisy under
  sibling load (load avg 4–7 during the session) — flagged only, not
  interpreted.
- Oracles (UCI sleep pattern
  `{ printf 'uci\nisready\nposition fen <FEN>\ngo depth <D>\n'; sleep 5; printf 'quit\n'; } | <bin> | grep -E '^info depth|^bestmove'`):
  - KRK `1R6/8/8/8/8/7k/4K3/8 w - - 0 1`, depths 5/6/7: reference and e6b
    **identical** — mate3, bestmove e2f3, 15438 nodes (stops at d5).
  - Stalemate `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1`, depths 4/6/8: both **cp0,
    bestmove e6f7 (Kf7!)** at every depth; nodes 258/974/2568 (ref) vs
    258/1011/2479 (e6b) — d4 byte-identical, d6/d8 node counts differ
    (eval-driven cutoff changes) while score and bestmove are identical.
- Self-play vs greedy (`tools/match.py --opponent greedy --games 8
  --movetime 100 --seed 42`): **e6b 8W 0D 0L** (all checkmates, 20–56 plies,
  no errors); reference control also 8W 0D 0L. Must-not-lose satisfied,
  identical to baseline.
- Static MAE of the final applied vector (final binary, §2 command): see the
  V2b row of the §4 table — full dev **135.0403 (−2.58%)**, equal 101.99,
  endgame 156.78, decisive 409.88; heldout-local 137.5745 (−2.72%); subsample
  135.8087 (−2.46%). Train/test gap: 135.81 (train) vs 137.57 (heldout-local)
  vs 135.04 (full dev) — consistent, no overfitting signature.

## 6. Problems, limitations, honest notes

1. **The unmodified pre-registered protocol misses its own bucket guard.**
   V0 (the exact descent endpoint) improves every headline number on train
   and test but regresses the decisive bucket +3.6% (full dev) / +3.9%
   (heldout-local) vs the +2% guard. Root cause is the MAE objective's
   shrink-toward-zero degeneracy on an 84%-equal sample, not overfitting
   (train/test gap is small). This is the experiment's negative result for
   the protocol as written; the left-in vector V2b is the rule-5 variant
   that satisfies the target locally.
2. **PST_SCALE's lower bound (50) was binding** at the end of the
   pre-registered schedule — the descent still wanted to go lower. The bound
   was a documented safety rail (my choice; the pre-registration fixes the
   gene list, not bounds). Widening it would push further into the
   degeneracy direction; left as-is and disclosed.
3. **KING_TAPER_CAP moved within noise**: total accepted movement +6 cp with
   per-step ΔMAE ≤ 0.001 (subsample noise floor). Additionally, all game
   phases are multiples of 10 (piece values 320/330/500/900), so the tuned
   value 2406 is **unreachable** by any phase — `phase == CAP` could never
   occur and the pre-existing cap-boundary test's semantics would silently
   rot. CAP was therefore kept at 2400 in the final vector (V2b vs V2a
   differ by 0.001 cp full-dev MAE — pure noise, measured both).
4. **BISHOP_PAIR_BONUS movement (40→29) is small** (total ΔMAE ≈ −0.05 cp on
   the subsample); kept at the descent endpoint value rather than
   cherry-picked, disclosed here.
5. **Variant selection used local full-dev evidence** (permitted by the
   brief, disclosed in §4); the sealed heldout remains untouched and is the
   main agent's pookie screen. If the pookie screen rejects V2b, the fallback
   positions are documented: V0 (best headline, fails bucket guard), V1,
   or revert to start weights (the refactor + tuner tools stand alone).
6. nps figures throughout are contested (sibling subagents building
   concurrently); only fixed-depth nodes/scores were interpreted.
7. The tuner patches `src/eval.rs` in place during a run; it restores the
   original on every exit path (verified: post-run `git diff` showed only
   the refactor) and keeps a temp-file backup (path in `tune_result.json`).

## 7. Cross-read of sibling E6 logs (2027-01-01, end of session)

At cross-read time **neither sibling had published an E6-LOG.md yet**; their
working-tree state (read-only `git status`) shows:

- **e6a** (KPK bitbase recognizer): modified `src/eval.rs`, `src/main.rs`,
  new `src/kpk.rs` — mid-implementation.
- **e6c** (KQKP/KBNK/fortress recognizers): modified `src/eval.rs`, new
  `tools/retro_oracle.rs` — mid-implementation.

**Conflict notes for the main agent at merge time:**

1. All three branches touch `src/eval.rs` and `src/main.rs` → textual
   conflicts expected. e6a/e6c diffs were written against the **original**
   eval.rs layout (inline material literals in `material_value`,
   `BISHOP_PAIR_BONUS`/`KING_TAPER_CAP` at their old positions); E6-b moves
   those into named constants inside the TUNABLE GENES marker block and
   wraps `piece_square_value`'s return with `(raw * PST_SCALE) / 100`.
   Their patches will need re-basing onto the gene-block layout.
2. Semantic interaction to review at merge: E6-b's `PST_SCALE` scales
   everything `piece_square_value` returns (including the tapered king
   table). If e6a/e6c add new PST-like terms inside that function they
   inherit the ×0.5 scale; if they add terms outside it (recognizer
   bonuses), they don't. The tuned weights were fit against the pre-E6 eval
   term set — **if any E6-a/E6-c term merges, re-run
   `tools/tune_weights.py tune` (add new weights to its GENES list) before
   trusting the tuned values.**
3. E6-b adds tests to `src/main.rs` (pin updates + one new test); siblings
   also edit main.rs tests → conflicts there too.
4. No metric-protocol conflicts: E6-b introduces no new panel metric; its
   numbers use the canonical static-v1 buckets and reproduce the canonical
   baseline exactly (§1.4), so they are comparable with the pookie screen.

## 8. Files delivered (all uncommitted, in this worktree)

- `tools/tune_weights.py` — the tuner (genes/mae/tune/apply subcommands).
- `tools/make_tune_subsample.py` — subsample generator (seeds 42/43).
- `tools/tune_subsample.tsv` (3000, seed 42) + `tools/tune_heldout_local.tsv`
  (2000, seed 43, disjoint) — fixed before tuning, sha256s in §1.4.
- `tools/tune_log.tsv` — every candidate's weights + MAE (138 CAND + 70
  DECIDE + baseline rows).
- `tools/tune_result.json` — start/best vectors, MAEs, verify slices.
- `tools/eval_oracle.py` — independent eval oracle used for pin derivation
  (validation numbers in §5.2).
- `src/eval.rs` — gene-block refactor + V2b weights (the e6-b engine diff).
- `src/main.rs` — updated hand-computed pins + new mirror-scale test.
- `E6-LOG.md` — this file.

**Recommendation: KEEP (V2b), pending the main agent's pookie screen of the
pre-registered MAE targets (full dev + sealed heldout) — those targets are
screened later by the main agent on pookie, not here.**

---

## Addendum (2027-01-01, post-review): amendment A6 response, branch e6-b2, fixed-depth A/B evidence

Review: `E6-REVIEW.md` (committed on this branch) — verdict **SCREEN WITH FIXES**, no
blockers; every quantitative claim independently reproduced. Amendment A6
(`BASELINE_E6.md`, main @ 7c895da): (1) the **sealed heldout is now the PRIMARY
accept/reject signal** for tuned weights (full dev burned for variant selection —
disclosed in §4); (2) **PST_SCALE 100→50 requires a winrate gate + fixed-depth A/B
before any merge** (reviewer: Spearman 0.2995→0.2929, decisive bucket up on all
slices); PAIR=29-only branch **e6-b2** is the standalone fallback. Actions taken on
the main agent's explicit instruction (superseding the original no-commit rule for
these two branches):

1. **Branch e6-b committed and pushed as-is** (V2b unchanged): commit `0cd61a8`
   (code + tools + slices + logs + review file). A log addendum commit follows
   below.
2. **Branch e6-b2 created from current main** (53b2ab6; `src/` verified identical
   to the E6-b base 4973875 by diff): **PAIR=29 ONLY** — `PST_SCALE` stays 100
   (gene present, identity), `KING_TAPER_CAP` 2400, material unchanged — plus the
   behavior-preserving gene-block refactor. Worktree `/Users/thibaut/ws/morue-e6b2`.
   Verification: 139+4 tests pass (4 hand-computed bishop-pair pins updated:
   660→649, −660→−649, 990→979, 350→339; all other 44 pin cases verified
   unchanged via the independent oracle with PST_SCALE=100/PAIR=29 overrides),
   clippy clean, bench d6 max |Δ| 11 cp with no bestmove flips, oracles
   **byte-identical to reference** (KRK mate3 e2f3 15438 nodes; stalemate cp0
   e6f7 nodes 258/974/2568 — no bishops in that position so PAIR never fires),
   self-play 8W 0D 0L vs greedy. Static MAE vs reference (main's
   `tools/static_mae.py` + canonical buckets): full dev **138.4578 vs 138.6132
   (−0.11%)**, decisive 403.95 vs 403.62 (+0.08%), **Spearman 0.298 vs 0.300**
   (no shrinkage signature); heldout-local **141.1000 vs 141.4225 (−0.23%)**,
   decisive −0.04%; subsample 139.0750 vs 139.2260. Committed and pushed as
   branch **e6-b2** (commit `ef6efc9`); log: `E6-LOG.md` on that branch.
3. **Fixed-depth A/B (reviewer MAJOR-2 demand; local evidence only — the @200 ms
   slow-loop gate remains a pookie exclusive-window item per the ship rule
   PLAN.md:92)**: `tools/fastgate.sh` (main worktree) run from this worktree,
   A = V2b binary, B = reference `/Users/thibaut/ws/morue-main-ref/moruesec`,
   depth 6, FEN file = first 20 lines of `/tmp/book_exits.fen` (sha256
   `40f0dac5d7b059e329525bb9f01beb85107f2122c4d9033d3905e014e3e3b85e`),
   jobs 4, games-per-fen 2 (colors-reversed pairs → 40 games), max-plies 250
   (fastgate default). Fixed depth ⇒ deterministic; run under heavy sibling
   load (load avg up to 16) which affects only wall time.
   - **V2b vs reference: 19.5/40 = 48.8%** from V2b's perspective.
   - **PST_SCALE-isolation control, V2b vs e6-b2** (same PAIR=29 both sides,
     PST 50 vs 100): **19.5/40 = 48.8%** — identical score.
   Interpretation: statistically even at n=40 (SE ≈ 8%) in both matchups — no
   depth-6 playing-strength regression detectable from PST_SCALE=50 (nor from
   the PAIR change), but n=40 cannot exclude small effects; the binding
   strength gate remains the @200 ms slow-loop window on pookie per A6 and the
   ship rule. Note: the main agent was running a complementary A/B
   (A = reference, max-plies 150) concurrently; both runs are independent
   (separate temp dirs) and deterministic.
4. **PRs opened** (project-owner agency workflow): one PR per branch, base
   `main`, bodies with verification evidence and expected metrics — URLs in the
   final session message. Opening a PR does not merge it; screens/gates decide.

Binding protocol notes going forward (A6): sealed heldout (11,694, never
touched locally) is the primary accept/reject signal; full dev is confirmation
only (expected V2b numbers: 135.0403 / 101.99 / 156.78 / 409.88, deterministic);
watch the sealed-heldout **decisive bucket** (local trend +1.5…+1.9%; >+2% →
reject) and **static Spearman** (reviewer full-dev Δ −0.0066; A4-style −0.01
band); if the PST_SCALE winrate gate fails, merge **e6-b2** instead (exactly
"revert PST_SCALE to 100, keep PAIR=29 + refactor + tools").
