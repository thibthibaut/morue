# E9 card — Knight-outpost bonus (static eval term)

> **STATUS: PROPOSAL / NOT APPROVED / NO CODE**
>
> Docs-only pre-registration card. **No implementation exists. No engine was
> built or run. No screen (static MAE, search MAE, bench, match) was executed
> for this card.** Base: `origin/main` @ `eca4137` (fetched 2027-01-01).
> Any future implementation requires master approval and fresh-holdout panel
> admission **before** any engine evaluation (see §6b.3). FEN legality in §4 was
> checked with the python-chess library (`is_valid()`); that is a library
> validity check, not an engine run or a screen.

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

File: `src/eval.rs` (base `eca4137`, 231-line `BasicEval`).

- Call site: `impl Evaluate for BasicEval::evaluate()` — after the piece loop,
  extend the returned expression
  `score + bishop_pair_bonus(white_bishops, black_bishops)` with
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

Sources: `morue-analysis/ANALYSIS.md` (+ `analysis/`), loss FENs verified
against `analysis/critical_fens.txt`.

- Mechanism note (ANALYSIS.md §3): morue's eval is material + PST + tapered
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

Every FEN below was validated with python-chess `is_valid() = True`
(2027-01-01, library check only). Detector traced per §2. "Term" = the
outpost term's contribution to the eval diff vs the unmodified base.

| # | family | constructed FEN | detector trace | term |
|---|---|---|---|---|
| 1 | KBvK | `7k/8/8/8/8/8/6B1/K7 w - - 0 1` | pieces: K a1, B g2, k h8 — **no knight exists** → no candidate square | 0 |
| 2 | KNvK, knight out of band | `7k/8/8/8/8/8/6N1/K7 w - - 0 1` | Ng2: f=6, r=1; r=1 ∉ {3,4,5} → band fails | 0 |
| 3 | KNvK, knight **in band** | `7k/8/8/8/2N5/8/8/K7 w - - 0 1` | Nc4: f=2, r=3 ∈ band ✓; support squares b3/d3 empty — **no white pawns exist** → supported = FALSE (unchasable would be true — no black pawns — but support gates first) | 0 |
| 4 | KNNvK, both in band | `7k/8/8/8/2N1N3/8/8/K7 w - - 0 1` | Nc4, Ne4: both r=3 ∈ band ✓; no white pawns → unsupported → 0 (cap irrelevant) | 0 |
| 5 | KNNvKP (Troitzky family), White KNN | `7k/8/8/7p/2N1N3/8/8/K7 w - - 0 1` | black pawn h5; Nc4/Ne4 in band, no white pawns → unsupported → 0; black has no knights → 0 both sides | 0 |
| 6 | KNNvKP mirrored, Black KNN | `k7/8/8/2n1n3/8/8/7P/K7 b - - 0 1` | black Nc5/Ne5: r=4 ∈ Black band {2,3,4} (mirror r→7−r) ✓; black support squares b6/d6 empty — **no black pawns** → unsupported → 0; white has no knights → 0 | 0 |
| 7 | KBvKN, knight in band | `7k/8/8/8/2N5/8/6B1/K7 w - - 0 1` | Nc4: r=3 ∈ band ✓; no white pawns → unsupported → 0 | 0 |
| 8 | wrong-bishop KBP v K | `k7/P7/1K6/8/8/8/8/B7 w - - 0 1` | K b6, P a7, B a1; parity check: a1 dark, a8 light ⇒ bishop does **not** control a8 (wrong bishop ✓); **no knights** → 0 | 0 |
| 9 | KR vs 2P boundary | `7k/8/8/8/8/8/pp6/R5K1 w - - 0 1` | no knights → 0. (Boundary is tactically lost, not a material dead draw — E5-c accepted-deviation note; included for cohort completeness.) | 0 |
| 10 | promoted knights | — | the array board stores no promotion history; a promoted knight in KNNvK is indistinguishable from row 4 → same trace | 0 |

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
every FEN in rows 1–10 above.

## 5. Predicted effect (honest)

Small. Full-dev MAE effect likely −0.1…−0.4% (near the ≈0.5 cp standard
error — which is why the **slice** is the primary detector, not full dev).
Outpost-slice target: **−3%+** static MAE vs the main-reference binary
(E8 card pattern). Equal and endgame buckets expected neutral; the term is
MG-weighted by construction (advanced band + support pawn). Strength effect:
small positive or neutral via better knight placement in middlegames; the
fixed-depth A/B (§6) decides. If the slice does not move ≥3%, the card is
falsified cheaply (§7).

## 6. Validation design

### 6a. Fast loop — ≤15 min, jobs ≤ 2, ONE CPU token (single machine)

Interpretation fixed now: one machine (one CPU token), at most **2 worker
jobs** (`--jobs 2`), **no parallel gate farms**. **Strength measurements are
outside this loop** (§6b). Budget:

| step | content | budget |
|---|---|---|
| 1 | Pre-registration: this card, pin, cohort FEN list, slice definition, decision rules — fixed **before any build**; pin values recorded in the log before screening (E8 batch rule) | 2 min (docs) |
| 2 | Implement gene on own branch; `cargo build --release` (~4 s); `cargo test --release` — existing suite plus new tests: mirror symmetry (mirror FEN → negated eval), dead-draw cohort diff == 0 vs main-ref, startpos unchanged (diff == 0), win-preservation pins, oracle suite unchanged | 3 min |
| 3 | Static screen: `python3 tools/static_mae.py --engine target/release/moruesec --tsv <dev tsv> --jobs 2` — full 46,553-position dev, single machine, 2 workers (tool header: ~1–2 min at higher job counts; budgeted conservatively at jobs=2) | 4–6 min |
| 4 | Outpost-slice scoring: `--eval` batch over the pre-listed slice FENs, candidate vs main-ref binary | 1 min |
| 5 | Log writing + buffer | 3 min |
| | **total** | **≤ 15 min** |

Static bands (E5-style, fixed now): full dev within **+0.5%** of the
same-day main-reference build; no canonical bucket regresses **> +2%**;
slice target **−3%+** vs main-ref. Reference values are measured against a
main-reference binary built from the **same** origin/main commit on the same
day (A/B perspective rule), not hardcoded from older commits.

### 6b. Pre-merge gates — OUTSIDE the fast loop (main agent)

1. **Fixed-depth strength A/B**: `tools/fastgate.sh <candidate> <main-ref>
   <depth> <fenfile> [jobs] [games-per-fen]` on `tools/endgame_suite.fen`
   and book exits (`match.py --depth` mode; deterministic). Run later, not
   inside the 15-minute loop; decision threshold fixed at panel admission.
2. **Search guard**: `search_mae_200ms` within the A4 **+2%** band (pookie,
   exclusive window).
3. **Sealed evaluation via the ACTUAL fresh-holdout protocol** — not a new
   seed or md5, not a new panel. Cited from `FRESH_HOLDOUT_PROTOCOL.md`
   **as rebased by PR #27** (branch `fresh-holdout-protocol`, rebased onto
   `origin/main` @ `eca4137`; sampler `tools/sample_fresh_holdout.py`;
   26/26 synthetic tests passed + independent sign-off; NO SCAN RUN).
   PR #27 terminology is operative: manifest terminology is **approved v3**,
   expected SHA/count remain explicit master arguments (no audit values
   hardcoded), and the `production_destination_guard` metadata field is
   documented. Protocol body:
   - **Seed `20270101`** (`rng = random.Random(20270101)`).
   - **Algorithm R**, exactly as pre-registered: reservoir `n = 232000`;
     for each post-initial eligible row with 1-based eligible-stream index
     `i`: `j = rng.randrange(i); if j < n: reservoir[j] = position` —
     exactly one `randrange` call per post-initial eligible row; no calls
     for initial fill, duplicates, exclusions, or unqualified rows;
     reservoir slot order is output order.
   - **Approved exclusions** (applied before the reservoir): public
     `~/data/panel_exclusions.fen` — must verify against the master-supplied
     **approved v3 manifest** (PR #26, branch `panel-exclusions`): **47,020
     keys**, SHA-256
     `da383f5dc4d8397ee8e3f3c14b958b34b955d1530e68b7cfa78692454214b526`
     (true superset of v1: 233 added, `missing_v1 = 0`; master-measured
     aggregate controls `heldout_overlap=0`, `self=47020`, `dev=46553`;
     supersedes the earlier v2 file). The production run still takes these
     as explicit `--exclusions-sha256` / `--exclusions-count` master
     arguments — mismatch or missing value aborts; no audit values are
     hardcoded in the sampler (PR #27 rule) — plus every normalized key in
     old sealed `~/data/sample_heldout.tsv`; `verification_overlap` between
     the output and the union of both key sets must be exactly **0**.
   - Label rules as pre-registered there: primary PV `pvs[0]` only;
     per-entry filter `depth >= 30`, nonempty `pvs`, integer `cp`,
     `|cp| <= 2000` (boundaries accepted); deepest qualifying entry, ties
     keep first; `cp` accepted even when a `mate` key coexists; four-field
     FEN normalization; dedup first-occurrence → exclusions → reservoir.
   - Output: `~/data/fresh_holdout_232k.tsv` (headerless,
     `<four-field-FEN>\t<integer-cp>`) with `.sha256` / `.meta.json`
     sidecars; production run is master-only on pookie.
   - **Admission**: this card is **not** in the fixed candidate set of
     `HELDOUT_PANEL_2027-01-01.md` / amendment A7 ("No other branch, gene,
     or variant is admitted to this panel"). Per that document, a
     candidate-set change **before reveal** requires an explicit amendment;
     per its one-shot rule and A7.4, any eval-changing follow-up **after
     reveal** requires a freshly sampled, pre-registered holdout from
     previously unused data. Precedent: E7b-T1 was assigned to the fresh
     232k holdout by master decision (A7, E7b exclusions). This card
     requests the same treatment: a master amendment admitting
     `e9-outpost-card@<commit-sha>` to the fresh 232k panel **before any
     reveal**, with §7 decision rules attached. No engine evaluation of
     this card may occur before that admission.
4. **Slow loop**: winrate gate vs SF19 (`tools/match.py`, book-exit paired
   starts + endgame suite, referee-side Syzygy adjudication) — outside the
   fast loop, master-scheduled.

## 7. Falsification criteria (pre-registered; single pin — no sweep rule)

Any one ⇒ **REJECT** (or PARK on target miss), for that exact hash:

1. Full dev MAE regresses **> +0.5%** vs the same-day main-reference build.
2. Any canonical bucket regresses **> +2%** (equal / 100–500 / ≥500 / ≥20pc /
   10–19pc / <10pc, per the canonical panel).
3. Outpost-slice MAE improvement **< 3%** vs main-ref (target miss ⇒ PARK).
4. **Any nonzero eval diff on the §4 dead-draw cohort FENs** vs main-ref ⇒
   dead-draw inflation ⇒ REJECT.
5. Mirror-symmetry or startpos-unchanged test failure ⇒ REJECT (bug).
6. Win-preservation pin violated ⇒ REJECT (E5-b lesson).
7. Outside-loop gates: fixed-depth A/B regression beyond the threshold fixed
   at admission, `search_mae_200ms` beyond the +2% A4 band, or any
   sealed-panel guard breach ⇒ REJECT/PARK for that exact hash (one-shot
   rule; no re-gene on the same holdout).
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
penalty (E8-c′) · check extensions / qsearch quiet checks (research-search
§11, excluded). Outposts appear only as *surveyed* in
`experiments/e4/e4-research-eval.md` §1.5 ("Not in the top-8… cheap Low-cost
mg term") and `experiments/icca-scout.md` ("Surveyed in E4 docs (considered)";
"none of these are in your E4 top-8 or E1/E2/E5 experiments") — never
implemented, never carded.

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
| pre-registration | this card is the pre-registration: pin, detector, cohort, slice, bands, decision rules fixed before any build; fresh-holdout admission required before any sealed evaluation |
| dead-draw inflation guard | detector precondition is inert on the whole known dead-draw family (§4 explicit FEN audit) + cohort diff==0 test + equal-bucket +2% band |
| jobs ≤ 2, one CPU token | fast loop fixed to a single machine, `--jobs 2`, no parallel gate farms (§6a) |
| fast loop ≤ 15 min | §6a budget table; strength gates moved to §6b |
| actual fresh-holdout protocol | §6b.3 cites seed 20270101, Algorithm R, approved **v3** exclusions (PR #26 artifact, PR #27 rebased terminology) per `FRESH_HOLDOUT_PROTOCOL.md` — no new seed/md5, no new panel |

---

*Card author: Mistral Vibe (agent). Base `origin/main` @ `eca4137`.
No code, no engine runs, no screens. Publication of this document only.*
