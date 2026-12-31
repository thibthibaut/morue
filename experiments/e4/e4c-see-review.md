# E4-c REVIEW — SEE capture ordering + quiescence pruning (independent adversarial review)

- Worktree: `/Users/thibaut/ws/morue-e4c` (branch `e4-c`, uncommitted diff + untracked `src/see.rs`), base main @ ebfe1bd
- Reviewer: independent adversarial reviewer (local machine only; no source modified; no commit/push; no remote use)
- Date: 2026-12-31. Pre-registration read from the read-only copy `/Users/thibaut/ws/morue/BASELINE_E4.md` §E4-c (the file is absent from this worktree — same situation sibling e4b reported; the §E4-c text matches the task prompt).
- Method: full diff read (incl. untracked `src/see.rs`), symbolic trace of the swap algorithm, mechanical old-vs-new diff of the `board/mod.rs` extraction, `cargo test --release` (148+4) + `--ignored` (6/6) + clippy (0 warnings) on V2 **and on rebuilt V1/V2b scratch copies**, exact reproduction of every bench cell (ref/V1/V2/V2b × d6/d7/d8) vs `/Users/thibaut/ws/morue-main-ref/moruesec`, UCI sleep-pattern spot-checks, a ~17,100-case differential oracle sweep of `static_exchange_evaluation` vs a python-chess brute-force legal-recapture minimax (scratch copies in /tmp only), and a 72-position out-of-suite divergence sweep (V2 vs ref @d7).

---

## Verdict

**SAFE TO MERGE** (V2 as pre-registered: SEE ordering in `move_score` + quiescence pruning of SEE<0 captures, promotions kept, in-check branch untouched) — **confidence: high** on implementation correctness and on every measured claim (all reproduced exactly, see §4); the residual pin-blind-spot risk is real, quantified below, and must be carried into the pookie @200ms gate. No BLOCKER, no MAJOR. 4 MINOR, 4 NIT (non-blocking; suggested fixes listed in §7).

**What the decisive pookie @200ms gate should check** (in priority order):
1. **MAE@200ms vs reference on the 2000-position screen within the Amendment-A4 band** (MAE within +2%, Spearman within −0.01). This is the real strength risk: V2 changes leaf evaluations, and pruning drift *compounds with depth* (evidence: V2b inflates +25cp vs ref at d9 on kiwipete while matching at d6–d8; V2 itself matched ref exactly at d9 on kiwipete, cp15 — encouraging but one position).
2. **Bestmove agreement on a pin-heavy tactical suite at @200ms** — positions where the best move is a capture whose only "defender" is pinned (the documented blind spot, §2). My out-of-suite sweep found 2/72 bestmove flips at d7, *both* picking moves a deeper reference search disfavors, with up to +10cp score inflation. Count misses vs reference; any mate/tactic oracle miss = reject per pre-registration.
3. **Depth reached @200ms vs reference** (node throughput): V2 should reach ~1 ply deeper; the SEE per-node cost (array copy + a `Vec`-allocating attack scan per exchange ply, computed twice per quiescence capture) was unmeasurable cleanly under sibling load — nps here is noisy, flag don't decide.
4. **Self-play @200ms vs the reference engine** (not just vs greedy — the log's 8/8 self-play was vs greedy, movetime-based, and I did not re-run it under load).

---

## 1. Correctness traces

### (a) The swap algorithm (`src/see.rs`) — verified exact modulo the documented legality blindness

Symbolic trace: the forward pass (`see.rs:114-146`) matches the classic CPW swap formulation — `gain[d] = value(piece on target) − gain[d−1]` (`see.rs:127`), attackers re-scanned from the mutated scratch array every ply (`see.rs:120` → `least_valuable_attacker` → `attackers_to_in`), and the backward pass `gain[d−1] = −max(−gain[d−1], gain[d])` (`see.rs:148-150`) is algebraically identical to CPW's; I re-derived the stand-pat minimax semantics and confirmed post-pass `gain[0]` is the game-theoretic value under the model's assumptions. The CPW early-break optimization is omitted — same result, more work ("slow but correct" claim holds).

Edge cases traced by hand and empirically:
- **X-rays**: re-scan after vacating origin squares is exact; rays *through* the target square correctly never count (the target is never empty mid-sequence, matching reality). EP victim removal (`see.rs:81-87`) correctly both un-blocks and un-covers rays (victim pawn removed before first re-scan).
- **En passant**: `captured = target − forward_offset` (`see.rs:82`) verified against `Color::forward_offset` (White +8 / Black −8, `src/board/piece/mod.rs:41`); bounds-guarded; no ep can arise mid-sequence (true).
- **Promotions**: initial move's promotion exact (`see.rs:90-93`); mid-sequence pawn recapture on the promotion rank modeled as queen (`see.rs:130-137`). I built a discriminating case (`rr2k3/1P6/1n6/8/8/8/8/R3K3 w - - 0 1`, a1a8) where the branch is load-bearing (with modeling SEE=0, without it +220): **rust = 0, brute-force oracle = 0** — branch correct.
- **King as 20_000 attacker**: traced defended/undefended target cases; the huge value makes the backward pass resolve king-recapture legality correctly in the cases examined (e.g. Qxd5 vs king-defended pawn with/without a white defender of d5 both give the true value). Documented approximation; see MINOR-3 for one overbroad doc sentence.
- **Bounded loop**: `MAX_EXCHANGE_PLIES = 64` (`see.rs:106`), guard `depth + 1 >= 64` breaks *before* the write (`see.rs:114`), so `gain[63]` is the last write — no overflow even on absurd FENs; each capture removes one piece so ≤63 captures is sound. Defensive but untested (MINOR-2).
- **Empirical differential sweep** (the strongest evidence): ~17,100 capture cases across 12 seeds (random capture-biased playouts + 250 sparse random endgames per seed stressing promotions/ep/kings + 18 handcrafted x-ray/ep/promotion/king cases + the bench positions), comparing `static_exchange_evaluation` against a python-chess brute-force minimax over **legal** recapture sequences with stand-pat at every decision, full recapture choice, captured-material-only accounting and queen-only recapture-promotion modeling (matching SEE's documented model), plus an LVA-restricted oracle variant to discriminate swap-greedy approximation from bugs. Result: **46 mismatches (0.27%), zero unexplained**. 45 involve a pre-existing pin or king (the documented blind spot; I hand-verified several, e.g. `c5e5` where Nc6 is pinned to e8 by the b5 bishop: rust −800 vs true +100). The 1 remaining case (`d5e4` in `1nbqkbnr/4ppp1/r7/3p3p/1p2P3/3P4/P1QK1PPP/RNB2BNR b k e3 0 8`) is a **discovered pin** — the d3 pawn becomes pinned to the d2 king by the d8 queen only after d5 vacates; rust 0 vs true +100. Same documented legality blindness, new sub-form (see MINOR-3). **Zero** mismatches attributable to x-ray re-scan, EP handling, promotion modeling, backward pass, or loop bounds. The LVA-greedy approximation never changed a value in the sample (no LVA-only mismatches).

### (b) The quiescence pruning guard (`src/search.rs:392-399`) — placement verified sound

- Applied **only** in the `!in_check` branch, after `generate_legal_captures()` + the exact stalemate check (`search.rs:377-381`), before `order_moves`. The in-check branch (`search.rs:401-412`) is textually untouched — all evasions searched.
- Promotions always kept via short-circuit `m.promotion().is_some() ||` (`search.rs:393`) — SEE never even runs on them, so the promotion-gain blind spot cannot cause a prune. Quiet promotions (also emitted by `generate_legal_captures`) are kept too.
- All-pruned → `return alpha` (`search.rs:395-399`): fail-hard consistent with the unpruned path (which also returns `alpha` when no capture raises it); stalemate-sound because the unpruned list was non-empty (a legal capture exists ⇒ legal moves exist). `is_draw` is checked at node entry (`search.rs:352`), MAX_PLY returns before capture gen (`search.rs:357-364`) — pruning never runs there.
- Quiescence never probes/stores the TT (verified by reading the whole function) — **V2 pruning cannot poison TT entries**. Stop paths (`if self.stopped { return 0; }`) and the root's `return None` on stop are outside the diff hunks. Null-move subtrees inherit the pruning at their quiescence leaves — heuristic stacking only, no correctness interaction. Draw detection: noted that pruning can also miss a *drawing* resource (a SEE<0 capture leading to an immediate repetition scores 0 and would be pruned) — same pre-registered "pruning can miss tactics" risk class, worth one word in the log's risk section.
- **Can it prune a tactically winning capture?** Yes — exactly the pin blind spot. Quantified vs the node savings: ~0.16% of random captures are mis-signed in the dangerous direction (rust<0, true>0; 29/17,100, all pin-involved), and at search level 2/72 random positions @d7 flipped bestmove (both to moves deeper search disfavors, ≤+10cp inflation) while saving 20–55% nodes per position. That is the trade the pre-registration accepted; it is now measured rather than asserted.

### (c) `board/mod.rs` refactor — behavior-preserving, verified three ways

1. Mechanical: normalized old-vs-new diff of `first_piece_on_ray`→`first_piece_on_ray_in` (`board/mod.rs:553`) and `attackers_to`→`attackers_to_in` (`board/mod.rs:580`) shows **only** indentation, the `self.pieces`→`pieces` parameterization, and `self.first_piece_on_ray`→`first_piece_on_ray_in` — logic token-identical, same scan order, same bounds checks. The old private method had exactly 2 call sites, both inside old `attackers_to`, both migrated.
2. Empirical: all 16 perft/perft-stats tests pass (10 default + 6 ignored-run) — perft exercises `is_legal_move`→`is_square_attacked`→`attackers_to`→`attackers_to_in` millions of times; plus `test_attackers_to`/`test_attack_boundaries`/`test_is_square_attacked` green.
3. The reference bench column reproduced exactly at d6/d7/d8 (§4), which exercises the same path.

### (d) Move-score bands vs sibling E4-b — arithmetic verified; merge overlap confirmed

Band arithmetic checked: captures = `1000 + (see/10).clamp(-44,44) + (10·victim−attacker)/10` (`search.rs:578-579`); SEE is always a multiple of 10 (all `see_value`s are; gain arithmetic preserves it) so `/10` is exact; victim ≥ 1 in the capture branch (EP special case is pre-existing, verified against base) so the tiebreak ∈ [0,5] with no negative-division surprise. Bands: captures 956..=1049, capture-promotions 1057..=1155, killers 500, promotions 101..=106, quiets 0 — separations hold by construction (1049 < 1057; 956 > 500).

Sibling read (e4b diff): e4b leaves the capture line unchanged but adds `else if` history scoring and changes `move_score`/`order_moves` signatures; its quiet killers score **500 + history (≤499) = up to 999**, which **overlaps e4c's capture floor 956..=999 when merged** (a high-history killer can outrank a losing-SEE capture) — e4c's log flags this accurately. (Separately, e4b's history quiets 0..=499 already overlap its own promotions 101..=106 — an e4b-internal issue, noted for the merger.) Textual conflicts listed in §5.

### (e) V2b rejection — numbers reproduced; the stated reason is imprecise (MINOR-1)

All V2b cells reproduce exactly (−57.1% @d8; kiwipete d7 bestmove e2a6 vs ref d5e6; bookexit1 d7 +10cp). But the kiwipete d7 flip is a **0cp tie-break flip**: ref, V2 and V2b all score the position cp45 at d7; the bestmove differs only by ordering. Statically Bxa6 (e2a6) wins a clean bishop (a6 has zero black attackers) while dxe6 wins a recaptured pawn — yet at d9 **all three engines play d5e6** (ref cp15, V2 cp15, V2b cp40), and after 1.Bxa6 the reference finds ...exd5 equalizing (~cp10): the "clean" bishop is positional compensation. So V2b's d7 choice is genuinely the inferior move, but the *measured* cost at d7 was 0cp; the real drift shows at depth (V2b +25cp vs ref at d9). Rejecting V2b remains sound (larger deltas ≤10cp vs ≤5cp, a bestmove flip, for only ~3% more nodes) — but the log's phrase "kiwipete d7 bestmove change = real tactical loss" overstates the d7 evidence.

### (f) Test quality — good core, four unpinned branches (MINOR-2)

The 9 new tests (`src/main.rs:1728-1851`) cover: depth-0, depth-1, depth-2 with stand-pat indifference, the backward-pass stand-pat option (the crucial minimax feature — `test_see_defender_stands_pat` is the best of the lot), EP both ways, king model both ways, initial capture-promotion both ways, the pin blind spot, and an in-check evasion integration test. Pre-existing tests: diff is **pure additions** (verified hunk-by-hunk) — nothing modified or masked; all 148+4 pass on V2, V1 and V2b (I built and ran all three). Gaps (all verified correct empirically in this review, but unpinned): mid-sequence pawn-promotion branch (`see.rs:134`), x-ray re-scan (the module's central claim has no direct unit test), the **SEE=0 threshold boundary** (the V2/V2b gene boundary has no test), and the `MAX_EXCHANGE_PLIES` guard.

---

## 2. Residual risk quantification (for the pookie gate)

- SEE mis-sign rate on random captures: 46/17,100 (0.27%) total, of which 29 (0.17%) in the pruning-dangerous direction (rust<0, true>0) — **all** involve pins (pre-existing or discovered-by-the-capture). Safe-direction errors (overvalue) only waste nodes.
- Search-level divergence out-of-suite (72 random non-bench positions @d7, V2 vs ref): 7 score diffs, max |Δ| 10cp (guard threshold is 50cp — no flag); 2 bestmove flips (2.8%), both to moves a d9 reference search disfavors, with up to +10cp optimism. In-suite: bestmoves identical on all 21 cells, deltas ≤5cp (reproduced).
- Depth amplifies drift (V2b +25cp @d9 kiwipete); V2 matched ref exactly @d9 on that position.

## 3. Repo philosophy — holds

Array board throughout (SEE works on a `[Option<Piece>; 64]` scratch copy; no bitboards); small functions with WHY-comments; no `unwrap`/`expect`/`panic` in non-test code (the only `unwrap`s in the diff are in test helpers, `src/main.rs` see_of / the new search test — convention-compliant); literal underscores (`20_000`); tests in `src/main.rs`; `src/eval.rs` untouched (git status: only `board/mod.rs`, `main.rs`, `search.rs` modified + `see.rs` untracked); `mod see;` placed alphabetically; SEE's own piece values deliberately decoupled from eval (documented, consistent with the `piece_rank` convention). Clippy `--release --all-targets`: 0 warnings.

## 4. Guards vs pre-registration — every claim reproduced exactly

| claim | result |
|---|---|
| Target −10% nodes @d8 | **V2 −54.4% reproduced exactly** (9,252,905 vs 20,270,216; per-position cells all match to the node) |
| V1 fallback −6.6% @d8, score-exact | reproduced (18,926,434; kiwipete +4.8%; 0cp + identical bestmoves on all 21 cells, V1 binary rebuilt from scratch) |
| V2 score deltas ≤5cp, bestmoves identical on 21 cells | reproduced cell-for-cell (kiwipete d6 +5, tactical d6/d7/d8 −5, bookexit2 d7 +5; rest 0) |
| V2b −57.1%, ≤10cp, kiwipete d7 bestmove change | reproduced exactly (8,697,032; e2a6 vs d5e6; bookexit1 d7 +10) |
| Oracle suite unchanged, 148+4, all variants | reproduced on V2, V1, V2b (rebuilt); pre-existing tests unmodified (pure-addition diff); 6/6 ignored perft pass |
| eval.rs untouched, perft unaffected, clippy clean | verified |
| Reference validity (byte-identical unmodified base) | reference column reproduced exactly at d6/d7/d8; cross-matches e4b's independent column |
| UCI spot-check cross-validation | reproduced (kiwipete d6: ref 780305/cp70/e2a6, V2 352059/cp75/e2a6 via sleep pattern) |
| nps flagged noisy, not used for decisions | correct practice; confirmed node determinism across my re-runs |
| Self-play 8/8 vs greedy (V1, V2) | **not independently verified** (movetime-based, noisy under sibling load; low evidentiary value either way) |

Measurement-honesty note: every number in E4-LOG.md that I could check, I reproduced exactly — including the unflattering ones (V1 miss, kiwipete +4.8%, V2b drift). No cherry-picking detected. The only unfixed weakness: in-suite-only score-delta reporting (my out-of-suite sweep adds the missing picture, §2).

## 5. Merge risk (sibling diffs read)

- **e4b (history)**: direct textual conflict on the band-comment block above `order_moves` (both diffs rewrite the same comment lines — guaranteed manual resolve); e4b changes `move_score`/`order_moves` signatures and all 5 `order_moves` call sites (e4c changes none, but its `move_score` body edit sits in the same function → resolve carefully); both touch the `search.rs` import block (different lines, likely auto-merge); tests appended in `main.rs` at different anchors (e4c before the UCI section ~line 1714; e4b at file tail ~line 2759 — likely auto-merge, helper names `see_of` vs `sq` don't collide). **Semantic**: merged bands overlap at 956..=999 (e4b quiet-killer 500+history vs e4c capture floor) — e4c's log flags this correctly; history values also shift because V2 changes which nodes are searched. Re-bench the combination per merge policy.
- **e4a (PVS)**: single hunk in the negamax move loop (~line 290); e4c's hunks (import ~12, quiescence ~379-399, move_score ~513-579) don't overlap textually — likely auto-merge. Semantic interaction (PVS scouts smaller trees under V2 pruning) → re-bench. e4c's claim of no stop-path interaction holds (e4c touches no stop handling).
- **e4d**: search.rs hunks at ~40 (consts), ~291, ~316 — no textual overlap with e4c's hunks; re-bench semantically.
- **e4e (in-place make/unmake)**: heavy `board/mod.rs` rewrite; its hunks (old lines 163-209, 376-505) don't textually overlap e4c's (228-338 extraction, tail free functions), and it keeps `make_move`, `pieces` (pub(crate)) and `is_en_passant`, so `see.rs` remains source-compatible — but it renames `is_legal_move`→`is_legal_move_inplace` and reworks movegen, so the merged tree must re-run perft + the full oracle suite + SEE oracle spot-checks before merging.

## 6. Findings

**BLOCKER: none.**

**MAJOR: none.**

**MINOR-1** — V2b rejection justification overstates the evidence (log §"Genes and variants" / problems #5). The kiwipete d7 bestmove change is a 0cp tie-break flip (all three engines score cp45 at d7); the tactical inferiority of e2a6 only shows at d9 (all engines then play d5e6; V2b's root score inflates to cp40 vs ref cp15). The rejection decision is sound; the sentence "kiwipete d7 bestmove change = real tactical loss" should be corrected to match what was measured.

**MINOR-2** — Test coverage gaps in the 9 new tests (`src/main.rs:1728-1851`): no test pins (i) the mid-sequence pawn-promotion branch (`src/see.rs:134` — verified correct here with a load-bearing case), (ii) x-ray re-scan after vacating origin squares (the module's central correctness claim), (iii) the SEE=0 threshold boundary (the V2/V2b gene boundary), (iv) the `MAX_EXCHANGE_PLIES` guard (`src/see.rs:106-114`). Suggest adding four small tests; none blocks merge.

**MINOR-3** — Documentation accuracy in `src/see.rs` module docs (lines 13-16): "legal ones (undefended target) score correctly" is overbroad — a *legal* king capture whose only defender is pinned scores −19,900 and would be pruned in quiescence (same pin blind spot, king-flavored). Also the pin blind spot includes **pins discovered by the capture itself** (vacating a ray blocker; my oracle case `d5e4` … rust 0 vs true +100), not only pre-existing pins — one sentence would make the pruning-relevant risk precise.

**MINOR-4** — The log's risk section reports only in-suite score deltas. Out-of-suite @d7 (72 random positions): 7 score diffs ≤10cp and 2 bestmove flips (both to moves deeper search disfavors, ≤+10cp inflation). Consistent with the pre-registration (no >50cp), but the pookie gate should see these numbers; suggest appending them to the log.

**NIT-1** — SEE is computed twice per quiescence capture (retain `search.rs:393` + `move_score` `search.rs:578`) and once per capture per main-search node; each exchange ply allocates a `Vec` via `attackers_to_in`. Per-node cost unmeasurable cleanly under sibling load (nps noisy — flagged, not decided); wall-clock @d8 was still ~2.5× faster than reference under load (11.7s vs 29.4s), so the node saving pays for it, but pookie should confirm throughput @200ms.

**NIT-2** — `test_search_quiescence_in_check_keeps_losing_capture_evasion` (`src/main.rs:1827`) is structurally tautological today (the retain is textually inside the `!in_check` branch); it is valuable only as a regression tripwire. Fine as is; just don't cite it as evidence the in-check branch is unpruned — the code structure is the evidence.

**NIT-3** — LVA tie-break among equal-value attackers is deterministic but arbitrary (`min_by_key` first-minimum, `src/see.rs:59`); equal-value choice can matter in rare x-ray configurations (classic swap approximation). Never observed to change a value in ~17,100 cases.

**NIT-4** — Process note: `BASELINE_E4.md` is absent from the worktree (read from the main checkout, read-only; text matches the task prompt). Same as sibling e4b; consider copying pre-registration files into each worktree at spawn time.

## 7. Suggested non-blocking fixes (any merge may proceed without them)

1. Correct the V2b justification sentence (MINOR-1).
2. Add the four unit tests (MINOR-2) — I can supply the mid-sequence-promotion FEN (`rr2k3/1P6/1n6/8/8/8/8/R3K3 w - - 0 1`, a1a8 → SEE 0) and an x-ray FEN on request.
3. One doc sentence on discovered pins + king-capture wording (MINOR-3).
4. Append the out-of-suite divergence numbers to the log's risk section (MINOR-4).

## 8. Reproduction (reviewer artifacts, all in /tmp scratch copies — worktree untouched except this file)

- Oracle sweep: `/tmp/e4c-oracle/oracle.py` (python-chess brute-force legal-recapture minimax + LVA variant), harness `review_see_dump` in `/tmp/e4c-oracle/src/main.rs` (scratch copy only), results `/tmp/e4c-oracle/mismatches-*.tsv` (12 seeds).
- Divergence sweep: `/tmp/e4c-oracle/divergence.py`, results `/tmp/e4c-oracle/divergence-d7-s{7,8}.tsv`.
- V1/V2b rebuilt variants: `/tmp/e4c-v1`, `/tmp/e4c-v2b` (retain block removed / threshold `> 0`), benches reproduced from those binaries.
- Commands run in the worktree (read-only): `cargo test --release` (148+4), `cargo test --release -- --ignored` (6/6), `cargo clippy --release --all-targets` (clean), `cargo build --release`, bench d6/d7/d8 for worktree binary and `/Users/thibaut/ws/morue-main-ref/moruesec`, UCI sleep-pattern spot-checks @d6 and @d9.
