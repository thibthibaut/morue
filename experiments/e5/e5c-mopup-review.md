# E5-c REVIEW — Mop-up eval + endgame king activity (adversarial independent review)

- Reviewer: independent adversarial reviewer (read-only on source; local only; no ssh/pookie; no commit/push)
- Target: `/Users/thibaut/ws/morue-e5c` uncommitted diff (`src/eval.rs` +200/−1, `src/main.rs` +194/−27), base `3c102ad`
- Pre-registration challenged against: `/Users/thibaut/ws/morue/BASELINE_E5.md` §E5-c (read-only from main repo; the file is not present in this worktree)
- Implementer log: `E5-LOG.md`. Sibling diffs read: `/Users/thibaut/ws/morue-e5a`, `/Users/thibaut/ws/morue-e5b` (read-only)
- Method: every pinned value re-derived by hand from the source tables before running the binary; binary then used only to confirm (`--eval` batch mode, pre-existing at HEAD); canonical bench + oracles + self-play re-run locally against reference `/Users/thibaut/ws/morue-main-ref/moruesec`.

---

## VERDICT: **SCREEN WITH FIXES** — confidence HIGH on all technical findings; MEDIUM on real-world frequency impact (not measurable locally)

The implementation is arithmetically exact, mirror-symmetric, turn-independent, panic-free, and honestly logged; every number I could check locally reproduced. **One pre-registered critical guard is violated in intent**: the material gate fires on dead-drawn positions (KBvK, KNvK, KNNvK, wrong-colored-bishop+rook-pawn, boundary KR-vs-2P), adding up to +49 cp of phantom advantage in the label-based equal bucket that the pre-registered "equal-bucket no regression" guard protects. The fix is cheap and strictly MAE-beneficial (see §B2). If the main agent prefers pre-registration purity over the fix, screening as-is is acceptable **only with the mandatory cohort measurement in §E** — the screen can see this regression directly.

---

## A. Eval correctness (dimension a)

### A.1 Hand-verification of pinned values — ALL PASS
I re-derived every updated pin from `material_value` (eval.rs:269-276: P=100, N=320, B=330, R=500, Q=900), the PST tables, the king taper (`KING_TAPER_CAP=2400`, truncating division), and the new term, **before** running the binary. All match the pins and the binary exactly:

| pin (main.rs) | FEN | my hand-calc | pin | binary |
|---|---|---|---|---|
| material (1132) | `4k3/8/8/8/8/8/8/R3K3 w` | 500 + (47·3+16·7)/10=25 → **525** | 525 | 525 ✓ |
| piece_values N b3 (1184) | `…/1N6/…` | 320+5 + 25 → **350** | 350 | 350 ✓ |
| piece_values B b3 | `…/1B6/…` | 330+10 + 25 → **365** | 365 | 365 ✓ |
| piece_values R d1 / Q b3 | | 505+25=**530** / 905+25=**930** | 530/930 | ✓ |
| piece_values P b3 / P a2 | | gate closed (100<300) → **95/105** | 95/105 | ✓ |
| black N mirror | `4k3/8/1n6/… b` | −(325+25) → **−350** | −350 | ✓ |
| promotion c8=Q / c8=N (1230) | kings h1/a1 | 908+39=**947** / 296+39=**335** (CMD(a1)=6, MD=7 → (47·6+16·7)/10=39) | 947/335 | ✓ |
| promotion black c1=Q | | −908−39 → **−947** | −947 | ✓ |
| promotion before (±150) | | balance ±100 < 300 → unchanged | ±150 | ✓ |
| turn_independence (1293) | N d5 + P e4, both turns | 460 + (25 − 3·6·3/6=9) = **476** | 476 | ✓ |
| bishop_pair (1330) | pair/lone/3/pair-vs-lone | 660+25=**685**, 310+25=**335**, 990+25=**1015**, 350+25=**375** | all ✓ | ✓ |
| bishop_pair 2v2 | | balance 0 → gate closed → **0** | 0 | ✓ |
| king_taper_cap_boundary (1510) | Q+3R vs K, K g1/e8 | 2435 + (47·3+16·5)/10=22 → **2457** | 2457 | ✓ |
| mopup_gate (1525) | +200 / +300 / black mirror | **215** / 325+(25−9)=**341** / **−341** | ✓ | ✓ |
| edge_corner_proximity (1555) | LK e8/a8/a7; WK e1/e2/d2/c2 | **525/529/525/530/532/533** (bases 500/496/496/496…; CMD 3/6/5; MD 7/11/10/11/10/9/8) | ✓ | ✓ |
| tropism (1603) | own-pawn / near / enemy-pawn | 620+(25−9)=**636**, 620+(26−6)=**640**, 380+(25−15)=**390** | ✓ | ✓ |

I also verified pins **not** in the test set with my own FENs (binary agrees with my hand-calc in every case): `7k/8/5K2/8/8/8/8/R7 w` → base 492 + mop-up 44 = **536** (ref binary: 492 ✓); kingless `8/8/8/8/8/8/8/R7` → **500**, no panic, term skipped (gate would open at +500 but `king_square` returns None → early return, eval.rs:100-105); bare kings opposite corners → **0**.

### A.2 Mirror symmetry — exact, verified analytically AND empirically
- `manhattan_distance` (eval.rs:138) and `center_manhattan_distance` (eval.rs:146) are invariant under the vertical color-mirror (rank-symmetric: rank r and 7−r give equal distances; file distances unchanged). CMD max = 6 (corner), 0 on d4/e4/d5/e5 — as documented.
- Tropism "most advanced own pawn" class: White=max rank, Black=min rank; under mirror (rank r ↔ 7−r + color swap) these map consistently. Own/enemy classes swap correctly.
- The bonus is computed once for the winning side and negated for Black (eval.rs:113-117); integer divisions are performed on identical integers in the mirrored position, so negation is exact (no truncation asymmetry).
- Empirical (my own FEN pairs through `--eval`): 365/−365, 670/−670, 498/−498 — exact negation. The implementer's `test_eval_mopup_mirror_symmetry` (main.rs:1637) covers 6 firing FENs + a gate-closed control; `mirror_fen` (main.rs:219) is vertical-flip + color-swap + turn-swap, the correct transform.

### A.3 Turn independence and clock independence — verified
`endgame_king_bonus`/`material_balance` never read `board.turn` or the halfmove/fullmove fields. Empirical: gate-open FEN scores 525 with both `w` and `b` to move; halfmove clock 99/fullmove 80 → identical 525. Existing turn-independence pin updated to a gate-open FEN (476, both turns) — good.

### A.4 Edge cases — verified
- Kingless FENs (from_fen does not enforce kings): term returns 0 via the `let … else` (eval.rs:100-105); no unwrap/panic anywhere in the new code. Verified: `…/R7` → 500, `…/r7` → −500, and the pre-existing kingless pins (1000/−19500) unchanged.
- Bare kings: balance 0 → gate closed → 0 (pinned).
- Promotion edges: promoted piece counted at its new `material_value` in the gate; c8=N (KNvK) opens the gate at 320 ≥ 300 (see B1 — this is a dead draw). Pawn on 8th/1st rank (invalid FEN): evaluates without panic (150/−150 verified).
- Halfmove extremes: no effect (A.3).
- Win-flip protection: net term ∈ [−42, +49] (mop-up ∈ [0,49] since MD≥1 for distinct kings; tropism penalty ∈ [0,42] = 3·14 max weighted distance); |net| ≤ 49 < 300 ≤ material lead, so the term cannot flip a material-decided position. Canonical bench max |Δ| = +30 cp, no sign flips, mate scores preserved. (Theoretical contrived PST-cancellation sign flips exist for the *total* eval but are pre-existing PST magnitude issues, out of scope.)

### A.5 CMD/MD sign direction (task trace b) — correct
Bonus increases as the losing king approaches the edge/corner (CMD 3→6: 525→529 with equal bases 496/496… verified) and as the kings approach each other (MD 11→8: 529→530→532→533, strictly increasing, pinned with gradient assertion). Tropism sign: penalty subtracted from mop-up, net to the winning side; winning king closer to pawns → smaller penalty → higher score (636 < 640 pinned with assertion). All gradients point the intended way.

---

## B. Guard compliance (dimension b) — **the central problem**

### B.1 MAJOR — The 300 cp gate fires on dead-drawn positions (guard-intent violation)
The gate (eval.rs:95-98) uses `material_balance` = flat `material_value` sum, kings excluded, **no PST** (eval.rs:122-135) — I confirmed this is exactly what the code does. With N=320/B=330 (eval.rs:272-273), **a single minor piece vs a bare king already satisfies |balance| ≥ 300**. Live counterexamples (static eval, E5-c vs reference binary, all re-measured by me):

| position | FEN | true status | ref | E5-c | Δ |
|---|---|---|---|---|---|
| KBvK | `4k3/8/8/8/8/1B6/8/4K3 w` | FIDE dead (no mate possible) | 340 | **365** | +25 |
| KNvK | `4k3/8/8/8/8/1N6/8/4K3 w` | FIDE dead | 325 | **350** | +25 |
| KBvK, corner geometry | `k7/8/8/8/8/8/8/2B1K3 w` | FIDE dead | 318 | **351** | +33 |
| KNNvK | `4k3/8/8/8/8/8/2N1N3/4K3 w` | cannot force mate | 645 | **670** | +25 |
| wrong-color bishop + rook pawn | `k7/P7/8/1K6/8/8/8/2B5 w` | textbook draw (B dark, a8 light, K in corner) | 463 | **498** | +35 |
| KR vs 2 connected pawns on 2nd | `8/8/8/8/8/5k2/5pp1/R3K3 w` | classic drawish; balance exactly 300 → boundary fires | 204 | **225** | +21 |

Maximum possible phantom: **+49 cp** (pure mop-up, no pawns, losing king cornered, kings adjacent). The pre-registered equal bucket is **label-based** (|lichess label| < 100, BASELINE_E5.md); all these positions have label ≈ 0, so they sit *inside* the equal bucket and their static-MAE contribution grows by up to +49 cp each. The pre-registered guard "equal-bucket no regression (mop-up must not fire in equal positions — test this explicitly)" is satisfied only under the **material-equality** interpretation the implementer tested; under the **label-equality** interpretation the MAE screen actually uses, it is violated by design on this position family. The implementer discloses the risk (E5-LOG §7) — disclosure is honest — but the updated pins actively enshrine the wrong values (350/365/335/335/−350 are now *asserted correct* for dead draws), and the log's first mitigation (threshold 300→500) does **not** fix KNNvK (640 ≥ 500).

Under search the corruption partially washes out (measured at depth 6): KBvK/KNvK converge to cp 0 on **both** engines (search `is_draw` → `has_insufficient_material`, board/mod.rs:524-533, covers KvsK/KBvK/KNvK); KNNvK persists (672→**697**); wrong-bishop persists (489→**514**); in the KR-vs-2P line the term follows material inside the tree and ends up helping the true winner (−879→−906). But the pre-registered target is **static** MAE, so the static deltas above are what the screen measures.

Frequency in the 46,553-position dev set is not measurable locally — this is exactly what the pookie screen must quantify (§E.3).

### B.2 Recommended fix (cheap, strictly MAE-beneficial)
Add the existing crate-private helper to the gate's early return in `endgame_king_bonus` (eval.rs:97):
`if balance.abs() < MOPUP_MATERIAL_THRESHOLD || board.has_insufficient_material() { return 0; }`
`has_insufficient_material` (board/mod.rs:524) is `pub(crate)` — same crate, no visibility change needed. This closes KBvK/KNvK (the FIDE-dead, most frequent cases; their labels are ≈0, so removing the term there strictly *reduces* MAE in both the equal and endgame buckets). It does **not** close KNNvK (deliberately not "dead" per FIDE) — either add an explicit two-knights check, or accept and let the §E.3 cohort measurement decide / rely on E5-b's `lone_minor_scale=0` post-merge. Affected pins to update if fixed: piece_values N/B rows 350→325, 365→340; black N mirror −350→−325; bishop_pair lone 335→310; promotion c8=N 335→296.
Alternative mitigations (from the log, assessed): threshold 300→500 closes minor-vs-king (320/330), wrong-bishop (430), KR-vs-2P (300) but not KNNvK (640), and also closes genuinely-won cases (KQvKR=400, KBBvKN=340) — blunter than B.2. Awaiting E5-b fixes lone-minor and in-corner wrong-bishop via scale 0, but E5-b is a separate experiment with its own pending screen; E5-c should not depend on it.

### B.3 MAJOR — Test gap on the pre-registered explicit guard
`test_eval_mopup_gate` (main.rs:1525) tests only **material-equal** FENs (bare kings, equal rooks, +200, +300 boundary, mirror). No test covers drawn-but-material-up positions; the suite would not catch the gate firing on KBvK — it pins +365 as *correct*. Test quality is otherwise high (would catch sign errors, `>=` vs `>` boundary — a threshold of 301 or 200 both fail; mirror negation; gradients; turn independence; kingless no-panic), but the one test the pre-registration calls out explicitly tests the wrong notion of "equal".

### B.4 MINOR — Tropism can fire in middlegames (task trace c)
The gate prevents firing in material-*equal* positions, **not** in middlegames per se: any position with |balance| ≥ 300 (common after winning material) gets the tropism penalty (≤42 cp, winning side only), rewarding king-near-pawns and partially counteracting the middlegame king-safety PST (max swing ~70 cp). Bounded, disclosed ("net can go negative"), design-consistent with the pre-registered material-threshold gene; in real middlegames kings are usually near some pawn so practical penalties are small (3-12 cp). Mostly lands outside the equal bucket. Watch the full-dev +0.5% band on pookie.

---

## C. Test quality (dimension c)
- **Would tests catch a sign error or gate failure? Yes** — every pin is an exact value I re-derived independently; gradient assertions (corner>edge, proximity strictly increasing, tropism near>far) pin direction; the 300-boundary pin distinguishes `>=` from `>`; mirror test asserts exact negation on 6 firing FENs; turn-independence pin uses a gate-open FEN on both turns.
- **Updated pre-existing pins**: all 6 groups hand-justified in comments and arithmetically correct (verified in A.1) — no silent changes; old values match the reference binary exactly (500/325/340/505/905/908/296/460/660/310/990/350/2435 all reproduced on `morue-main-ref`). **However**, several justifications are arithmetically right but semantically enshrine dead-draw values (B.1) — a future B.2 fix must update them.
- **Gap**: no drawn-but-material-up test (B.3); no test asserts the term is 0 on KBvK/KNvK/KNNvK/wrong-bishop.

---

## D. Composition risk (dimension d) — sibling diffs read (e5a, e5b)

**Textual conflicts at merge:**
1. `BasicEval::evaluate()` (eval.rs:20-42): e5a adds a passer branch inside the piece loop (tail unchanged); e5b replaces the bishop counters with `SideCensus::count` in the loop and changes the tail to `raw * drawish_scale(&white,&black,raw) / SCALE_ONE`; e5c appends `+ endgame_king_bonus(board)` to the tail (eval.rs:41). Merged tail must be: `let raw = score + bishop_pair_bonus(white.bishops, black.bishops) + endgame_king_bonus(board); raw * drawish_scale(&white, &black, raw) / SCALE_ONE`, with the loop doing census + passer work.
2. **Helper clash: `chebyshev(a,b)` is defined in BOTH e5a's and e5b's eval.rs** (identical semantics) — naive merge = duplicate definition, compile error. Dedup required. e5c's helpers (`manhattan_distance`, `center_manhattan_distance`, `material_balance`, `mopup_bonus`, `king_pawn_tropism_penalty`, `endgame_king_bonus`) clash by name with nothing; `material_balance` semantically overlaps e5b's `SideCensus` (dedup opportunity).
3. Rename: e5a `KING_TAPER_CAP`→`PHASE_TAPER_CAP` + new `tapered_value()`; e5c's main.rs cap-test comment (main.rs:1512-1516) still says `KING_TAPER_CAP` (textual only; e5c's eval.rs doesn't touch the plumbing).
4. main.rs test arrays: `test_eval_piece_values` (e5a changed P rows 95→121/105→125; e5c changed N/B/R/Q rows — same array literal); `test_eval_promotion` (e5a before-pins 150→1090; e5c after-pins 908→947 — same function). Mirror tests: e5a appends to shared `test_eval_mirror_symmetry`; e5c added a separate test — no conflict.

**Semantic composition (verified from the signature definitions, not just the logs):**
- **e5b scales multiply the whole raw score, including e5c's term** (e5c log §9.5 correct on this). Consequence: post-merge, e5b's `lone_minor_scale=0` (KBvK/KNvK/KNNvK vs lone king) and `wrong_bishop_scale=0` (in-corner) **zero e5c's term on exactly the B.1 counterexample family** — a happy composition *after* e5b merges. Before that, e5c alone moves those positions away from 0 — the very bucket e5b targets for −3%. **Merge/screen order matters**: screening e5c alone risks an equal-bucket regression that the e5b merge would then mask.
- e5b's `rook_vs_minor_scale` (KR vs K+minor, no pawns → balance 170/180 < 300) and OCB scale (1 bishop each, |pawn diff| ≤ 1 → balance ≤ 100) **never co-occur with e5c's gate open** — no interaction (verified from the gate conditions).
- e5a is purely additive with e5c. **e5c log §9.5 is wrong on mechanism** (MINOR, see D.5): e5a's +800 unstoppable-passer bonus does **not** open e5c's gate — the gate reads `material_balance` (piece values only), not the eval score; a K+P-vs-K unstoppable passer (balance 100) keeps the gate closed. e5c's term fires inside e5a's passer endgames only when material ≥ 300 independently.
- e5b's OCB win-guard gate reads `raw.abs() ≤ 300`; post-merge raw includes e5a's passer bonus (up to +940), which can disable the OCB scale in passer positions — an e5a×e5b interaction for the main agent to re-verify (e5c's term is 0 in OCB positions, so e5c doesn't affect that gate).
- **Must be recomputed post-merge: every eval pin in all three worktrees' main.rs** (terms compose additively; e5b multiplicatively) — e5c log §9.5 correct on this conclusion.

**D.5 MINOR — log cross-read errors/staleness:** (i) §9.5 "e5a's +800 opens my gate" — wrong mechanism (above); (ii) §9 "e5b has NO log yet" — stale, e5b's E5-LOG.md now exists (e5b also carries two untracked helper scripts); (iii) §2 "node counts shift by <0.1%" — contradicted by the KRK oracle 15438→14364 nodes (−7.0%), though §4's oracle table discloses it (internal inconsistency, not concealment).

---

## E. Honesty / reproduction (dimension e)

**Reproduced exactly (local, vs reference binary):** canonical bench d6 — scores and bestmoves identical on all 7 positions (cp0/cp70/cp35/cp−15/mate3/cp95/cp5; b1c3/e2a6/d4b3/b1c3/e2f3/e2e3/b1c3); nodes: startpos/bookexit1/pawn_endgame identical, kiwipete −67, bookexit2 +28, tactical +4, krk 15438→14364 (as disclosed in log §4). Stalemate oracle **byte-identical including nodes** (258/974/2568 at d4/d6/d8, cp0 e6f7) on both engines. KRK oracle mate3 e2f3 preserved. `cargo test --release`: 143+4 pass; `--ignored`: 6/6 perft pass; `cargo clippy --release --all-targets`: 0 warnings. Self-play vs greedy: 8W 0D 0L, all checkmates (19-48 plies; log says 13-57 — same result, movetime noise). Eval-cost A/B (2M positions, `--eval` to /dev/null): gate-open mix +11%, gate-closed mix +17% (best-of-2; machine noise ±40% on single runs) — consistent with the claimed ~+9% direction.

**Flags:**
- **MINOR — eval-cost headline is I/O-diluted.** The ~+9% is measured on `--eval` throughput *including FEN parse/print, which dominates* (log discloses this). The eval-function-only slowdown is therefore larger than the headline; the always-on cost is one extra 64-square scan per eval (`material_balance` runs before the gate check, eval.rs:96-97,122-135). In search, eval is 3-5% of time (PERF-1), so even a +50% eval-only cost ≈ +1.5-2.5% search time — within the A4 noise band and acceptable — but the pookie @200ms gate should run an nps A/B **with repetitions** on both middlegame and endgame suites; single-run nps here varied ±40%.
- **Supplementary sweep has no drawn-position controls.** All +13..+30 cp deltas favoring the winner are deterministic given the gate (the term adds to the material winner by construction) — they demonstrate the term fires, not that MAE improves. The implementer-chosen FEN list excludes the B.1 counterexample family. Not cherry-picking in what is reported (the log explicitly states MAE is unverifiable locally and the screen is pending — correct and honest), but the sweep cannot substitute for the screen.
- **NIT — log §1 "max |term| ≈ 49 + 42 cp"** overstates: net ∈ [−42, +49], |net| ≤ 49.
- **NIT — bishop_pair comment** (main.rs:1352-1354): "685 − 335 = 350, plus the +25 mop-up" is arithmetically muddled (the +25 applies once per position, to the winning side; 685−335=350 coincidentally equals the base difference). The pinned value 375 is correct (verified).
- **NIT — invalid-FEN edges**: from_fen doesn't enforce king counts; two same-color kings → `king_square` returns the first; no panic (pre-existing, out of scope).

---

## F. What the pookie MAE screen MUST check

1. **Endgame bucket (<10 pieces) static MAE vs the −3% target** (pre-registered primary target).
2. **Full-dev static MAE within +0.5%** (guard band; SE ≈ 0.5 cp over 46,553 positions).
3. **Equal bucket (|label|<100) within +2% — plus an explicit cohort report**: count, mean and max |Δeval| over {E5-c gate open ∧ |label| < 100}. Expect +21..+49 cp on KBvK/KNvK/KNNvK/wrong-bishop+RP/KR-vs-2P-boundary/fortress positions (my counterexamples, §B.1). If this cohort breaches the +2% band, apply §B.2 (has_insufficient_material guard) first, then threshold 500, then await e5b's lone-minor/wrong-bishop scales.
4. **Win-flip check**: no position with |label| ≥ 300 may have its eval sign-flipped or moved >100 cp by the term (structurally bounded to ±49; verify empirically over the dev set).
5. **Full-dev invariance sweep** (cheap on pookie): eval(mirror FEN) == −eval(FEN) exactly, and eval independent of the turn/clock fields, over all 46,553 positions.
6. **nps A/B @200ms with repetitions**, middlegame + endgame-heavy suites (eval-cost dilution, §E).
7. **If screened post-merge with siblings**: recomputed pins everywhere; e5b-scale × e5c-term interaction check (lone_minor/wrong_bishop zero the term on dead draws; OCB/rook-vs-minor never co-fire with the gate — re-verify empirically); e5a passer bonus vs e5b OCB raw-gate interaction; dedup `chebyshev`.

---

## Findings summary

| severity | finding |
|---|---|
| MAJOR | B.1: gate fires on dead-drawn positions (KBvK +25/+33, KNvK +25, KNNvK +25, wrong-bishop +35, KR-vs-2P boundary +21; max +49) — violates the label-based equal-bucket guard in intent; several updated pins enshrine the wrong values; log's threshold-500 mitigation does not fix KNNvK |
| MAJOR | B.3: pre-registered "must not fire in equal positions" test covers material-equality only; no drawn-but-material-up test exists |
| MINOR | B.4: tropism fires in material-imbalanced middlegames (≤42 cp, winning side only) — gate does not cover middlegames per se |
| MINOR | D.5: log §9.5 wrong mechanism (e5a +800 does not open the gate); §2 "<0.1% node shift" contradicted by KRK −7% (disclosed in §4); §9 e5b-log staleness |
| MINOR | E: +9% eval-cost headline is I/O-diluted; always-on extra board scan per eval; recommend repeated nps A/B on pookie |
| NIT | "max \|term\| ≈ 49+42" overstatement; bishop_pair comment arithmetic muddle (value correct); invalid-FEN king-count edges (pre-existing) |
| — | A: all pins hand-verified exact; mirror/turn/clock invariance exact (analytic + empirical); edge cases panic-free; win-flip structurally safe (\|net\| ≤ 49 < 300) |
| — | D: composition mapped — `chebyshev` clash (e5a×e5b), evaluate() tail merge formula, e5b scales multiply e5c's term (lone_minor/wrong_bishop zero it on dead draws post-merge; OCB/rook-vs-minor never co-fire with the gate), all pins recompute post-merge, screen order matters |

**Bottom line:** technically clean, honestly logged, locally reproducible implementation of a pre-registered gene set — but the material gate is too permissive for the label-based equal bucket it must protect. Add the `has_insufficient_material()` exclusion (or mandate the §F.3 cohort measurement) before/while screening. **SCREEN WITH FIXES.**
