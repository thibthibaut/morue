# E5-b Independent Adversarial Review — Drawish scale factors

- Reviewer: independent adversarial reviewer (read-only on source; no commit/push; local only; no ssh to pookie)
- Target: worktree `/Users/thibaut/ws/morue-e5b`, branch `e5-b`, base `3c102ad`, uncommitted diff `src/eval.rs` + `src/main.rs`
- Pre-registration read from `/Users/thibaut/ws/morue/BASELINE_E5.md` §E5-b (the file is absent from this worktree — same situation the implementer logged)
- Date: 2026-12-31. All experiments run locally in this worktree or in `/tmp` scratch copies; no sibling/main worktree file was modified (one caveat about the *implementer's* script in NIT-1)

## VERDICT: **SCREEN WITH FIXES** — confidence: HIGH (on local evidence)

No BLOCKER against the *letter* of the pre-registered guards (mirror symmetry exact; the operationalized win guard ">300cp raw stays >100cp" is never violated; oracles preserved; tests+clippy clean). But there is one **MAJOR** correctness hole that refutes the implementer's central safety claim, one **MAJOR** merge-time trap proven with a live 3-way merge build, and one **MAJOR** test-quality gap. The pre-registered MAE target is unverifiable locally (dataset lives on pookie) — §5 lists exactly what the screen must check, including a mandatory audit of the hole in MAJOR-1.

Fixes requested before/with screening:
1. **MAJOR-1**: exclude imminent-promotion positions from the OCB gate (pawn on its 7th/2nd rank), or explicitly accept the flattening and make the pookie screen audit that family (§5.2).
2. **MAJOR-2**: if e5-b is merged together with e5-a/e5-c, the scale must wrap the *final* total (passers + mop-up inside `raw`), `chebyshev` must be deduped, and all pins recomputed (measured shifts in §4).

---

## 1. Reproduction of the implementer's local numbers — all reproduced exactly

| Claim (E5-LOG.md) | Reviewer result |
|---|---|
| `cargo test --release`: 146 + 4 pass, 6 ignored | **Reproduced**: 146 passed / 6 ignored + 4 integration tests, 0 failed |
| clippy `--release --all-targets` clean | **Reproduced**: 0 warnings |
| bench d6 byte-identical vs reference (7 positions) | **Reproduced**: nodes/scores/depths/bestmoves identical on all 7 (startpos 63444/cp0/b1c3, kiwipete 780305/cp70, …); only nps/time noise |
| Search-level oracle table (11 positions, 3 flags) | **Reproduced cell-for-cell** via a `/tmp` copy of `tools/e5b_oracles.py`: ocb_fire 117→29, wb_draw 491→120 (FLAG), knnvk 672→0 + bestmove flip b1c3→a1a2 (FLAG), krvkb 163→81; all controls delta 0; KRK mate3 and stalemate cp0 oracles preserved |
| wb_draw "depths 1–5 cp0, depth 6 cp120 via bishop sac into KPvK" | **Reproduced**: E5-b d1–d5 = cp0, d6 = cp120, bestmove d2e3 unchanged; REF d1–d6 = 449→491 |
| Independent-reference fuzz, 0 mismatches / 0 mirror violations | **Reproduced** on 3000 random sparse positions (`tools/e5b_reference.py fuzz 3000`): 0 problems |
| Self-play vs greedy 8/8 | **Reproduced**: 8W 0D 0L, all checkmates, seed 42, movetime 100 |
| Static delta table (signature positions move, controls delta 0) | **Reproduced** on all 19 pinned FENs via `--eval` on both binaries (table in §2) |
| "32 left in diff" | **Verified**: `OCB_SCALE = 32` (eval.rs:151) |
| Gene sweep at 8/50 | **Not reproducible by a read-only reviewer** (requires editing the gene) — flagged as unverifiable, not as dishonest (NIT-2) |

**Hand-verification of pinned values (independent of the implementer):** I re-derived every pinned value from the PST tables by hand (square indexing `s = rank*8+file`, White reads `s^56`, Black reads `s`, king taper `(mg*phase + eg*(2400-phase))/2400` truncating toward zero) and cross-checked against both binaries. All match: OCB fire 80→20, same-color 75, pawn-edge 220, raw-gate 335, OCB win 400, wrong-bishop draw 439→0 (both colors), king-out 439, right-color 429, b-pawn 427, KBvK 320→0, KNvK 280→0, KNNvK 570→0, KBBvK 680, KvK 10, KRvKB 160→80, KRvKN 165→82, KRvKB+pawn 55, KRvK 500, c8=Q 908, c8=N 296→0. The implementer's arithmetic is honest and correct everywhere I checked.

**Mirror symmetry & truncation (task c):** analytically, Rust integer division truncates toward zero, so `(raw*scale)/128` is exactly sign-symmetric (`(-a)*s/128 == -((a*s)/128)`); the code applies it as `(raw * scale) / SCALE_ONE` (eval.rs:46, left-associative, multiply-first — correct order, no overflow possible: |raw| ≤ ~60k × 128 ≪ i32::MAX). Empirically verified on odd raw values: KRvKN raw +165 → +82 (82.5 truncates to 82) and mirror −165 → −82; OCB raw +153 → +38 and mirror −153 → −38; 3000-position fuzz + my sweeps: 0 asymmetries. The implementer's truncation claim is **correct**. Turn independence verified empirically (same FEN, w/b to move, identical evals, incl. my counterexamples); halfmove clock ignored (clock 99/80 vs 0/1 → identical eval). All four gates are mirror-invariant by construction (square-color comparisons flip both sides; promo square computed per-side at eval.rs:216-218; Chebyshev invariant; counts symmetric) — verified analytically and empirically.

---

## 2. Findings

### MAJOR-1 — OCB scale flattens genuine clear wins; the "structural win guard" claim is refuted

**Code evidence** (`src/eval.rs:160-187`, `opposite_bishops_scale`): the OCB gate checks only bishop counts/colors, absence of N/R/Q, `|pawn diff| ≤ 1`, and `|raw| ≤ OCB_MAX_RAW (300)` (eval.rs:155). It has **no pawn-rank, king-position, or promotion-threat check**.

**Counterexample (hand-built, machine-verified):**
`3b3k/P7/8/8/8/8/8/1B4K1 w - - 0 1` — White Kg1, Pa7, Bb1 (light); Black Kh8, Bd8 (dark). Opposite-colored bishops, pawn diff 1, no N/R/Q, raw = **+153** (hand-computed: 20008+150+320−20005−320) ≤ 300 → **scale fires**. But the position is a **forced win in 1**: `1.a8=Q!` is legal (python-chess verified), and after it Black has **zero legal captures of the queen** (the dark-squared Bd8 can never touch light a8; Kh8 is too far); with Black to move first, **no black move stops the promotion** (exhaustively enumerated). True value ≈ +900 (KQ vs KB is an unconditional win once the queen survives).
- Reference binary: **+153**. E5-b binary: **+38** (= 153·32/128 truncated). Mirror FEN `1b4k1/8/8/8/8/8/p7/3B3K b`: −153 / −38 exactly. Second variant (b7-pawn, `4b2k/1P6/8/8/8/8/8/2B3K1 w`): +153 → +38, both turns.
- Search impact is bounded for win-in-1: at depth ≥ 1 both binaries play `a7a8q` identically (cp 886→1240) because the post-promotion position contains a queen and exits every signature. The damage is to the **static eval — the pookie MAE path** — and to horizon nodes deeper in the tree.

**Quantified breadth (my sweeps, python-chess + both binaries):**
- 3000/3000 sampled legal OCB positions with an immediate unstoppable queen promotion (1500 White-to-promote, 1500 Black-to-promote) had the scale fire; raw ∈ ±[105, 196] — **the |raw| ≤ 300 gate never blocked any of them** (a lone 7th-rank pawn + bishop vs bishop always raws ~150); all flattened to ±[26, 49], i.e. below 100cp, scored as near-equal. Mirror symmetry exact throughout (0 asymmetries).
- **Post-merge persistence** (I built the e5a+e5b+e5c composition in `/tmp` — real worktrees untouched): 800/800 still fire, 777/800 still evaluate < 100cp (counterexample: 38 → **68**). e5-a does **not** close the hole: its `is_unstoppable_passer` (+800) requires the defender to have *no non-pawn material* (e5a eval.rs, `has_non_pawn_material(color.opposite())` → false in OCB because the defender has a bishop), and the rank bonus (~+120) does not push raw past 300 (153+120 = 273 ≤ 300 → scaled to 68).

**Guard letter vs spirit:** the pre-registered operational guard — "scale never flips a >300cp position to <100cp" — is *not* violated (this family raws ≤ ~200 pre-merge, ≤ ~273 post-merge). But BASELINE_E5.md §E5-b also instructs: "verify sign symmetry and that **winning positions are not flattened**", and E5-LOG.md §1 claims the win guard is "**structural**… (a) OCB scaling cannot fire above OCB_MAX_RAW = 300cp raw or with a ≥2-pawn edge, **so it cannot touch a clear win**". That inference is false: the base eval values an about-to-promote pawn at ~150cp, not ~900cp, so clear wins sit far below the 300cp raw threshold. On each such position E5-b moves the static eval *away* from a win label (~+900) by a further ~115cp, worsening MAE on exactly the endgame (<10-piece) bucket the batch targets.

**Requested fix (either):** (a) add a census flag "any pawn on its 7th rank (White) / 2nd rank (Black)" and exclude such positions from the OCB gate — one comparison, sound (imminent promotions are not drawish; over-exclusion is the conservative direction), or (b) screen as-is only with the mandatory §5.2 audit and explicit main-agent acceptance of the flattening.

### MAJOR-2 — Merge-order trap: the scale must wrap the FINAL total (proven with a live 3-way merge build)

I composed e5a+e5b+e5c in a `/tmp` copy (read-only w.r.t. all real worktrees) and built it:
- **Correct order** (e5a passer bonus in the piece loop; e5c `endgame_king_bonus` inside `raw`; then `raw * drawish_scale(...) / SCALE_ONE`): builds clean after dedup; KNNvK/KBvK/wb_draw stay **0** (scale correctly zeroes e5c's mop-up on drawn signatures); mirror symmetry holds post-merge (0/150 asymmetries on the counterexample family).
- **Wrong order** (e5c appended *after* the scale — the natural textual merge, since e5c's own diff appends `+ endgame_king_bonus(board)` at the end of `evaluate()`): **KNNvK = 28, KBvK = 28, wb_draw = 24 instead of 0** — mop-up added after zeroing silently defeats E5-b's core term. Merge instruction: `raw = material + PST + pair + passers(e5a) + mop-up(e5c)`, *then* scale.
- **Textual clashes confirmed by reading all three diffs:** duplicate `fn chebyshev(a: i32, b: i32) -> i32` in e5a (eval.rs:305) and e5b (eval.rs:315) — identical name+signature → compile error unless deduped; e5a renames `KING_TAPER_CAP`→`PHASE_TAPER_CAP` and refactors `tapered_king_value`→`tapered_value`, while e5b's main.rs comments reference `KING_TAPER_CAP`; three-way textual conflicts on the same lines of `test_eval_piece_values` (main.rs:1181), `test_eval_promotion` (1227), `test_eval_bishop_pair` (1322).
- **Pin shifts measured post-merge (all must be recomputed):** wb_win 439→**1367** (e5a passer +102 + unstoppable +800 — the defender is a lone king so `has_non_pawn_material` is false — + e5c mop-up +26; I reproduced 1367 exactly by hand), KBBvK 680→**708**, KRvK 500→**525**, the defender-pawn pins 220→**202** / 235→**217** / −220→**−202** / 205→**187** (−18 from e5a's passer bonus on the added black a7 pawn), counterexample family 38→**68**. e5b's new tests pin KRvK=500 and KBBvK=680 in two places (`test_eval_e5b_rook_vs_minor`, `test_eval_e5b_win_guard`) — they will fail post-merge. The implementer's §7 cross-read predicted these shifts accurately; I verified them independently by building the merge.

### MAJOR-3 — Test quality: the win-guard test is circular w.r.t. the gate threshold

`test_eval_e5b_win_guard` (main.rs:1626) pins only clear wins with raw **> 300** (335, 400, 427, 429, 439, 500, 680) — every one sits above `OCB_MAX_RAW` by construction, so the test **cannot catch a scale firing in the (100, 300] range**, which is exactly where MAJOR-1 lives. The guard test and the gate share the same threshold assumption; the hole is invisible to the suite. Additionally unpinned boundaries (current behavior verified correct, but a regression would pass the suite): wrong-bishop Chebyshev 1-vs-2 (I verified: king c8 dist 2 → unscaled 440; b8 dist 1 → 0; a8 dist 0 → 0 — but no test FEN sits at distance 2, so a `> 1`→`> 2` bug would go uncaught), and the OCB raw gate at exactly 300/301.
What the tests *do* catch well: a `square_color` parity sign error would swap the wrong-bishop draw/win controls and fail loudly; the mirror test's `mirror_fen` helper (main.rs:219) is a correct vertical-mirror+color-swap (rank reversal, case swap, turn flip, EP rank mirror) — verified not vacuous; turn-independence test is real. Updated pre-existing pins (5 cases in 3 test fns) are hand-justified in comments and I independently verified every new value; the justifications (adding a defender pawn so the lone-minor scale doesn't zero the pinned term) are legitimate.

### MINOR-1 — KBvK/KNvK zeroing is search-invisible: metric-only movement

`has_insufficient_material` fires before eval in search, so the lone-minor scale on KBvK/KNvK (eval.rs:244-266) changes only the **static** eval — the pookie MAE path — not playing strength. This is pre-registered ("KBKvK/KNNvK-style near-draw detection at eval level… eval scaling only"), but the screen must **decompose the equal-bucket delta by signature**: how much of the −3% target comes from rule-based-draw positions (label 0, eval 320/280 → 0) versus search-visible signatures (OCB, wrong-bishop, KNNvK, RvM). If the target is met mostly via the former, the term adds no playing strength and the screen should say so explicitly.

### MINOR-2 — wb_draw depth-6 residual (+120): assessed, not a misfire

Reproduced exactly (d1–d5 cp0, d6 cp120). The root is a theoretical draw and its static eval is correctly 0; the d6 residual comes from the search preferring a bishop-sac line that exits the signature into unscaled KPvK (+120 static — KPK knowledge is absent in *both* binaries, pre-existing). Honestly disclosed by the implementer. One nuance worth noting: at d6 the search now prefers a +120 line over scaled-0 lines — a preference inversion between two drawn lines; harmless here (both are draws) but it shows scaled and unscaled regions can invert line preferences.

### MINOR-3 — RvM scale halves genuine KRvMinor wins (pre-registered, guard letter safe)

**Pre-registration confirmed:** BASELINE_E5.md §E5-b lists "rook-vs-minor endgame scale" among the four genes (it is not marked "optional" in the file). Empirically over 3000 sampled KRvKB/KRvKN positions: scale fired on all, raw ∈ [−256, +259] — **max |raw| 259 < 300**, 0 fired above 300, halving exact (0 mismatches vs trunc(ref·64/128)). So the implementer's "material bounds |raw| below ~280" claim holds and the guard letter is safe (halving a >300 position would still leave >150 > 100 — and none exist). But genuine tablebase wins for the rook side (raw ~250) are halved to ~125 — partial flattening of real wins; gene 64 is a pre-registered choice, the MAE screen decides.

### NIT-1 — Implementer's helper script wrote into the main worktree

`tools/e5b_oracles.py` does `sys.path.insert(0, "/Users/thibaut/ws/morue/tools")`; importing it created `/Users/thibaut/ws/morue/tools/__pycache__/search_eval.cpython-312.pyc` (mtime 2026-12-31 21:38, during this session). That is a write to `/Users/thibaut/ws/morue`, against the "never touch" rule (a Python bytecode cache, not a source edit). I avoided it by running copies from `/tmp` with `PYTHONDONTWRITEBYTECODE=1`.

### NIT-2 — Gene sweep not independently reproducible under read-only rules

The 8/50 OCB sweep required editing `OCB_SCALE` in `src/eval.rs`; a read-only reviewer cannot reproduce it. Not dishonest — flagged as unverifiable-by-reviewer. "32 left in diff" verified (eval.rs:151).

### NIT-3 — Kingless FENs matching the OCB signature change behavior

The OCB gate (unlike the other three, which require kings via `is_lone_king`/`king_square` checks — verified) does not require kings: kingless `8/8/8/8/8/8/8/Bb6 w` evaluates −10 (ref) → −2 (e5b). Invalid input only; the existing kingless pins (`R6R`=1000, lone black king=−19500) match no signature and are preserved (tests pass). Behavior change on invalid FENs only.

### NIT-4 — Coverage loss in updated pins (disclosed by implementer)

Pure lone-minor-vs-bare-king material values are no longer pinned anywhere (now 0 by design); the knight-promotion phase-taper pin was lost (rides on the c8=Q case). Both disclosed in test comments.

---

## 3. Honesty assessment

- **Every locally reproducible number reproduced exactly** (§1): tests, clippy, bench, the full oracle table including all 3 flags, the wb_draw depth profile, the 3000-position fuzz, self-play 8-0, and all 19 static pins (which I additionally hand-derived from the tables). No cherry-picking detected: the static delta table's controls are genuinely delta-0 on my sample; the single >100cp search flag (wb_draw −371) is disclosed with a correct explanation; the knnvk bestmove flip is disclosed; the bench "byte-identical" claim is honestly caveated ("a no-wild-swings guard, not a measurement of the term").
- **One material overclaim (not dishonesty, but it matters for screening):** E5-LOG.md §1 "Win guard made structural… so it cannot touch a clear win" is refuted by MAJOR-1 (3000/3000 sampled counterexamples pre-merge, 800/800 post-merge). The log's §5 discloses the raw-300 cliff but not the imminent-promotion family. The MAE target being PENDING pookie is correctly and repeatedly stated.
- RvM term **is pre-registered** (BASELINE_E5.md §E5-b gene list) — the "optional term" framing in the log understates its pre-registration status, but the term itself is within the pre-registered genes.

---

## 4. Composition risk summary (e5a / e5b / e5c)

All three edit `evaluate()` and the same test functions. Semantic composition (terms add, scales multiply) is sane **if** merged in the right order — proven by my `/tmp` build (§MAJOR-2): raw = material + PST + pair + **passers (e5a)** + **mop-up (e5c)**, then `raw * drawish_scale / 128`. Classic engines scale everything, so scaling e5a's passer bonuses inside OCB positions is consistent — with the MAJOR-1 caveat that the scale then also flattens passer-boosted wins (post-merge counterexample: raw 273 → 68). e5c's mop-up gate (|balance| ≥ 300) is closed on all OCB-gated positions (pawn diff ≤ 1) — no interaction there; it does fire on KNNvK/KBBvK/KRvK/wb_win, which is why those pins shift. Must be recomputed post-merge: every eval pin in all three worktrees (measured shifts in MAJOR-2), plus the `chebyshev` dedup, the `KING_TAPER_CAP`→`PHASE_TAPER_CAP` rename vs e5b's main.rs comments, and the three-way test conflicts.

---

## 5. What the pookie MAE screen MUST check

1. **Pre-registered targets/bands:** equal-position bucket (|label|<100) static MAE **−3% or more** vs the reference; full dev MAE within **+0.5%**; endgame bucket (<10 pieces) within **+2%** (SE ≈ 0.5cp over 46,553 dev positions).
2. **Win-flip audit on the MAJOR-1 family (mandatory):** count dev positions matching the OCB signature with a pawn on its 7th/2nd rank and an unstoppable immediate promotion; report the count and the MAE delta on that family (locally: 100% of sampled such positions are flattened ~4×, raw ±105–196 → ±26–49 pre-merge, up to raw 273 → 68 post-merge; expect ~+110cp *worse* MAE per position vs reference if labels are wins). Also run the general audit: positions with win labels where |ref eval| > 100 and |E5-b eval| < 100.
3. **Signature decomposition of the equal-bucket delta** (MINOR-1): split the −3% into rule-based-draw positions (KBvK/KNvK — search-invisible, metric-only) vs search-visible signatures (OCB, wrong-bishop, KNNvK, RvM). Report both numbers.
4. **Endgame-bucket regression check specifically on OCB positions** — the flattened-win family lives in the <10-piece bucket and can breach the +2% band.
5. **Search MAE @200ms within the A4 band** and the @200ms gate (no significant regression); oracle suite unchanged; self-play sanity on pookie hardware.
6. **If screened post-merge (with e5a/e5c):** re-run all pins (measured shifts in MAJOR-2), verify the scale wraps the final total (KNNvK must evaluate to exactly 0 — the bad-order merge gives 28), dedup `chebyshev`, resolve the three-way test conflicts, and re-run the mirror/turn fuzz on the merged binary.

---

## 6. Methods (reproducibility)

All commands run locally in `/Users/thibaut/ws/morue-e5b` (build/test/bench) or `/tmp/e5b-review` (scratch scripts, merge copies); reference binary `/Users/thibaut/ws/morue-main-ref/moruesec`; `~/.local/bin/uv run --with python-chess` for python-chess checks. Key artifacts: `--eval` batches on both binaries (all pins + counterexamples + mirrors + boundary FENs), UCI depth probes (counterexample family d1–d6, wb_draw d1–d6), `tools/search_eval.py bench --depth 6` on both binaries, `/tmp` copy of `tools/e5b_oracles.py` (sys.path redirected to avoid writing `__pycache__` into the main worktree), `tools/e5b_reference.py fuzz 3000`, `tools/match.py --opponent greedy --games 8 --movetime 100 --seed 42`, OCB win-in-1 sweeps (n=3000 pre-merge, n=800 post-merge), RvM raw-bound sweep (n=3000), and a hand-built 3-way merge (correct and bad order) in `/tmp/e5b-review/merge{,-bad}`. No source file in any worktree was modified; the only file created in the worktree is this review.

**Bottom line:** the implementation is arithmetically honest, mirror-exact, turn-independent, and every reproducible claim checks out — but the OCB gate's win protection is a raw-score proxy with a quantified hole (imminent-promotion wins flattened 4×, persisting post-merge), the win-guard test cannot see it, and the merge order with e5c can silently defeat the whole term. Screen with the fixes and the §5 audits.
