# E9 card — Knight-outpost bonus (static eval term)

> **STATUS: PROPOSAL / NOT APPROVED / NO CODE**
>
> Docs-only pre-registration card. **No implementation exists. No engine was
> built or run. No screen (static MAE, search MAE, bench, match) was executed
> for this card.** Branch base (unchanged):
> `eca4137aa576d8a9bb1de92922dc362958374d13`. **Date-stamped verification
> (2027-01-01) at main `233dff9c12b31237b0028033fb9939671f1f7973`:** the
> main-reference pin `455b641ba2c7c92fc78bc93cbe160f510e603dc6` is
> **deliberately retained as eval-identical** — git blob comparison at that
> main SHA shows **zero changes under `src/`** (including `src/eval.rs`), so
> the pin builds the same engine. Exact identity claims (blob-identical to
> the pin at main `233dff9…`, verified 2027-01-01): `src/` (whole tree),
> `FRESH_HOLDOUT_PROTOCOL.md`, `PANEL_EXCLUSION_SOURCES.md`, `ANALYSIS.md`,
> `BASELINE_E8.md`, `tools/static_mae.py`, `tools/sample_fresh_holdout.py`,
> `tools/fastgate.sh`, `tools/match.py`, `tools/search_eval.py`,
> `tools/endgame_suite.fen`, `tools/panel_exclusions.fen`,
> `tools/panel_exclusions_manifest.json`, `experiments/e4/e4-research-eval.md`,
> `experiments/e4/e4-research-search.md`, `experiments/icca-scout.md`.
> Every path changed between the pin and main `233dff9…` is a
> docs/report/tooling/ledger file (no `src/` change). `METRICS.md` is the one
> cited file that differs — additively only (an appended paper-figure
> section); its cited metric-1/metric-3 rows are verbatim-identical at main
> `233dff9…` (verified 2027-01-01). Citations below are pinned @ `455b641…`.
> **Single strict
> admission rule (review R2): NO engine evaluation of any kind — including the
> §6a dev fast loop — may occur before BOTH (a) master approval of this card
> AND (b) a fresh-panel amendment pinning the exact card head SHA and the
> fresh-panel main-reference SHA (see §6b.3).** All §6 steps describe the
> post-approval procedure only; none has been performed — this file is the
> card, any implementation would be a separate PR (file-vs-implementation,
> review R6). FEN legality in §4 was checked with the python-chess library
> (`is_valid()`); that is a library validity check, not an engine run or a
> screen. Correction history: `abd9fc232e5034710d853cc258fb57af64342458`
> initial card · `41ffb2b30f406052b698f70216603b3eaf27179b` V3-manifest
> wording · `33ebdac8de25daa163c39445b987bae64e2b5132` outpost-review NO-GO
> corrections R1–R6 + PENDING V4 · `53b6ba285cfff7e9b36394803b1f2c2033818469`
> outpost-review round2 RC1–RC6 · this commit: re-review GO minor
> corrections (§5 REJECT/PARK vocabulary, date-stamped main verification,
> exact identity claims).

---

## 1. Hypothesis

A small, flat, color-symmetric **knight-outpost bonus** — awarded to a knight
on an advanced square that is **supported by an own pawn and no longer
chasable by enemy pawns** — reduces static MAE on positions containing
outpost knights (the piece-activity / context-blindness error class observed
in the loss analysis) without regressing any canonical panel bucket, and is
**dead-draw-inert by construction** (the detector's own precondition, not a
bolted-on exclusion, does the dead-draw work — the lesson of E5-c and E7-T3).

## 2. Exact mutation point (single pre-registered pin)

Target file (specification only): `src/eval.rs` @ branch base
`eca4137aa576d8a9bb1de92922dc362958374d13` — 231 lines, `BasicEval`;
verified blob-identical to the eval pin at main `233dff9…` on 2027-01-01
(zero `src/` changes, git blob comparison), return expression at line 41. **No code exists** (NO CODE status);
everything below is what an implementation *would* change, and §6 describes
the post-approval procedure only (R6/RC5).

- Call site (verified against the base file): `impl Evaluate for
  BasicEval::evaluate()` — after the piece loop, an implementation would
  extend the returned expression
  `score + bishop_pair_bonus(white_bishops, black_bishops)` (line 41) with
  `+ outpost_bonus(board, Color::White) - outpost_bonus(board, Color::Black)`.
- New constants:
  - `const OUTPOST_BONUS: i32 = 10;` — **the single pre-registered pin.
    No sweep, no alternative weights.** (Published range for context only:
    Toga manual +10…+16 central knight outpost; SF-classic table up to +35.
    The pin is deliberately at the low end because `KNIGHT_TABLE` already
    pays up to +20 cp for central squares — the E5-a double-count lesson.)
  - `const OUTPOST_MAX_PER_SIDE: usize = 2;` — cap ⇒ maximum term magnitude
    ±20 cp per side.
- New function: `fn outpost_bonus(board: &Board, color: Color) -> i32`
  (~20 lines, stack-only, **zero dynamic allocation**, pure `board.pieces`
  array lookups with border-checked file/rank arithmetic; no `attackers_to`
  (heap-allocating), no ray walks, no Vec — E8 batch rule and eb29114
  philosophy compliant).
- Detector spec (pre-registered exactly; White perspective, Black mirrored
  via the existing `s ^ 56` convention already used by `piece_square_value`):
  a knight of `color` on square (file f, rank r) qualifies iff **all** hold:
  1. **Advanced band**: White r ∈ {3,4,5} 0-indexed (4th–6th rank); Black
     r ∈ {2,3,4} (mirror of White via r → 7−r).
  2. **Supported**: own pawn at (f−1, r−1) or (f+1, r−1).
  3. **Unchasable**: no enemy pawn at (f−1, r′) or (f+1, r′) for any r′ > r.
  Bonus = `OUTPOST_BONUS` per qualifying knight, capped at
  `OUTPOST_MAX_PER_SIDE` per side. Flat: **no phase taper** (avoids the
  E7-T3 taper-defect class).

## 3. Rationale from observed losses — and what this card does NOT explain

Sources: `ANALYSIS.md` + `analysis/` @ origin/main
`455b641ba2c7c92fc78bc93cbe160f510e603dc6` (PR #11, merged); loss FENs
verified against `analysis/critical_fens.txt` (same SHA).

- Mechanism note (ANALYSIS.md §3 @ `455b641…`): morue's eval is material + PST + tapered
  king + flat bishop pair; "**no** king-safety, passed-pawn, pawn-structure,
  rook-activity, **or mobility term**". `KNIGHT_TABLE` (base `eca4137`) is
  context-free, max +20 cp center — it cannot see pawn support or
  chase-ability.
- Game 11 (`r5k1/ppp3b1/6R1/3n4/3P4/8/PP3PPP/5RK1 b - - 0 3`): morue static
  **+160 vs SF +36 (diff +124)** — "morue overvalues material while black's
  Bg7+Nd5+Ra8 are active".
- Top individual disagreements are face-value-material errors in both
  directions: `rr3bk1/5p1p/6p1/n2qp3/2P1P3/4B3/P1N3PP/1R3R1K w - - 0 6`
  (morue −755 vs SF −21) and `r5k1/ppp3b1/4Rnp1/3Q4/3P4/8/PP3PPP/5RK1 b - - 0 2`
  (morue +980 vs SF +260). Buckets: queens-on +206 vs queenless −147;
  middlegame +229 vs endgame −61 (ANALYSIS.md §3).
- `ANALYSIS.md` H2 lists "knight on outpost" among the activity-term options;
  H2's rook/trade-down parts became E8 cards B/C — **the knight-outpost
  option was never carded** (de-dup record in §8).

**Acknowledgment (required):** this detector does **not** explain game 11's
Nd5. In the game-11 FEN, black's pawns are a7 b7 c7 (g7 holds the
bishop), so the support squares for Nd5 (c6, e6) are **empty**
(verified with python-chess against the loss FEN) — the knight is advanced and
centralized but *unsupported*, and condition 2 fails. The card claims only
the activity-blindness **class** (context-free material+PST misprices piece
activity), not that specific loss. Diagnostics must therefore use constructed
outpost FENs (§4 controls) and the pre-registered dev slice, not game 11.

## 4. Dead-draw re-audit — explicit constructed FENs (not verbal certainty)

Every FEN below was re-validated with python-chess 1.11.2 `is_valid() = True`
(round 2, RC1). **Probe methodology (recorded per row):** rows whose endgame
has a locally available Syzygy table (python-chess 1.11.2 bundled sesse.net
3–4–5-man WDL tables) were **independently probed** with `probe_wdl` —
rows 1–4, 7, 8, 10, 11 (results in the table). Rows 5–6 (KNNvKP) and the
row-9 family (KRvKPP) have **no local table**: rows 5–6 are
**reviewer-tablebase-verified** (outpost-review round2 probe) and are marked
as such — **not independently re-probed on this machine**; row 9 is verified
by legal-move enumeration plus a local KQvKR line probe. **No draw or win
status is claimed without a recorded probe source.** Detector traced per §2
(scripted trace, round 2). "Term" = the outpost term's contribution to the
eval diff vs the unmodified base.

| # | family | constructed FEN | status (probe source) | detector trace | term |
|---|---|---|---|---|---|
| 1 | KBvK | `7k/8/8/8/8/8/6B1/K7 w - - 0 1` | **FIDE-dead** (Art. 5.6); local: `is_insufficient_material()=True`, Syzygy WDL=0 | no knight exists → no candidate square | 0 |
| 2 | KNvK, knight out of band | `7k/8/8/8/8/8/6N1/K7 w - - 0 1` | **FIDE-dead**; local: insuff=True, WDL=0 | Ng2: r=1 ∉ {3,4,5} → band fails | 0 |
| 3 | KNvK, knight **in band** | `7k/8/8/8/2N5/8/8/K7 w - - 0 1` | **FIDE-dead**; local: insuff=True, WDL=0 | Nc4: r=3 ∈ band ✓; no white pawns exist → supported=FALSE (support gates first) | 0 |
| 4 | KNNvK, both in band | `7k/8/8/8/2N1N3/8/8/K7 w - - 0 1` | **theoretical draw, NOT FIDE-dead**; local: insuff=False, Syzygy WDL=0 | Nc4, Ne4: both r=3 ∈ band ✓; no white pawns → unsupported → 0 | 0 |
| 5 | KNNvKP Troitzky family — **true draw, defender pawn BEYOND the line** (RC1; replaces the round-1 row whose pawn sat behind the line — see direction note below) | `5k2/8/8/8/2N5/7p/7N/K7 w - - 0 1` | **draw — reviewer-tablebase-verified** (outpost-review round2); local: `is_valid()`+trace only, KNNvKP table not present locally, **not independently re-probed** | Nc4: r=3 ∈ band ✓, no white pawns → unsupported → 0; Nh2: r=1 ∉ band; black has no knights → 0 both sides; black pawn h3 far advanced; black king f8 not in check | 0 |
| 6 | row 5 mirrored (colors reversed) | `k7/7n/7P/2n5/8/8/8/5K2 b - - 0 1` | same probe status as row 5 (reviewer-verified draw; not locally re-probed) | black Nc5: mirrored band ✓, no black pawns → unsupported → 0; Nh7 out of band; white has no knights → 0; white pawn h6 far advanced; white king f1 not in check | 0 |
| 7 | KBvKN (White K+B vs Black K+N) | `7k/8/8/8/8/2n5/6B1/K7 w - - 0 1` | **theoretical draw, NOT FIDE-dead** (helpmate exists); local: insuff=False, **Syzygy WDL=0** | black Nc3: mirrored band ✓; no black pawns → unsupported → 0; white has no knights → 0 | 0 |
| 8 | wrong-bishop KBP v K | `k7/P7/1K6/8/8/8/8/B7 w - - 0 1` | **theoretical draw**; local: **Syzygy WDL=0** (a1 dark bishop cannot control light a8) | no knights → 0 | 0 |
| 9 | KR vs 2P — **WIN pin (Black), not a dead draw** (RC1) | `7k/8/8/8/8/8/pp6/R5K1 w - - 0 1` | **Black win, verified**: all 11 White legal moves allow an immediate black promotion (enumerated, python-chess); 1.Rxa2 b1=Q+ line probed local Syzygy KQvKR **WDL=−2** (White to move). No KRvKPP table locally | no knights → 0. Pin: eval must remain clearly favoring Black | 0 (win pin) |
| 10 | promoted knights KNNvK — explicit representative FEN | `7k/8/8/1N1N4/8/8/8/K7 w - - 0 1` | same family as row 4; local: **Syzygy WDL=0 on this exact FEN** | Nb5, Nd5: both r=4 ∈ band ✓; no white pawns → unsupported → 0. Array board stores no promotion history — indistinguishable from row 4 | 0 |
| 11 | KBNvK — **theoretical WIN (White), win pin** (R3/RC1) | `7k/8/8/8/2N5/8/6B1/K7 w - - 0 1` | **White win, local Syzygy WDL=+2** (White to move) — tablebase-verified | Nc4 in band, no white pawns → term 0; pin: eval must remain clearly winning for White | 0 (win pin) |

**FIDE-dead vs theoretical-draw precision (R4/RC1, probe-backed):** KBvK and
KNvK (rows 1–3) are **FIDE dead** (Art. 5.6) — locally verified
(`is_insufficient_material()=True`) and WDL=0. KNNvK (rows 4, 10) is **not**
FIDE-dead (locally verified `is_insufficient_material()=False` — mate
positions exist with cooperative play) but is a **theoretical draw** (local
Syzygy WDL=0 on both FENs); the term == 0 requirement on it guards
equal-bucket phantom inflation rather than FIDE-dead inflation. KBvKN (row 7):
not FIDE-dead, theoretical draw — **locally probed WDL=0**. Wrong-bishop KBPvK
(row 8): theoretical draw — **locally probed WDL=0**. Rows 5–6: draws per the
**reviewer's tablebase probe** (not locally re-probed; KNNvKP table absent).
Rows 9 and 11 are **win pins**, not draws (row 11 locally probed WDL=+2;
row 9 Black win verified by enumeration + KQvKR line probe WDL=−2).

**Troitzky direction (corrected per RC1):** in KNN vs KP, a defender pawn
blockaded **on or behind** the Troitzky line is a theoretical **win for the
KNN side**; dead draws require the defender pawn **beyond** the line
(advanced past it). The round-1 rows 5/6 (defender pawn on its starting
rank, blockaded by a knight) were therefore **mislabeled as draws and are
withdrawn**; the replacement rows 5/6 above use the reviewer's
tablebase-verified draw FENs with the defender pawn far advanced (h3 / h6).
Exact line squares are **not asserted** in this card.

**Controls (the detector is not vacuously zero):**

| control | constructed FEN | trace | term |
|---|---|---|---|
| POSITIVE (fires) | `r5k1/pp3ppp/8/3N4/2P5/8/8/R5K1 w - - 0 1` | Nd5: f=3, r=4 ∈ band ✓; support pawn **c4 present** ✓; black pawns a7 b7 f7 g7 h7 — none on c/e files above rank 4 → unchasable ✓ | **+10 White** |
| NEGATIVE (chasable) | `r5k1/pp3ppp/4p3/3N4/2P5/8/8/R5K1 w - - 0 1` | same, plus black pawn **e6** (file e, r=5 > 4) → chasable → condition 3 fails | 0 |

**Scope note (honest):** the cohort guard covers *material* dead-draw
signatures (the E5-c/E7 lesion class). Drawn positions with real material
(e.g., a drawn KNPvKNP knight endgame) are legitimate eval territory where
the term may fire; that is signal, not phantom inflation, and is measured by
the slice/bucket MAE rather than excluded by construction. The fast-loop
cohort test (§6a step 2) requires eval diff == 0 vs the main-reference binary on
every **dead-draw cohort** FEN (rows 1–8, 10); the **win pins** (rows 9, 11)
are tested separately for sign preservation.

## 5. Predicted effect (honest)

Small. Full-dev MAE effect likely −0.1…−0.4% (near the ≈0.5 cp standard
error — which is why the **slice** is the primary detector, not full dev).
Outpost-slice target: **−3%+** static MAE vs the main-reference binary
(E8 card pattern). Equal and endgame buckets expected neutral; the term is
MG-weighted by construction (advanced band + support pawn). Strength effect:
small positive or neutral via better knight placement in middlegames; the
fixed-depth A/B (§6) decides. If the slice improvement is < 3%, §7 applies
with its own vocabulary: 0 ≤ improvement < 3% ⇒ inconclusive zone ⇒ **PARK**
(not automatic falsification); improvement < 0 ⇒ **REJECT**.

## 6. Validation design

**Admission gate (single strict rule, review R2 — applies to every step of
§6): NO engine evaluation of any kind — including this dev fast loop, slice
scoring, or cohort diffs — may run before the §6b.3 admission (master
approval + fresh-panel amendment). All steps below describe the
post-approval procedure only; none has been performed.**

### 6a. Fast loop — ≤15 min, jobs ≤ 2, one **master-issued** CPU token

Interpretation fixed now: a single **master-issued** CPU token (one machine
allocation issued by the master — this card does not self-allocate compute),
at most **2 worker jobs** (`--jobs 2`), **no parallel gate farms**.
**Strength measurements are outside this loop** (§6b).

**Outpost slice — mechanical definition (pre-registered, R1/RC3).** Slice
= rows of the dev TSV whose normalized four-field FEN yields ≥1 qualifying
knight for either color under the §2 detector spec. Reference script:
`tools/outpost_slice.py` (pure-Python replica of §2 over four-field FENs;
**uses no engine**) must be committed before any engine evaluation; until it
exists, §2 is the mechanical definition of record.
**No-engine script preapproval (RC3):** because the script performs no
engine evaluation, it is preapproved to be committed and run — with its
outputs (exact slice row count **n**, slice FEN list, list SHA-256) recorded
in the implementation log — **before master approval/admission**; the
admission amendment then pins the recorded n, so **n is known at admission
time**. This card does not guess n.
**Slice denominator (explicit, RC3):** slice MAE = (1/**n**) Σ_{i∈slice}
|eval_cp(FEN_i) − label_i|, where the denominator **n** is the
script-recorded slice row count, identical for candidate and main-reference
binaries; eval_cp is the engine `--eval` White-perspective cp.
**Label provenance (corrected, RC3):** dev TSV = the 46,553-row clean dev
sample (`sample_dev.tsv`) behind METRICS.md metric 1 `static_mae_dev`
(`hl_measure.py mae --split dev`) and metric 3; label = the second TSV
column, cp labels produced by the lichess DB eval JSONL pipeline (pookie
`~/data/lichess_db_eval.jsonl.zst`; primary PV `pvs[0]`, per-entry depth/cp
filter, deepest qualifying entry — the label rules of
`FRESH_HOLDOUT_PROTOCOL.md` §Label and position rules); `tools/static_mae.py`
reads the column as float.
**Script-vs-Rust disagreement handling (RC3):** the Python script is the
definition of record for slice membership; once the Rust detector exists, a
**no-engine** diff of the two slice lists over the same dev TSV must show
**zero disagreements before any engine evaluation**; any disagreement ⇒
implementation bug ⇒ fix and re-diff; an unresolved disagreement blocks
evaluation (PARK).
**Underpowered rule (fixed now):** **n < 200 ⇒ PARK** (A7.3).
**Inconclusive zone (RC3/A7.3):** slice MAE improvement ≥ 3% ⇒ target met;
0 ≤ improvement < 3% ⇒ inconclusive ⇒ **PARK**; improvement < 0 ⇒ REJECT.

Budget (all steps post-admission only):

| step | content | budget |
|---|---|---|
| 1 | Pre-registration: this card, pin, cohort FEN list, slice definition, decision rules — fixed **before any build**; pin values recorded in the log before screening (E8 batch rule) | 2 min (docs) |
| 2 | If approved, the implementer would: create own branch, implement the §2 gene, `cargo build --release` (~4 s), `cargo test --release` — existing suite plus new tests: mirror symmetry (mirror FEN → negated eval), dead-draw cohort diff == 0 vs main-ref (rows 1–8, 10), startpos unchanged (diff == 0), win-preservation pins (rows 9, 11), oracle suite unchanged — all post-admission only | 3 min |
| 3 | Static screen (post-admission only): `python3 tools/static_mae.py --engine target/release/moruesec --tsv ~/data/sample_dev.tsv --jobs 2` — full 46,553-position dev (`sample_dev.tsv` per METRICS.md metrics 1/3), one master-issued machine, 2 workers. Tool header @ `455b641…` (verbatim): "Shards the TSV across --jobs workers so a full 46k-position dev screen takes ~1-2 min on a laptop"; usage default `[--jobs 6]`. Pre-registered cap `--jobs 2` ⇒ conservative budget | 4–6 min |
| 4 | Outpost-slice scoring (post-admission only): `--eval` batch over the reference-script slice FEN list, candidate vs main-ref binary | 1 min |
| 5 | Log writing + buffer | 3 min |
| | **total** | **≤ 15 min** |

Static bands (E5-style, fixed now): full dev within **+0.5%** of the
same-day main-reference build; no canonical bucket regresses **> +2%**;
slice target **−3%+** vs main-ref. Reference values are measured against a
main-reference binary built from the **same** origin/main commit on the same
day (A/B perspective rule), not hardcoded from older commits.

### 6b. Pre-merge gates — OUTSIDE the fast loop (main agent; all post-admission per §6b.3)

1. **Fixed-depth strength A/B**: `tools/fastgate.sh <candidate> <main-ref>
   <depth> <fenfile> [jobs] [games-per-fen]` on `tools/endgame_suite.fen`
   and book exits (`match.py --depth` mode; deterministic). Run later, not
   inside the 15-minute loop; decision threshold fixed at panel admission.
2. **Search guard**: `search_mae_200ms` within the A4 **+2%** band (pookie,
   exclusive window).
3. **Sealed evaluation via the ACTUAL fresh-holdout protocol** — not a new
   seed or md5, not a new panel. Cited from `FRESH_HOLDOUT_PROTOCOL.md`
   @ origin/main `455b641ba2c7c92fc78bc93cbe160f510e603dc6` (**merged by
   PR #27**, merge commit `e50bf80f62a2617fcd12fcaa15c6248be823f2d5`;
   sampler `tools/sample_fresh_holdout.py` @ same SHA; 26/26 synthetic tests
   + independent sign-off; NO SCAN RUN). PR #27 terminology is operative:
   expected SHA/count remain explicit master arguments (no audit values
   hardcoded) and the `production_destination_guard` metadata field is
   documented. **Note:** the on-main protocol text @ `455b641…` still says
   "approved v3 manifest" (env `APPROVED_V3_PANEL_EXCLUSIONS_SHA256/COUNT`);
   the master's PR #29 correction supersedes it — **PENDING V4** (below).
   Protocol body:
   - **Seed `20270101`** (`rng = random.Random(20270101)`).
   - **Algorithm R**, exactly as pre-registered: reservoir `n = 232000`;
     for each post-initial eligible row with 1-based eligible-stream index
     `i`: `j = rng.randrange(i); if j < n: reservoir[j] = position` —
     exactly one `randrange` call per post-initial eligible row; no calls
     for initial fill, duplicates, exclusions, or unqualified rows;
     reservoir slot order is output order.
   - **Approved exclusions — PENDING V4, not final** (applied before the
     reservoir): public `~/data/panel_exclusions.fen` / pinned in-repo
     `tools/panel_exclusions.fen` @ `455b641…`. **Master correction on
     PR #29: the V3 artifact missed raw `.fen` lines and color-reversed
     forms, so V3 is NOT final and must not be called final.** V3 values
     (PR #26, merged as `782309a97ce84df1f5bbbb414d3770815e1cb05a`;
     pinned artifact `tools/panel_exclusions.fen` + aggregate-only manifest
     `tools/panel_exclusions_manifest.json` @ `455b641…`): 47,020 keys,
     SHA-256 `da383f5dc4d8397ee8e3f3c14b958b34b955d1530e68b7cfa78692454214b526`
     — recorded here as **superseded-pending, not final**. The approved
     **V4** SHA-256/count will be published by the master; this card will be
     updated to the V4 values at that time, and **no sealed evaluation may
     occur before V4 is published, verified, and admitted by amendment**.
     Production runs take the expected SHA/count as explicit master
     arguments (`--exclusions-sha256` / `--exclusions-count`; on-main env
     names `APPROVED_V3_*` pending the V4 rename) — mismatch or missing
     value aborts; no audit values hardcoded in the sampler — plus every
     normalized key in old sealed `~/data/sample_heldout.tsv`;
     `verification_overlap` between the output and the union of both key
     sets must be exactly **0**. **RC6:** the V4 amendment must also update
     the A7 panel doc and the on-main protocol docs
     (`FRESH_HOLDOUT_PROTOCOL.md`) and the `APPROVED_V3_*` env terminology —
     **not only the CLI args in this card**; a card-only edit is not
     sufficient admission.
   - Label rules as pre-registered there: primary PV `pvs[0]` only;
     per-entry filter `depth >= 30`, nonempty `pvs`, integer `cp`,
     `|cp| <= 2000` (boundaries accepted); deepest qualifying entry, ties
     keep first; `cp` accepted even when a `mate` key coexists; four-field
     FEN normalization; dedup first-occurrence → exclusions → reservoir.
   - Output: `~/data/fresh_holdout_232k.tsv` (headerless,
     `<four-field-FEN>\t<integer-cp>`) with `.sha256` / `.meta.json`
     sidecars; production run is master-only on pookie.
   - **Sealed buckets (fixed now; R5/RC1/RC4):** dead-draw cohort = §4
     rows 1–8 and 10, with per-row probe status as recorded in §4
     (FIDE-dead rows locally verified via `is_insufficient_material`;
     theoretical-draw rows locally probed WDL=0 where tables exist;
     rows 5–6 reviewer-tablebase-verified) — **win pins (rows 9, 11) are
     NOT in this cohort**; startpos + common openings; tactics subset
     (label |cp| ≥ 300 from the TSV label column); and the **additive
     decisive aggregate: ALL rows with |label| ≥ 300 cp (any material)**,
     reported separately from the tactics subset. **Numeric aggregate band
     (RC4):** over the n_agg aggregate rows, Δ_agg = MAE_cand − MAE_main;
     paired per-row absolute-error differences d_i = |eval_cand,i −
     label_i| − |eval_main,i − label_i|; SE = s_d/√n_agg (sample std of
     d_i); guard band **G = max(0.02 × MAE_main_agg, 1.5 × SE)**; Δ_agg > G
     ⇒ REJECT, otherwise pass; n_agg, SE and G always reported. Every
     guard applies to every bucket.
   - **Admission — single strict rule (R2/RC2), stated identically in the
     banner, §6, §6b.3 and §9**: master approval + fresh-panel amendment
     required **BEFORE ANY engine evaluation, including the dev fast
     loop**. This card is not in the fixed A7 candidate set
     (`HELDOUT_PANEL_2027-01-01.md`), so the amendment is the admission
     mechanism. The amendment must pin verbatim: (i) the **exact card head
     SHA** of the approved card (a file cannot embed its own commit SHA —
     the amendment and the PR record pin it; prior heads `abd9fc2…`,
     `41ffb2b…`, `33ebdac…`, current head pinned in the PR body and
     comments); and (ii) the **pinned fresh-panel main-reference SHA**:
     `455b641ba2c7c92fc78bc93cbe160f510e603dc6` — **deliberately retained
     as eval-identical** — verified 2027-01-01 at main `233dff9…`: zero
     `src/` changes vs the pin (git blob comparison; see banner).
     No variant admitted. No engine evaluation of any kind before both
     pins exist.
4. **Slow loop**: winrate gate vs SF19 (`tools/match.py`, book-exit paired
   starts + endgame suite, referee-side Syzygy adjudication) — outside the
   fast loop, master-scheduled.

## 7. Falsification criteria (pre-registered; single pin — no sweep rule)

Verdict vocabulary (fixed now, RC5): **REJECT** = hard-guard breach or
regression beyond a numeric band — the gene is dead for that exact hash.
**PARK** (A7.3 + panel rule 5) = target miss, inconclusive zone, or
underpowered sample — **no merge, no reject-on-null, no re-gene on the same
panel/holdout, no silent re-roll**; only a master-approved new
panel/holdout amendment can re-open the proposal. Each criterion below is
labeled with its verdict.

1. Full dev MAE regresses **> +0.5%** vs the same-day main-reference build ⇒ **REJECT**.
2. Any canonical bucket regresses **> +2%** (equal / 100–500 / ≥500 / ≥20pc /
   10–19pc / <10pc, per the canonical panel) ⇒ **REJECT**. Additive
   decisive aggregate |label| ≥ 300 cp (all material, §6b.3): Δ_agg > G
   with **G = max(0.02 × MAE_main_agg, 1.5 × SE)** (RC4 band, §6b.3) ⇒
   **REJECT**; otherwise pass.
3. Outpost-slice MAE vs main-ref (denominator n = script-recorded, §6a):
   improvement **≥ 3%** ⇒ target met; **0 ≤ improvement < 3% ⇒
   inconclusive zone ⇒ PARK** (A7.3, RC3); improvement **< 0 ⇒ REJECT**;
   **n < 200 ⇒ underpowered ⇒ PARK**.
4. **Any nonzero eval diff on the §4 dead-draw cohort FENs (rows 1–8,
   10)** vs main-ref ⇒ dead-draw inflation ⇒ **REJECT**; **win-pin sign
   flip on rows 9 or 11 ⇒ REJECT**.
5. Mirror-symmetry or startpos-unchanged test failure ⇒ **REJECT** (bug).
6. Win-preservation pin violated ⇒ **REJECT** (E5-b lesson).
7. Outside-loop gates: fixed-depth A/B regression beyond the threshold fixed
   at admission, `search_mae_200ms` beyond the +2% A4 band, or any
   sealed-panel guard breach ⇒ **REJECT/PARK** per gate for that exact
   hash (one-shot rule; no re-gene on the same holdout).
8. **Single pin**: if 10 cp fails the slice target, the card is PARKed — no
   re-pin, no sweep, no weight shopping without a new pre-registered card
   (E4-d F3 / E7 selection-adjusted-bars lesson).

## 8. De-dup record (closed lines and cards this proposal avoids)

Pawn shield (E2-b FAIL) · flat rook open/semi-open file (E2-d FAIL) · rook
7th rank (E7-T1 REVERT) · enemy-piece tropism (E7-T3 HOLD) · positive
passed-pawn bonuses (E5-a/a2/a3, 4 negatives) · blocked-passer zeroing ·
blockade-aware passer tables · doubled/isolated/backward pawns (E2-c) ·
mop-up + endgame king activity (E5-c FAIL) · bad bishop (E7-T2, advanced to
gates) · OCB/drawish scales (E5-b) · KPK bitbase / Texel / KQKP-KBNK-fortress
(E6) · king ray/battery (E8 Card A) · trade-down (E8 Card C) · threat matrix
(E8 Card T) · rook K/Q-on-file targeting (E8 Card B) · exposed advanced-pawn
penalty (E8-c′) · check extensions / qsearch quiet checks
(`experiments/e4/e4-research-search.md` §11 @ `455b641…`, excluded).
Outposts appear only as *surveyed*, never implemented or carded:
`experiments/e4/e4-research-eval.md` @ `455b641…` — survey entry **§1.5**
(line 42, "Knight outposts (and bishop outposts)") and prioritization note
**§3** (line 211: "Not in the top-8 (lower priority / costly on a mailbox
board): … outposts (cheap Low-cost mg term — reasonable to add alongside
#8)"); `experiments/icca-scout.md` @ `455b641…` — outpost-specific
honorable mention at **line 308** ("Outposts (knight + bishop) — … In your
E4 survey §1.5; not yet tried."). Baseline context: `BASELINE_E8.md` @
`455b641…` (PR #11).

Rejected alternative candidates considered for this card: safe-knight
mobility (needs an enemy-pawn gate and still inflates KNNvKP Troitzky
draws — the detector precondition here avoids that entire class), bishop
long-diagonal (E7-T2 adjacency), full mobility (cost; scout-deprioritized on
a mailbox board), all rook/pawn/king-safety terms (closed lines / E8 cards).

## 9. Constraints compliance

| constraint | how this card complies |
|---|---|
| zero deps | pure std; array-board square lookups only |
| lean code | ~20-line helper + 2 constants + 1 call-site expression |
| minimal dynamic allocation | **zero** allocation in `evaluate()`; no `attackers_to`, no Vec, no ray walks |
| consistent MAE + strength metrics | canonical panel: static MAE (fast loop) + fixed-depth A/B + search MAE + slow-loop winrate (all outside/after the loop), same buckets as METRICS.md |
| pre-registration | this card is the pre-registration: pin, detector, cohort, slice, bands, decision rules fixed before any build; **single strict admission rule (R2): master approval + fresh-panel amendment BEFORE ANY engine evaluation, including the dev fast loop**, pinning the exact card head SHA and the main-reference SHA `455b641ba2c7c92fc78bc93cbe160f510e603dc6` (deliberately retained as eval-identical; verified 2027-01-01 at main `233dff9…`, zero `src/` changes vs the pin) |
| dead-draw inflation guard | detector precondition audited against explicit constructed FENs (§4 rows 1–11, RC1-corrected: reviewer-tablebase-verified Troitzky draw rows 5–6 with defender pawn beyond the line, KBvKN row 7, win rows 9/11 labeled as win pins) + per-row probe sources recorded (local Syzygy WDL probes rows 1–4/7/8/10/11; reviewer probe rows 5–6, not locally re-probed; enumeration + KQvKR line probe row 9) + FIDE-dead (Art. 5.6) vs theoretical-draw precision + cohort diff==0 test (rows 1–8, 10) + equal-bucket +2% band; detector does NOT explain game 11's Nd5 (acknowledged §3) |
| jobs ≤ 2, one CPU token | fast loop fixed to one **master-issued** CPU token (single machine allocation issued by the master — no self-allocation), `--jobs 2`, no parallel gate farms (§6a) |
| fast loop ≤ 15 min | §6a budget table; strength gates moved to §6b |
| actual fresh-holdout protocol | §6b.3 cites seed 20270101, Algorithm R, per `FRESH_HOLDOUT_PROTOCOL.md` @ `455b641…` (merged PR #27) — no new seed/md5, no new panel; approved exclusions **PENDING V4** (V3 @ PR #26 recorded as superseded-pending: master found V3 missed raw .fen lines/color-reversed forms; V4 SHA/count to be master-published before any sealed eval; the V4 amendment must also update the A7/main docs and `APPROVED_V3_*` env terminology, not only CLI args — RC6) |

---

*Card author: Mistral Vibe (agent). Base `origin/main` @ `eca4137`.
No code, no engine runs, no screens. Publication of this document only.*
