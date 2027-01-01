# E6-a Label Convention & Simplicity Ablation Protocol

**Branch:** `e6-a` · **Worktree:** `/Users/thibaut/ws/morue-e6a` · **Base:** main @ 4973875
**Status:** PRE-REGISTERED — written 2027-01-01 **before any ablation measurement**.
**Execution state:** documentation-only under the master CPU throttle. **No engine
execution has occurred for this ablation** (no variant builds, no batch evals, no
fastgate). The sealed heldout has **never been opened, read, copied or listed in
content** by this agent. Execution of §4/§7 requires an explicit CPU token for this
worktree from the master **and** master panel approval; when resumed, `jobs <= 2`.
Per amendment A6 (main @ 7c895da) the sealed heldout is primary for the accept/reject
screen — that screen is the main agent's on pookie; everything here is local dev
evidence only. This protocol mirrors and extends the label pre-declaration in
`E6-LOG.md` §9; if the two ever disagree, §9 of the log (written first) wins.

---

## 1. Label convention (pre-declared, fixed before any measurement)

- **Dataset identity:** `/tmp/sample_dev.tsv`, 46,553 rows, md5
  `c69bf2733da4ad8d5a10c79da6a4b978` (re-verified 2027-01-01 before writing this
  protocol). Format `FEN(4-field)<TAB>label`. This is the canonical full dev set
  (same file and md5 E6-c's log records). The ablation script re-checks the md5
  before measuring and aborts on mismatch.
- **Label semantics:** integer centipawns, White-perspective, lichess cloud-eval
  (canonical panel convention per METRICS.md). Used **as-is**: no clipping,
  rescaling or re-bucketing. Observed dev label range −1848..+1953; 139 positions
  with |label|≥1000, none ≥5000 — labels are modest cp, **not** mate-scale.
- **Buckets** (fixed): FULL (n=46,553); equal |label|<100 (n=38,921); endgame
  <10 pieces (n=11,844; piece count = alphabetic chars in the FEN board field,
  static_mae.py convention); decisive |label|≥300 (n=4,327); **KPK-subset** =
  exactly KPK material — one `K`, one `k`, exactly one pawn (`P` or `p`), nothing
  else, either turn (n=67).
- **Degeneracy declaration (measured on dev before the ablation):** all 67 dev KPK
  positions are bitbase **draws** and all 67 labels are **0**. The dev KPK-subset
  MAE therefore cannot distinguish perfect knowledge from "always score 0 on KPK";
  it is reported but **flagged degenerate and is not a pass/fail gate**. KPK
  knowledge evidence rests on the exhaustive WDL verifications (E6-LOG.md §4), not
  on dev MAE. The 67 are contained in the endgame bucket's 11,844.
- **Metric definitions (fixed):**
  - MAE = mean |eval − label| per bucket; eval from the engine's `--eval` batch
    mode (White-perspective, turn-independent), one score per line, 4-field FENs.
  - Sign flip vs BASELINE = `(mine>0) != (ref>0)` with both nonzero (E6-c
    convention); changes where exactly one side is zero are counted separately as
    "zero-involving".
  - Fire count = dev positions where the component returns a knowledge value on
    the FEN's own turn via the batch CLI probe (`--kpk` / `--kpk-heur` field 0 in
    {win,draw,loss}); `unknown` (legal, no rule fired), `illegal`, `not-kpk`
    counted separately. Heuristic rule histogram from field 2 (R1–R4).
  - Eval change vs BASELINE = positions where variant `--eval` cp differs from
    BASELINE `--eval` cp, by bucket.

## 2. Ablation variants (declared before measurement)

All variants share the identical eval pipeline (dual-STM probe, White-perspective
averaging, gene application); only the **knowledge source** and **gene** differ —
this isolates exactly what the bitbase table buys over the rule heuristic.

| Variant | `KPK_SOURCE` (src/eval.rs:175) | `KPK_GENE` (src/eval.rs:96) | Binary (built on CPU token) |
|---|---|---|---|
| BASELINE | — (no KPK layer) | — | `/Users/thibaut/ws/morue-main-ref/moruesec` (pinned reference, main @ 4973875) |
| BITBASE-BLEND300 | `Bitbase` | `Blend { cap: 300 }` | `target/ablation/moruesec-bitbase-blend300` (= live tree state) |
| BITBASE-OVERRIDE | `Bitbase` | `Override` | `target/ablation/moruesec-bitbase-override` |
| HEURISTIC-BLEND300 | `Heuristic` | `Blend { cap: 300 }` | `target/ablation/moruesec-heur-blend300` |
| HEURISTIC-OVERRIDE | `Heuristic` | `Override` | `target/ablation/moruesec-heur-override` |

`KPK_WIN_CP = 20_000` in all variants. Build recipe: flip the two consts with
`sed`, `grep` to confirm the flip, `cargo build --release`, copy the binary to
`target/ablation/` (gitignored), revert the consts, rebuild, and confirm
`git diff` shows only the intended live state (Blend{300} + Bitbase). Record
sha256 of every variant binary in the report. Pre-flight: confirm the BASELINE
binary supports `--eval` batch mode (one FEN) before the run; if not, rebuild the
reference from main @ 4973875 and record the new path.

## 3. Simplicity ledger — exact line counts (measured 2027-01-01, read-only)

The binding README philosophy on main: *"If a change needs hundreds of lines of
machinery, it must justify itself with measured strength evidence"*; simplicity is
a merge criterion. Hence this ledger. All counts verifiable by line range.

**`src/kpk.rs` — 852 lines total:**

| Section | Lines | Count | Shared with heuristic? |
|---|---|---|---|
| Module header docs | 1–35 | 35 | yes (docs) |
| Cell consts + `Wdl` enum | 36–55 | 20 | enum yes (11) |
| `index` / `decode` | 56–81 | 26 | no |
| Geometry (`file_of`, `rank_of`, `chebyshev`, `pawn_attacks`) | 82–105 | 24 | **yes** |
| `for_each_neighbor` | 106–134 | 29 | no |
| `is_legal` | 135–152 | 18 | **yes** |
| `in_check` | 153–178 | 26 | no |
| `piece_attacks` | 179–213 | 35 | no |
| `promoted_value` (promotion terminals) | 214–267 | 54 | no |
| `for_each_successor` | 268–323 | 56 | no |
| `for_each_predecessor` | 324–390 | 67 | no |
| Table infra (`KpkTable`, `OnceLock`, `table`, `build_time`, `memory_bytes`) | 391–421 | 31 | no |
| `build` (retrograde fixpoint) | 422–545 | 124 | no |
| `mirror_args` | 546–562 | 17 | **yes** |
| `is_legal_position` | 563–576 | 14 | **yes** |
| `probe` | 577–592 | 16 | no (bitbase entry point) |
| divider/blank | 593–594 | 2 | — |
| **Core subtotal** | **1–594** | **594** | shared ≈ 84 + 35 docs |
| **Heuristic section** (dividers 3, rule docs 597–620 = 24, `heuristic_wdl_rule` 621–664 = 44 of which **≈38 lines of R1–R4 rule logic**, wrapper 665–667 = 3, blanks 2) | 595–669 | **75** | heuristic-only |
| **Exhaustive verifier** (`FixpointStats`, `cell_wdl`, `verify_fixpoint`; dev-only, behind `--kpk-verify`) | 670–852 | **183** | dev-only |

**`src/eval.rs` — 231 → 404 (+173 net):** KPK integration section lines 63–216
(≈154 lines): gene enum + WHY-docs + `KPK_GENE`/`KPK_WIN_CP` (≈52), `kpk_material`
gate (≈36), `white_perspective_cp` (≈10), `KpkSource` enum + docs + `KPK_SOURCE`
(≈15), `kpk_knowledge_cp` dual-STM averaging + docs (≈40). **Shared pipeline** —
the bitbase-vs-heuristic difference inside eval.rs is exactly one match arm each
(lines 201–202).

**`src/main.rs` — 2763 → 3343 (+580 net):** CLI dispatch + batch modes +
verify printer (≈110 lines: 134–142, 227–330) + 9 KPK tests (≈390 lines:
1574–1960) + updates to 5 existing tests (≈80). Dev/verification tooling, not
eval-path machinery.

**The comparison the panel asked for:** the full bitbase adds **≈473 lines of
engine machinery** (594 core − 84 shared helpers − 35 header docs − 2 divider)
over the **≈38-line heuristic rule logic** (75 lines with docs/dividers), plus a
**183-line dev-only exhaustive verifier**. Both variants share the ≈154-line eval
pipeline and ≈84 lines of geometry/legality helpers. Reconciliation with the task
brief's "~1,020-line core vs ~40-line heuristic": 473 + 183 + 154 + ≈110 CLI +
≈100 tests ≈ 1,020 vs ≈38–40. **Resource cost of the core (phase-1 measured,
E6-LOG.md §5.1; re-confirm post-refactor on token):** table 393,216 cells × 1 byte
= **384 KiB**, build **≈11–12 ms** lazy on first probe (`OnceLock`), std-only.

## 4. Measurement protocol (to execute ONLY on CPU token + panel approval, jobs ≤ 2)

Implemented in `tools/e6a_ablation.py` (written with this protocol, **not yet
executed or tested** — it encodes the metric definitions above so the metric code
itself is pre-registered). Steps:

1. **Post-refactor exhaustive re-verification (Gate 0)** — must reproduce phase-1
   results exactly after the §3 refactor (mirror_args/is_legal_position/CLI
   unknown-vs-illegal fix): `cargo test --release` (expect 148+4 pass, 6 ignored),
   `cargo clippy --release --all-targets` (0 warnings), `moruesec --kpk-verify`
   (fixpoint self-consistency 100% over all 331,352 legal cells), Syzygy KPvK
   check (`tools/kpk_syzygy_check.py`, 100% over all 662,704), own retro oracle
   (`tools/kpk_retro_oracle.py`, 100% over all 662,704), bulk eval-integration
   check (`tools/e6a_bulk_check.py` under the live gene), legality cross-check
   (`tools/e6a_legality_check.py`, 5000/5000).
2. **Static MAE by bucket** — batch `--eval` all 46,553 dev FENs through each of
   the 5 variants; MAE per bucket (§1) + delta vs BASELINE in absolute cp and
   relative %.
3. **Fire counts + rule histogram** — `--kpk` and `--kpk-heur` over all dev FENs
   (single binary suffices; both modes are const-independent); fire/unknown/
   illegal/not-kpk counts; R1–R4 histogram on the 67 dev KPK positions and on the
   exhaustive space (step 5).
4. **Eval changes & sign flips vs BASELINE** by bucket, per variant (definitions
   in §1).
5. **Exhaustive heuristic-vs-bitbase WDL agreement** — enumerate all 499,968 board
   combos (wk, bk, wp, pawn color) × both turns = 999,936 FEN lines through
   `--kpk` and `--kpk-heur`; over the 662,704 legal (position, turn) pairs build
   the WDL confusion matrix; report **coverage** (rule fired / legal),
   **precision** (WDL agreement / fired), per-rule precision (R1–R4), and
   legality-classification agreement. Emit the fastgate FEN file (below).
6. **Fastgate FEN file** (pre-declared composition, seed 42): up to 40
   disagreement positions (both fired, WDL differs) + up to 20 coverage-gap
   positions (heuristic `unknown`, bitbase win/loss) + up to 10 agreement
   controls (both fired, same WDL, bitbase decisive); FEN emitted with the cell's
   own side to move; if a category has fewer, take all.
7. **Fixed-depth fastgate** (deterministic; `tools/fastgate.sh` from this
   worktree, which hardcodes `--max-plies 250`; main's newer copy adds a
   `MAX_PLIES` env override — record which was used):
   - `tools/fastgate.sh <bitbase-blend300> <heur-blend300> 6 <kpk-ablation.fen> 2 2`
   - `tools/fastgate.sh <bitbase-blend300> <baseline-ref> 6 <kpk-ablation.fen> 2 2`
   - same pair at Override gene if time permits. Depth 6, jobs 2, games-per-fen 2.
   Note: `tools/endgame_suite.fen` contains **0 KPK positions** (checked phase 1) —
   the KPK-specific file from step 6 is required.
8. **Oracles re-run** (guard): UCI sleep-pattern oracles (`tools/e6a_uci_oracle.py`,
   KRK win + stalemate draw) under the live gene; self-play vs greedy
   (`tools/match.py`) on `tools/e6a_kpk_fens.txt` if time permits.
9. **Generation time + memory re-confirm**: `--kpk-verify` stats (build ms,
   384 KiB) post-refactor.

## 5. Accept/reject rules (pre-declared numeric thresholds — fixed now, before any measurement)

- **Gate 0 — Correctness (hard).** All step-1 checks reproduce phase-1 results
  exactly (100% agreement on every exhaustive oracle; 148+4 tests pass;
  clippy 0 warnings). **Any failure → REJECT / fix first; no screen.**
- **Gate 1 — Target (primary).** Endgame-bucket (<10 pieces, n=11,844) static MAE
  vs BASELINE improves by **> 0.5% relative** (pre-declared reading of
  "improvement beyond band", matching E6-b's band language in BASELINE_E6.md);
  absolute cp delta reported alongside. FULL dev must not regress **> +0.5%**
  relative; **no bucket may regress > +2%** relative (E5/E6 bands).
- **Gate 2 — KPK-subset.** Reported, **flagged degenerate** (§1); not a gate.
- **Gate 3 — Simplicity (the core must justify its ≈473 lines).** Measured
  exhaustively over all 662,704 legal KPK (position, turn) pairs, like-with-like
  on the live gene (HEURISTIC-BLEND300 vs BITBASE-BLEND300; Override pair
  reported too). The heuristic is a **faithful substitute** — and the core then
  fails to justify its line count — only if **ALL FOUR** hold:
  1. precision ≥ **99.0%** (WDL agreement where a rule fires);
  2. coverage ≥ **95%** of legal pairs;
  3. endgame-bucket MAE(HEURISTIC) ≤ endgame-bucket MAE(BITBASE);
  4. fastgate depth 6 on the §4.6 FEN file: HEURISTIC scores **≥ 50%** vs BITBASE.
  If any one fails → the heuristic is not a faithful substitute and the core is
  justified on knowledge grounds (subject to Gates 0/1/4).
- **Gate 4 — Strength guard.** Fastgate depth 6 on the §4.6 FEN file: BITBASE vs
  BASELINE **≥ 50%** (no fixed-depth strength regression on KPK positions); UCI
  sleep-pattern oracles unchanged; self-play vs greedy no losses.

**Recommendation logic (pre-declared):**

| Gates | Recommendation |
|---|---|
| 0 pass, 1 pass, 4 pass, 3 fails (heuristic unfaithful) | **ACCEPT — KEEP full bitbase.** Live gene = whichever of Blend300/Override has lower endgame MAE without guard regression; tie-break pre-declared: prefer Blend300 unless Override wins endgame MAE by > 1% relative. |
| 0 pass, 1 pass, 3 all-four hold | **REJECT the core on simplicity** (README philosophy). Keep the heuristic variant only if it independently passes Gate 1; else revert the KPK layer entirely. |
| 0 pass, 1 fails for both bitbase and heuristic variants | **REJECT both** — negative result reported honestly; exhaustive correctness alone does not justify merge per the binding README philosophy. |
| 0 fails | **REJECT / fix first**, no screen. |
| Any configuration not matching a row | Panel decides; this table is the pre-declared default, not a post-hoc rationalization. |

The final screen (sealed heldout, pookie) remains the main agent's per amendment
A6; this protocol's output is the local dev evidence + recommendation attached to
the PR.

## 6. Results

**EMPTY as of 2027-01-01 — no ablation measurement has been executed** (CPU
throttle; awaiting CPU token + panel approval). This section will be filled by
`tools/e6a_ablation.py` output + fastgate logs, and mirrored into `E6-LOG.md` §10.
Any deviation from §4/§5 during execution must be recorded here explicitly.
