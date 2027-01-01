# Regenerated loss report — post PR #11 merge (corrected accounting + canonical endgame)

**Branch:** `postmerge-report-regen` (from `origin/main` @ `455b641`, the PR #11 merge).
**Method:** pure file processing only — python-chess PGN replay of the 24 historical
games + the fixed `make_report` classifier + `e8_common` canonical definitions
(`tools/regenerate_loss_report.py`). **No engines, no new games, no cargo, no
screens, no dataset scans, no sealed data were run.** All historical files are
preserved as-is; every output lives in the NEW directory `analysis/regenerated/`.

## 1. Corrected match accounting (game_09 = adjudicated, not a draw)

All 24 historical PGNs were re-played move-by-move; termination was re-detected
with `max_plies=160`. **23/23 normally-ended games match their recorded results
exactly** (result string and color-aware morue_result) — no other corrections were
needed. **game_09 is the only ply-cap game**: 160 plies, game NOT over at the cap,
recorded by the old tool as `1/2-1/2`/draw.

| cut | n | old (recorded) | corrected | delta |
|---|---|---|---|---|
| **total** | 24 | **6W-5L-13D** | **6W-5L-12D+1adj** | draw −1, adjudicated +1 |
| suite=book | 12 | 3W-5L-4D | 3W-5L-3D+1adj | draw −1, adjudicated +1 |
| suite=endgame | 12 | 3W-0L-9D | 3W-0L-9D | — |
| sf2500 | 8 | 1W-2L-5D | 1W-2L-5D | — |
| sf1800 | 16 | 5W-3L-8D | 5W-3L-7D+1adj | draw −1, adjudicated +1 |
| book sf2500 | 4 | 0W-2L-2D | 0W-2L-2D | — |
| book sf1800 | 8 | 3W-3L-2D | 3W-3L-1D+1adj | draw −1, adjudicated +1 |
| endgame sf2500 | 4 | 1W-0L-3D | 1W-0L-3D | — |
| endgame sf1800 | 8 | 2W-0L-6D | 2W-0L-6D | — |

**Quantified correction:** the old **6W-5L-13D** (draw rate 54.2%) becomes
**6W-5L-12D + 1 adjudicated** (real-draw rate 50.0%; 4.2pp of the old draw count
was a non-game). All 5 losses remain losses; the loss set used for classification
is unchanged. Full machine-generated table: `analysis/regenerated/match_accounting.md`.

**What game_09 actually was** (replayed final position
`1k6/4b3/7p/7P/1p4B1/1P2p3/5p2/5K2 b - - 15 81`): morue (Black) held a **+200 cp
material balance** in a **canonical endgame** (npm 660) with **opposite-colored
bishops**, halfmove clock 15 (no 50-move claim involved) — an unfinished,
likely-drawish opposite-bishop endgame that simply ran out of plies. It is a
genuine unconverted position, not a scored draw.

## 2. Class-count changes from canonical endgame definitions

The fixed classifier (`make_report.classify` via `e8_common.is_endgame`, npm ≤ 2400
= morue `KING_TAPER_CAP`) was re-run on the historical `analysis/analysis.json`
criticals (staging copies; originals untouched). Old rule was
`pieces <= 8 or (queens == 0 and npm <= 1600)`.

| game | old class | new class | changed | old-rule EG | canonical EG | pieces | npm | queens | static diff |
|---|---|---|---|---|---|---|---|---|---|
| 0 | positional/eval | positional/eval | no | False | False | 26 | 5760 | 2 | 64 |
| 2 | positional/eval | **endgame misunderstanding** | **YES** | False | True | 15 | 2300 | 0 | 16 |
| 4 | eval misjudgment | eval misjudgment | no | False | False | 21 | 4780 | 2 | −571 |
| 6 | positional/eval | positional/eval | no | False | False | 26 | 5760 | 2 | 26 |
| 11 | eval misjudgment | **endgame misunderstanding** | **YES** | False | True | 16 | 2150 | 0 | 124 |

| class | old | new | delta |
|---|---|---|---|
| endgame misunderstanding | 0 | **2** | **+2** |
| eval misjudgment | 2 | 1 | −1 |
| positional/eval (no immediate tactic) | 3 | 2 | −1 |

**Quantified change:** endgame-classed losses go from **0/5 to 2/5** (games 2 and
11, both queenless rook endgames from book exits that the old rule missed because
npm was in (1600, 2400]). Note: `eval_compare`'s phase buckets already used
npm ≤ 2400 historically, so they are unaffected. Full diff:
`analysis/regenerated/class_counts_diff.md`; regenerated table:
`analysis/regenerated/losses_regenerated.md`.

## 3. Corrections log (every correction, old files preserved)

1. **game_09: draw → adjudicated.** Recorded `1/2-1/2`/draw at 160 plies with the
   game undecided; reclassified (accounting only — the PGN and results.json are
   untouched). See `games/README.md` caveat and §1 above.
2. **game 2: class `positional/eval` → `endgame misunderstanding`** (canonical
   endgame rule; npm 2300 ≤ 2400, old rule required npm ≤ 1600 with 15 pieces).
3. **game 11: class `eval misjudgment` → `endgame misunderstanding`** (npm 2150;
   its +124 cp static disagreement is retained as a supporting note).
4. **Verification, no correction needed:** 23/23 normal games' recorded results
   match the replayed final boards exactly (result + color-aware morue_result).
5. **Known historical-field caveat (not corrected, documented):** historical
   `analysis/analysis.json` critical entries still carry the pre-rename key
   `material_lost_immediately` (it measured morue's own captures). The fixed
   classifier computes its own 2-ply exchange metric (`material_lost_in_exchange`),
   so classifications are unaffected; historical files were not rewritten.
6. **Superseded counts:** the match table in `ANALYSIS.md` §1 (6W-5L-13D) predates
   these corrections and includes the game_09 misclassification; this report
   supersedes it. Old files remain unmodified for history.

## 4. Loss-driven heuristic hypotheses (at most three)

> **ALL THREE ARE POST-HOC.** They were derived from historical data after the
> fact (including the corrections above). **Each REQUIRES FRESH PRE-REGISTRATION
> (fresh holdout per `FRESH_HOLDOUT_PROTOCOL.md`) BEFORE any engine evaluation.**
> They are not part of the pre-registered E8 card set and must not be evaluated
> on the existing panels.

### R1 — Queenless rook-endgame eval terms (king + rook activity)
- **Observation:** canonical endgame definitions reclassify 2/5 losses (games 2,
  11) as endgame misunderstandings — both queenless rook endgames. Historical
  phase bucket: endgame mean diff **−61.3 cp** (n=106) vs middlegame **+229.0 cp**
  (n=81), a ~290 cp relative sign flip; worst endgame disagreement
  `4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8 b - - 0 45` (morue +48 vs SF +656, −608 cp).
- **Candidate term (to be pre-registered):** endgame king-activity bonus (the
  replicated `KING_EG` table is nearly flat: 0/5/10 cp) plus rook-activity
  (behind own passer / open file) scaled up in queenless endgames.
- **POST-HOC — REQUIRES FRESH PRE-REGISTRATION before any engine evaluation.**

### R2 — Side-to-move asymmetry in the static eval — **CONFOUNDED** (reviewer caveat added pre-merge)
- **Observation (verified, unchanged):** raw `side_to_move` bucket on the 187 historical
  rows: white-to-move mean diff **+174.1 cp** (n=146) vs black-to-move **−326.0 cp**
  (n=41) — raw swing ~500 cp. Game 4's critical position (white to move) showed −571 cp.
- **⚠️ Confound caveat (PR #33 reviewer, non-blocking but important):** the raw ~500 cp
  swing is **largely phase/material composition, not a pure tempo effect**. Stratifying
  the same historical rows by phase (computed from `analysis/eval_compare.json`):
  - black-to-move rows are **39/41 endgame-phase (mean −355.3 cp)**; only 2 are
    middlegame (+244.5 cp);
  - white-to-move rows split **79 middlegame (+228.6 cp) / 67 endgame (+109.9 cp)**;
  - endgame rows overall average −61.3 cp vs middlegame +229.0 cp, so most of the raw
    side-to-move gap is phase composition.
- **Residual within-endgame gap:** white-to-move endgame +109.9 cp vs black-to-move
  endgame −355.3 cp → **465.2 cp residual within endgame phase**. This residual is
  itself material-confounded: black-to-move endgame rows are 26/39 `white_up`
  (mean −408.5 cp) while white-to-move endgame rows are 42/67 `black_up` (+75.9 cp).
  Within matched phase×material cells the gap persists (endgame `black_up`:
  +75.9 n=42 vs −319.7 n=9; endgame `white_up`: +167.0 n=25 vs −408.5 n=26) but the
  cells are small/unbalanced and there are only **2 black-to-move middlegame rows** —
  so a **pure tempo effect is NOT established** by this data.
- **Design requirement for any fresh pre-registration:** a **matched, color-reversed,
  phase/material-stratified design** — the same positions with colors reversed (side to
  move flipped) so composition is held fixed, stratified by phase and material bucket
  with balanced cell sizes — before attributing any residual to tempo. Raw
  side-to-move bucket comparisons on loss-derived samples are not sufficient.
- **Candidate term (to be pre-registered; lower confidence until the matched design
  runs):** verify PST mirror symmetry (`sq ^ 56` indexing) for a sign/asymmetry bug
  and add/calibrate an explicit tempo term.
- **POST-HOC — REQUIRES FRESH PRE-REGISTRATION (matched/color-reversed,
  phase/material-stratified) before any engine evaluation.**

### R3 — Opposite-colored-bishop endgame eval + conversion (game_09)
- **Observation:** the corrected adjudicated game: morue held +200 cp in an
  opposite-colored-bishop canonical endgame (npm 660) and failed to convert
  within 160 plies at 150 ms/move vs SF1800 (halfmove clock 15 — not a 50-move
  artifact). Old H5 covered bishop-PAIR coloring; this is about
  opposite-colored-bishop ENDGAME drawishness and conversion technique.
- **Candidate term (to be pre-registered):** drawish-tendency scaling for
  opposite-colored bishops with pawns on both sides (eval leans toward draw,
  changing keep-playing vs simplify decisions), plus a conversion heuristic
  (passed-pawn creation on the wing where the king can support it).
- **Caveats (kept explicit):** **n=1** single game; opponent **SF1800 only**
  (no SF2500 data point); **ply-cap artifact** — an unfinished game, not a
  scored result, so it carries no win/loss signal; **opposite-colored-bishop
  (OCB)** structure is intrinsically drawish, so "failure to convert" may
  reflect correct defense rather than an eval error.
- **POST-HOC — REQUIRES FRESH PRE-REGISTRATION before any engine evaluation.**

## 5. Exact reproducible commands

From the repo root at `origin/main` @ `455b641` (or later, post PR #11 merge):

```bash
# 1. Regenerate all data artifacts from historical files only (read-only inputs;
#    outputs go ONLY to analysis/regenerated/). No engine binaries are invoked.
uv run --with python-chess tools/regenerate_loss_report.py \
    --games games --analysis analysis --out analysis/regenerated --max-plies 160

# 2. Synthetic regression tests (stub/synthetic data only, no engines):
uv run --with python-chess --with pytest pytest tools/tests/ -v
#    -> 40 passed (34 tooling-hardening + 6 regeneration)

# 3. R2 confound stratification check (reads the historical eval_compare.json
#    rows only; reproduces the reviewer's phase/material decomposition):
python3 - <<'PY'
import json
from collections import defaultdict
rows = json.load(open('analysis/eval_compare.json'))['rows']
g = defaultdict(list)
for r in rows:
    f = r['features']
    g[(f['side_to_move'], f['phase'])].append(r['diff_cp'])
for k in sorted(g):
    v = g[k]
    print(k, 'n=%d' % len(v), 'mean=%.1f' % (sum(v)/len(v)))
# expected: ('black','endgame') n=39 mean=-355.3; ('black','middlegame') n=2
# mean=+244.5; ('white','endgame') n=67 mean=+109.9; ('white','middlegame') n=79
# mean=+228.6  -> residual within-endgame gap = 109.9 - (-355.3) = 465.2 cp
PY
```

Inputs (read-only): `games/results.json`, `games/*.pgn`, `analysis/analysis.json`,
`analysis/analysis_classified.json`. Outputs (new dir only):
`analysis/regenerated/{corrected_results.json, match_accounting.md,
losses_regenerated.md, analysis_classified_regenerated.json, class_counts_diff.md,
summary.json}`. The script stages copies in a temp dir before invoking the fixed
`make_report`, so historical files are never written. `summary.json` contains every
number quoted above (`engines_run: false`, `inputs_modified: false`).

## 6. Artifact index

- `tools/regenerate_loss_report.py` — the regeneration tool (file processing only)
- `tools/tests/test_regenerate_report.py` — 6 synthetic regression tests
- `analysis/regenerated/summary.json` — all numbers (accounting, cuts, corrections,
  class diffs, game_09 final-position facts)
- `analysis/regenerated/match_accounting.md` — old vs corrected accounting, all cuts
- `analysis/regenerated/class_counts_diff.md` — per-game class diff + count tables
- `analysis/regenerated/losses_regenerated.md` — fixed-make_report loss table
- `analysis/regenerated/corrected_results.json` — per-game recorded/actual/corrected audit
- `analysis/regenerated/analysis_classified_regenerated.json` — regenerated classifications
