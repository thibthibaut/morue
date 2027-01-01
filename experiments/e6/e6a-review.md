# E6-a REVIEW — KPK bitbase recognizer (adversarial independent review)

Reviewer: independent adversarial review subagent. Target: worktree
`/Users/thibaut/ws/morue-e6a`, branch `e6-a`, base main @ 4973875.
Pre-registration: `/Users/thibaut/ws/morue/BASELINE_E6.md` §E6-a.
Implementer log: `E6-LOG.md` (457 lines). Review date: session date.
Compliance: read-only on source (no .rs edits, no commit, no push); local
only (no ssh to pookie); built/tested/benched in-worktree only; this file
is the only file created. Sibling diffs/logs read-only.

---

## VERDICT: **SAFE TO SCREEN** — with explicit rejection criteria below.

Confidence: **high** on correctness and verification independence (every
claim I could test locally, I re-ran myself and reproduced exactly);
**moderate** on whether the machinery earns its complexity — that is
precisely what the pookie screen must measure, and this review states the
bar it must clear (SIMPLICITY section). No BLOCKERs found. Two MAJOR
screening risks (label-convention ill-posedness of the pre-registered MAE
target; complexity-vs-evidence balance), five MINORs, three NITs — none
block screening; two MINORs are cheap pre-merge simplifications worth
doing regardless of the screen outcome.

---

## 1. What I independently re-ran (all reproduced exactly)

Clean rebuild (`cargo clean` first, to defeat fingerprint caching):

| check | result | vs implementer log |
|---|---|---|
| `cargo build --release` | OK (~1 s) | — |
| `cargo test --release` | **146 + 4 = 150 passed, 0 failed** (6 pre-existing ignored perft tests also pass when run) | matches "146+4" |
| `cargo clippy --release --all-targets` (from clean) | **0 warnings** | matches |
| `moruesec --kpk-verify` | `331352 legal cells (124960 pawn-side wins, 38368 pawn-side draws, 97604 defender losses, 70420 defender draws), 61864 illegal cells, 27782 zugzwang boards; 393216 bytes` | stats identical; build 16.7–30.3 ms here vs claimed 12.04 ms — timing noisy under sibling load, flagged only per protocol |
| `tools/kpk_syzygy_check.py` (re-run) | 662,704 legal positions, covered 662,704/662,704, cursed 0, blessed 0, max\|DTZ\| 20, **WDL agreement 662704/662704 = 100.0000%** | identical |
| `tools/kpk_retro_oracle.py` (re-run) | 2,197,832 legal positions, 23,219,428 edges, fixpoint 31 passes, counts win 249,920 / loss 195,208 / draw 217,576, **agreement 662704/662704 = 100.0000%** | identical |
| `tools/e6a_bulk_check.py --gene blend:300 --classical-engine <ref>` (re-run) | 499,968 boards; turn-independence, averaging formula, gene application, classical fallback, no panics all hold; **mirror symmetry: 168,024 white-pawn boards negate exactly**; counts `{legal_both 326656, legal_one 9392, illegal 163920, probe 336048}` | identical |
| bench d6 vs `/Users/thibaut/ws/morue-main-ref/moruesec` | 6/7 bit-identical (nodes/score/bestmove); `pawn_endgame`: mine 1927 nodes cp0 e1f2 vs ref 2311 cp95 e2e3 | identical to log's Blend{300} row |
| `tools/match.py` self-play, 6 KPK FENs × 2, depth 6, seed 42 (re-run) | **5W 7D 0L (70.8%)**, wins by mate in 19/33/29/36/11 plies (fens 1,2,4,5,6) | identical |
| `tools/e6a_uci_oracle.py --gene blend` (re-run) | KRK + stalemate regression oracles **MATCH reference exactly** (nodes/score/bestmove); KPK cases all PASS with log-identical scores (435 / −435 / 0 / −880 / 420) | identical |
| 15 `test_kpk_known_pins` FENs probed against Syzygy via python-chess (my own script) | **15/15 agree** with the pinned WDL | pins honest |

My own spot checks (`--kpk` / `--eval` on crafted FENs): zugzwang board
`4k3/4P3/3K4/8/8/8/8/8` → w `draw 10000`, b `loss 10000` (equal cp —
turn-independent); its color-mirror → `draw -10000`, eval −455 vs +455
(exact negation); pawn-attacks-king board (`4k3/3P4/...`): w `illegal 0`,
b `draw 0` (illegal-STM skip consistent, cp equal); adjacent-kings board →
`illegal none` both turns → eval falls back to classical (105 = reference
105, no panic); rank-8 pawn → fallback; KRK/kingless → `not-kpk`.

---

## 2. Findings

### BLOCKERs
**None.** Correctness is exhaustively verified by three legs I re-ran
myself (below), the eval contract holds exhaustively, and provenance of
the external oracle is genuine.

### MAJOR 1 — the pre-registered target "KPK-subset MAE near zero" is ill-posed without a label-convention declaration (screening risk, not a code defect)
BASELINE_E6.md §E6-a targets "KPK-subset MAE near zero (bitbase is
perfect knowledge)". That target silently assumes WDL/mate-scale cp
labels. I measured MAE proxies over all 662,704 legal KPK (board, turn)
probes, per-turn labels vs turn-independent predictions (my script, /tmp):

| label convention (win=±X, draw=0) | classical | **Blend{300} (live)** | Override | heuristic+blend |
|---|---|---|---|---|
| ±20000 (WDL-scale) | 13389.8 | 13187.7 | **1676.9** | 3750.6 (override) |
| ±2000 | 1299.4 | **1097.4** | 12090.3 | 1142.8 |
| ±900 (realistic cp) | 560.6 | **358.5** | 12829.2 | 403.9 |
| ±300 | 157.6 | **113.2** | 13232.2 | 142.2 |

Under any realistic cp label scale, **Override is catastrophic** (MAE
~12,000–13,000 cp — its ±20,000 scores are wildly miscalibrated against
modest labels) and **Blend{300} is the best gene**; "near zero" is
unreachable by *any* gene unless labels are WDL-scale. The implementer
flagged this caveat honestly (E6-LOG TL;DR), and leaving `Blend{300}` in
the diff (eval.rs:96) is vindicated by my measurements. **The pookie
screen must pre-declare the label convention before judging this target**,
and should report KPK-subset MAE for both genes (one const flip,
eval.rs:96).

### MAJOR 2 — simplicity vs evidence: ~1,020 lines of engine core for a KPK-only recognizer; strength evidence so far is thin (binding-philosophy gate)
Quantified diff: `src/kpk.rs` 744 new + `src/eval.rs` +155/−3 +
`src/main.rs` ~+120 non-test (CLI + ExitCode) ≈ **~1,020 lines added to
engine core**; ~+360 lines of tests in main.rs; ~915 lines of python
tools + 12 KB of table files; 457-line log. The binding philosophy
(Readme.md "Project philosophy": "If a change needs hundreds of lines of
machinery, it must justify itself with measured strength evidence";
"Simplicity is a merge criterion") makes this the central merge question.
Evidence in hand today: 12 self-play games at depth 6 vs greedy
(reproduced 5W 7D — thin), bench 6/7 bit-identical, MAE targets not yet
measured (pookie-exclusive). See the dedicated SIMPLICITY section (§5)
for the quantification, the cheap-alternative measurement, and the
explicit rejection criteria. **This is a screening condition, not a
defect — but if the screen does not clear the bar, the correct verdict is
REJECT on simplicity grounds.**

### MINOR 1 — verification/logging machinery ships inside the engine core and release binary
`verify_fixpoint` + `FixpointStats` (src/kpk.rs:560–744, ~185 lines),
`build_time`/`memory_bytes` (src/kpk.rs:406–412, exist only for log
reporting), and `--kpk-verify` (src/main.rs:150–172) are all compiled
into the release binary. Sibling precedent (E6-c) keeps its retrograde
oracle in `tools/retro_oracle.rs`, outside the engine. Suggest
`#[cfg(test)]`-gating the checker (the test already invokes it; pookie
can re-verify via `cargo test --release test_kpk_fixpoint_exhaustive`).
`--kpk` batch mode (src/main.rs:216) is justified — it is the tools/
interface, with `--eval` batch precedent (E6-b's tuner uses it).

### MINOR 2 — Blend{cap} draw-zeroing rests on an unenforced invariant
Draws score exactly 0 only because max |classical| over all KPK draw
boards = **160 ≤ cap 300** (I measured this exhaustively via the
reference binary). Nothing pins this invariant; a future eval change
(e.g., post-E6-b-merge rescale, or any PST edit) could silently break
"draws fully zeroed". Suggest either a test asserting
max|classical| ≤ cap over all KPK boards, or an explicit draw→0 rule in
`apply_gene` (eval.rs:107).

### MINOR 3 — second full board scan per leaf eval
`kpk_material` (src/eval.rs:117–151) iterates all 64 squares on every
leaf, on top of `classical_evaluate`'s own 64-square pass. E6-c fuses its
material census into the same pass. Perf flag only (bench nps within
noise: −2.3%..+2.9% across positions; nps is noisy per protocol) — but
fusing would be simpler as well as faster.

### MINOR 4 — gene-sweep evidence asymmetry; Override numbers are implementer-reported only
The left-in diff evidences only `Blend{300}`. Override's claimed
pathology (2W 10D, three fivefold-shuffle draws) is not reproducible
from the left-in diff without editing `KPK_GENE` (eval.rs:96) and
rebuilding — which I did not do (read-only). Pookie must flip the const
to screen Override, or treat those numbers as unverified. Self-play
evidence is thin either way (n=12, depth 6, vs greedy).

### MINOR 5 — "MAE-optimal midpoint" claim is imprecise; zugzwang midpoints are sign-wrong for one STM on 16.5% of probing boards
The dual-STM average gives mutual zugzwangs the midpoint (eval.rs:166–193
comment; E6-LOG §1.3 calls it "MAE-optimal"). Under a uniform
side-to-move prior the expected |error| is **flat on the whole interval
[0, 20000]** — any value in the interval is MAE-optimal; the midpoint is
the MSE-unique choice, not the unique MAE optimum. Measured: 55,564 of
336,048 probing boards (16.5%) carry \|cp\| = 10,000 (zugzwang midpoints,
both colors = 2 × 27,782). On all of them the turn-independent eval is
sign-wrong for one STM. In KPK the wrong-sign case is always "pawn side
to move at a drawn zugzwang scored as a win" — no search decision harm
(truth is draw, so all moves draw), but the flat score feeds the Override
shuffle pathology, and under Blend{300} zugzwang (cp 10,000) and true win
(cp 20,000) **both saturate to classical+300** (verified: 455 vs 425) —
the live gene cannot distinguish them.

### NIT 1 — dead overflow guard in `verify_fixpoint`
src/kpk.rs:636–652: the successor closure silently `return`s at capacity,
so the subsequent `if n_children > children.len()` error branch is
unreachable. Max KPK successors is 12 < 16, so no live bug — but the
guard is dishonest as written. Use a `Vec` or assert inside the closure.

### NIT 2 — unused parameter workaround
`in_check` takes `wk` and discards it with `let _ = wk;`
(src/kpk.rs:153–154). Drop the parameter.

### NIT 3 — log imprecision on Syzygy provenance
E6-LOG §4.3 says the tables were "copied from python-chess's test data";
the actual upstream path is `data/syzygy/regular/` in the python-chess
repo. The files themselves are genuine (see §3) — only the log's
description is imprecise.

### Verified-correct claims (credit where due)
- **Turn-independence holds by construction**: `kpk_bitbase_cp`
  (eval.rs:179–196) probes both hypothetical STMs and never reads
  `board.turn()`; verified exhaustively (bulk check re-run: cp and eval
  equal across turns on all 499,968 boards).
- **Mirror symmetry proven and exhaustively verified**: under
  color-swap + `s ^ 56`, each STM's White-perspective value negates
  (c′(stm′) = −c(opp stm)), so the average negates exactly; the
  illegal-STM skip is mirror-consistent (the pawn-attack illegality maps
  correspondingly). Bulk check: 168,024 boards negate exactly; my spot
  FENs confirm (±455, ±10,000).
- **Legality equivalence is airtight**: the Syzygy check enumerates all
  662,704 python-chess-legal positions and requires the Rust probe to
  answer on every one (Rust-legal ⊇ python-legal); the Rust table has
  exactly 2 × 331,352 = 662,704 legal cells → the sets are equal.
- **Win-flip protection verified exhaustively**: gate is exact-material
  (eval.rs:117–151); bitbase WDL perfect (three legs); under Blend{300},
  min classical on white-pawn win boards = +70 → score +370 > 0; max on
  black-pawn win boards = −70 → −370 < 0; draws → exactly 0. No genuine
  win is zeroed or negated. Notably the bitbase *fixes* an old-eval
  win-flip: `test_search_wins_hanging_queen` now expects exactly 0 where
  the old eval said +125 on a Syzygy-confirmed draw.
- **Side-to-move conversion chain correct**: bitbase STM-WDL → dual-STM
  White-perspective average → gene → search negates for Black
  (src/search.rs:449–454); STM scores negate between turns (pinned in
  `test_kpk_eval_turn_independence`).
- **50-move/repetition convention consistent**: the search has its own
  draw knowledge (src/search.rs:471, `is_draw`: search-path repetition +
  halfmove clock); the bitbase ignoring them matches the engine
  convention; the Syzygy check found 0 cursed wins / 0 blessed losses, so
  the WDL mapping never had to exercise that difference.
- **Pins honest**: 15/15 verified against Syzygy independently; the five
  updated classical pins keep their old expected values via
  `classical_evaluate`, whose body is byte-identical to the old
  `evaluate` (diff shows only the impl header moved).
- **Bench flag understood**: `pawn_endgame` (`8/8/8/4k3/8/8/4P3/4K3 w`)
  is a draw per Syzygy (wdl 0, both turns; dtz 0) and per `--kpk`
  (`draw 0`); the reference's cp95 was depth-6 search optimism over a
  static +70. Bestmove flip e1f2 vs e2e3 is an intended eval change, not
  a regression.
- No `unwrap`/`expect`/`panic` in the new non-test engine code
  (kpk.rs, eval.rs clean; clippy deny rules hold from a clean build).

---

## 3. Verification independence (dimension b) — genuinely independent, with one mapped circularity

- **Syzygy leg — provenance verified genuine.** Local
  `tools/syzygy/KPvK.rtbw` (7,824 B, md5 `f3cce67836b0fff3fb28f72c003d1ba1`)
  and `.rtbz` (4,176 B, md5 `7bc6496b47e5f949491e1f0edd256d05`) are
  **byte-identical** (git blob sha `1af4d64c…` / `06e9217b…`, matching the
  GitHub API listing) to upstream python-chess `main`
  `data/syzygy/regular/`, whose `SOURCE.txt` cites
  `http://tablebase.sesse.net/syzygy/` (the standard Syzygy 3-4-5
  distribution). The current sesse.net originals have the same sizes but
  different md5s (`46f6ef49…` / `54460894…` — a different generator
  build); I probed both sets on an 8,000-position random legal sample:
  **0 WDL disagreements** (DTZ also agreed where probeable). Combined
  with the local files' exhaustive 100% agreement with two independent
  retrograde implementations, the oracle data is genuine and correct.
- **Python retrograde oracle — independent.** Code read
  (tools/kpk_retro_oracle.py): all move generation, legality,
  mate/stalemate and insufficient-material detection come from
  python-chess; six material classes (KPK/KQK/KRvK, both colors) closed
  under play; **zero promotion assumptions** (promotions recurse into
  the KQK/KRvK classes with real move gen); own in-place WDL fixpoint.
  Structurally shares no code or data with the Rust generator. Re-run:
  100.0000% agreement.
- **Rust fixpoint self-check — partially circular, and the log says so
  honestly.** `verify_fixpoint` (src/kpk.rs:597) re-uses the builder's
  `for_each_successor`/`is_legal`, so it cannot catch a successor-
  generation or legality bug shared with the builder (it *does* catch
  predecessor-generation bugs: a wrongly-Draw position with all-winning
  successors is rejected). The independence gap is covered by the two
  external legs plus the legality set-equality argument above. The one
  assumption not proven inside Rust — `promoted_value`'s "KQK/KRK win
  but for immediate stalemate/capture" (src/kpk.rs:214) — is validated
  end-to-end by both external oracles (the python oracle needs no such
  assumption; Syzygy resolves promotions with real tables).
- **Try-to-break attempts (mine):** crafted FENs for illegal-STM skip,
  both-illegal fallback, rank-8 pawn, adjacent kings, mirror pairs,
  zugzwang both turns, black-pawn mirror path — all behaved correctly
  (§1). I found no counterexample to the contract.

---

## 4. Dimension traces (a)–(f)

**(a) Correctness / dual-STM averaging.** Turn-independence holds by
construction (the probe ignores the board's actual turn); mirror
symmetry holds algebraically and exhaustively; side-to-move conversion
in search is correct (search.rs:449–454); gate conditions exact;
win-flip protection verified exhaustively (§2). Zugzwang midpoints: see
MINOR 5 — principled as an MSE-optimal turn-independent scalar given the
pinned contract, loosely claimed as "MAE-optimal", sign-wrong for one
STM on 16.5% of probing boards with no search decision harm in KPK
(truth draw ⇒ all moves draw), but flat scores that feed the Override
shuffle pathology and are indistinguishable from true wins under
Blend{300} (saturation).

**(b) Verification quality.** Genuinely independent (§3): authoritative
external oracle with verified provenance + from-scratch python oracle
with no shared code + exhaustive contract checks I re-ran. The
implementer's own log is candid about the Rust self-check's limits and
about the first python oracle's unsoundness (memoized minimax on cyclic
graphs) — good adversarial culture. No circular verification found.

**(c) SIMPLICITY.** See §5 (dedicated).

**(d) Test quality and pin honesty.** 7 new tests, all genuinely
executed (verified in the test run, not skipped); exhaustive tests
(fixpoint over all 393,216 cells; mirror over all legal probes) run in
~0.5 s in release. 15 pins verified 15/15 against Syzygy independently
— hand-computable textbook positions (rook-pawn draw, key-square win,
rule of the square, stalemate fortress, promotion race, mutual
zugzwang), not copies of oracle output. The 5 updated classical pins
keep old values through a byte-identical `classical_evaluate`. One
semantics change honestly documented: `test_search_wins_hanging_queen`
now expects exactly 0 (bitbase draw) instead of 0 < score < 500.

**(e) CLI modes in the engine binary.** `--kpk` (batch probe interface
for tools/) has direct repo precedent (`--eval` batch, used by E6-b's
tuner) — acceptable. `--kpk-verify` duplicates `test_kpk_fixpoint_exhaustive`
and ships ~185 lines of checker + logging accessors in the release
binary — MINOR 1 recommends `#[cfg(test)]` gating. The `main() →
ExitCode` change is clean and needed for the nonzero-exit contract.

**(f) Composition with siblings.** See §6.

---

## 5. SIMPLICITY assessment (dedicated)

**Quantification.** Engine core: **~1,020 lines added** (src/kpk.rs 744
new; src/eval.rs +155/−3; src/main.rs ~+120 non-test). Tests ~+360.
Tools ~915 lines python + 12 KB tables. Log 457 lines. Total ~2,100
lines for a KPK-only recognizer. Of the engine-core lines, ~185 are the
in-binary exhaustive checker + logging accessors (MINOR 1 — cuttable via
`#[cfg(test)]`); the retrograde build/probe/legality/mirror core
(~560 lines) is lean for exact KPK knowledge in array-board style — no
bitboards, std-only, small functions, why-comments; I found no fat in
the generator itself.

**Could a ~50-line recognizer capture most of the benefit? Measured
answer: mostly, but not safely.** I implemented a fair textbook
heuristic (~40 lines: rule of the square + key squares + rook-pawn
b7/g7 case) and measured it over all 662,704 legal (board, turn)
probes against the bitbase:

- per-turn WDL agreement **82.58%** (a cruder first variant: 73.5%);
- errors: **65,688 missed wins** (called draws) and **49,768 FALSE wins**
  (called wins on drawn positions — a win-flip risk; E6-c's oracle work
  shows how dangerous false classifiers are in this codebase);
- integrated with the same dual-STM blend, it captures **77.5%** of the
  bitbase's KPK-subset MAE gain at ±900/±2000 label scales, but only
  **34.7%** at ±300 labels (MAE table in MAJOR 1) — the bitbase's
  marginal value is concentrated exactly where labels are small and on
  zugzwang boards (heuristic error concentrated there).

So: a cheap recognizer gets most of the *average* MAE gain but gives up
perfect WDL knowledge, introduces ~50k false wins, and loses the
pre-registered "KPK-subset MAE near zero" property entirely (under any
label convention, only exact knowledge approaches it — if labels are
WDL-scale).

**What the screen must show for ~1,000 lines to earn their keep**
(rejection criteria): (i) endgame-bucket (<10 pieces) static MAE
improvement **beyond the +0.5% band** on full dev, with the KPK fraction
of the bucket reported (dilution: my measured per-KPK-position MAE delta
is ~202 cp at ±900 labels — bucket-level gain = that × KPK fraction);
(ii) KPK-subset MAE near zero **under the pre-declared label
convention** (MAJOR 1); (iii) no bucket regresses > +2%; (iv)
`search_mae_200ms` within the A4 band; (v) gates vs SF1800/SF2500 @200 ms
no significant regression (two-proportion z, p > 0.05) — and ideally a
conversion improvement in pawn-endgame book exits, since that is the
machinery's strength justification; (vi) cap robustness: cap=300 was
picked from a 3-value sweep on n=12 self-play games plus the
max|classical|=160 measurement — semi-calibrated, not fully; if cheap,
screen cap ∈ {200, 400} on the real panel (one const). **If (i) fails or
(v) shows no strength conversion, REJECT on simplicity**: the heuristic
alternative captures 35–78% of the gain at ~1/20th the lines, and the
philosophy explicitly makes simplicity a merge criterion. If the
KPK-subset near-zero target is judged independently valuable under the
declared convention, only the full bitbase qualifies and the complexity
is justified by the pre-registration itself.

**Recommended simplifications (non-blocking, do regardless):** (1)
`#[cfg(test)]`-gate `verify_fixpoint`/`build_time`/`memory_bytes` and
`--kpk-verify` (MINOR 1) — shrinks engine core by ~195 lines and the
release binary; (2) fuse `kpk_material`'s scan into the classical pass
(MINOR 3); (3) pin the |classical| ≤ cap invariant with a test or make
draws explicitly 0 (MINOR 2); (4) fix the dead overflow guard (NIT 1).

---

## 6. Composition risk with sibling E6 diffs (all touch eval.rs)

- **Textual conflicts are certain at merge.** All three diffs edit the
  `evaluate()` region of src/eval.rs: E6-a splits it into
  `classical_evaluate` + wrapper (eval.rs:27, 52–58); E6-b restructures
  the consts/material routing inside the same body and moves
  `BISHOP_PAIR_BONUS`; E6-c appends a census + `apply_endgame_recognizers`
  call at the end of the same body. In main.rs, only E6-a changes
  `main()`/CLI; E6-b and E6-c add tests only — but E6-a and E6-b both
  edit the same classical pin tests (E6-a repoints them to
  `classical_evaluate`; E6-b changes their expected values for
  PST_SCALE) → conflicting hunks, semantically composable.
- **Semantic interactions:** material gates are disjoint — E6-a fires on
  exactly-one-pawn + two kings; E6-c's KQKP/KQBP need a queen, KBNK needs
  bishop+knight, and its fortress gate ("kings and pawns only") requires
  ≥ 3 rams (≥ 6 pawns), so no overlap with exact-KPK; layer order is
  therefore irrelevant. **E6-b is the real semantic interaction**:
  PST_SCALE 100→50 halves the classical scores that Blend{300} pulls
  from (my measured KPK classical range [−160, +160] shrinks; draws
  remain zeroed since |classical| ≤ 300 still holds; wins remain
  classical+300) — E6-a's §5.4 static tables and the bulk-check
  `--classical-engine` comparisons must be re-run post-merge. E6-b's
  tuner fit its weights **without** the KPK layer (its `--eval`-based MAE
  landscape changes on KPK subsample positions post-merge) → re-tune or
  accept staleness; note the tuner patches consts **by name between
  markers**, so the merge must preserve those marker lines.
- **Process flags:** E6-c's E6-LOG.md still has unfilled placeholder
  sections (§9 sibling cross-read, §10 recommendation) — confirm its
  final left-in state before merge planning. E6-b's cross-read predates
  the siblings' logs.
- **Post-merge:** re-run all three logs' verification suites (E6-a bulk
  check with `--classical-engine` against the merged binary; E6-b
  heldout; E6-c oracle suites), per all three logs' own recommendations.

---

## 7. What the pookie screen must check

1. **Pre-declare the KPK-subset label convention** (WDL/mate-scale cp vs
   modest cp) before judging "KPK-subset MAE near zero" — under modest
   labels no gene achieves near-zero and Override is catastrophic
   (MAJOR 1 table). Report KPK-subset MAE for **both** genes (flip
   `KPK_GENE`, eval.rs:96, one const).
2. `static_mae_dev` full panel: endgame bucket beyond the +0.5% band; no
   bucket > +2% regression; **report the KPK fraction of the endgame
   bucket** and the KPK-subset MAE separately (dilution arithmetic, §5).
3. `search_mae_200ms` within the A4 band; `bench_nodes_d8` (expect only
   KPK-material positions to differ from reference).
4. Gates vs SF1800/SF2500 @200 ms, 40 paired games, z-test p > 0.05 (no
   regression) — and look specifically for **conversion improvement in
   pawn-endgame book exits** (the self-play signal, n=12, suggests it;
   the gates are the real measurement).
5. **Overfitting checks:** sealed heldout spot-check (E6-b style); cap
   sensitivity {200, 300, 400} on the real panel if cheap (cap=300 is
   the one hand-picked-ish parameter); confirm gains are not concentrated
   near the 6 self-play FENs / 15 pins (structurally impossible for WDL —
   the table is exhaustive — but the gene cap is the calibrated-only-
   weakly part).
6. Accept (or reject) the `pawn_endgame` bench flag as an intended eval
   change: bitbase draw, Syzygy-confirmed (wdl 0 both turns), reference
   cp95 was search optimism over static +70.
7. Post-merge re-verification with siblings present (§6): bulk check
   `--classical-engine`, tuner heldout, E6-c oracles; confirm E6-c's
   final diff state (its log §9–10 are placeholders).
8. nps is noisy under sibling load — flag only, per protocol; fixed-depth
   node counts are the deterministic signal (my bench reproduced the
   log's exactly).

---

## 8. Reproducibility appendix (reviewer commands, all from `/Users/thibaut/ws/morue-e6a`)

```
cargo clean && cargo build --release          # ~1 s
cargo test --release                           # 146+4 passed, 0 failed
cargo clippy --release --all-targets           # 0 warnings (from clean)
./target/release/moruesec --kpk-verify         # stats identical to log
uv run --with python-chess tools/kpk_syzygy_check.py --engine target/release/moruesec
uv run --with python-chess tools/kpk_retro_oracle.py --engine target/release/moruesec
python3 tools/e6a_bulk_check.py --engine target/release/moruesec \
    --classical-engine /Users/thibaut/ws/morue-main-ref/moruesec --gene blend:300
uv run --with python-chess tools/search_eval.py bench --engine <binary> --depth 6   # mine and reference
uv run --with python-chess tools/match.py --engine target/release/moruesec --opponent greedy \
    --games-per-fen 2 --start-fens tools/e6a_kpk_fens.txt --depth 6 --seed 42 --max-plies 300
uv run --with python-chess tools/e6a_uci_oracle.py --engine target/release/moruesec --gene blend
# provenance: git hash-object tools/syzygy/KPvK.rtbw  -> 1af4d64c187464d79749bd7a9ef4e3c017d2508c
#             (== upstream python-chess main data/syzygy/regular/KPvK.rtbw blob)
# reviewer-only scripts (in /tmp, not in the worktree): exhaustive Blend-claim
# measurement, textbook-heuristic WDL/MAE quantification, 15-pin Syzygy check,
# 8,000-position local-vs-sesse table comparison.
```

*Review complete. No source files were modified; no commits or pushes;
no remote machine used.*
