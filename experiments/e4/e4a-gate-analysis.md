# E4-a follow-up — gate-worthiness analysis (PVS vs scarce pookie movetime gate)

- Worktree: `/Users/thibaut/ws/morue-e4a` (branch `e4-a`). Candidate = the uncommitted PVS V2 diff
  (`src/search.rs` +32/−1, see `E4-LOG.md`). Reference = `/Users/thibaut/ws/morue-main-ref/moruesec`.
- Constraints honored: LOCAL ONLY (no pookie, no ssh), no commit/push/merge (standing rules;
  the "push a log/PR" request is delivered as this log + a PR-ready summary in the final message,
  which the main agent can push — see §Constraints). Nothing outside this worktree modified.
- A/B convention throughout: **A = candidate (PVS V2), B = reference (main)**.

## §0 PRE-REGISTRATION (written 2027-01-01T11:16Z, BEFORE any new measurement in this task)

### Given context (received with the task, NOT my measurements)

- Pookie MAE@200ms screen (2000 dev positions, reset-per-position, main agent's clean window):
  **A 101.9 / rho 0.451 / sign 0.868 vs B 101.2 / 0.450 / 0.861** → ΔMAE +0.69% (within A4's +2%),
  Δrho +0.001 (within A4's −0.01) → **A4 neutral band: PASS, no positive strength signal**.
  A4 (BASELINE_E4.md Amendment): screen SE ≈ 2–3cp; "no regression" = MAE within +2% and Spearman
  within −0.01; "the decisive strength criterion remains the @200ms slow-loop gate (rule e)".
- Precedent (EXPERIMENTS.md): E3-a LMR screen 101.0/0.449 (neutral) → gate chain; E3-b aspiration
  102.2/0.446 (+1.0% MAE, neutral) → gate chain; E3-c corrhist missed its pre-registered target →
  REVERT without gate. Local fixed-depth bench (previous session, `E4-LOG.md`): A −14.4% nodes @d8,
  byte-identical scores/bestmoves on 27 identity cells.
- Pookie exclusive windows are **scarce**; several E4 candidates compete for them
  (e4b history −42.9% nodes @d8, e4c SEE −54.4% nodes @d8 per their logs).

### Hypothesis under test

**H:** "E4-a PVS (V2) merits spending one scarce pookie @200ms movetime gate (exclusive window)
as a standalone candidate."

### Falsification thresholds (fixed NOW, before looking at any new result)

Any one of F1–F3 firing **falsifies H** → recommendation NO-GATE (standalone):

- **F1 (integrity):** any draw/mate oracle divergence (score or bestmove) between A and B at
  d6–d8 on the oracle FEN set (M4), OR bestmove divergence on >10% of the per-depth (1..8) suite
  cells (M3). Rationale: an integrity failure means the candidate is not the exactness-preserving
  PVS that was verified; no gate until fixed.
- **F2 (equal-depth strength):** in the fixed-depth head-to-head match (M5: A vs B, same depth per
  move, book-exit + endgame starts, ≥16 games, colors alternated, TT warm within a game as in real
  play), A's score must not fall below the symmetric band: falsifier if **P_A ≤ N/2 − 1.5 points**
  (win=1, draw=½). Rationale: at equal fixed depth a exactness-preserving candidate should be
  move-identical to B (symmetric 50%); a net loss ≥1.5 points indicates a real equal-depth
  regression. (Judgment threshold, pre-registered as such.)
- **F3 (effect size / ply-equivalent):** the median per-position **ply-equivalent** of A's d8 node
  savings on the book-exit + endgame suite (M2: interpolate B's nodes(depth) curve to find the
  depth d′ with nodes_B(d′) = nodes_A(d8); ply-eq = 8 − d′) must be **≥ 0.30 ply**. Below that,
  the expected @200ms strength delta is smaller than the screen's own SE (2–3cp), so a scarce gate
  cannot resolve it — the window is better spent on a larger-effect candidate. (Judgment
  threshold, pre-registered as such.)

**F4 (screen, given context, recorded for completeness):** screen MAE regression beyond A4's +2%
would falsify H. Observed +0.69% → F4 does not fire.

### Decision rule (fixed NOW)

- Any of F1–F3 fires → **NO-GATE** (H falsified); state what to do instead.
- No falsifier fires AND at least one positive signal — **(a)** median ply-equivalent ≥ 0.50, or
  **(b)** M5 head-to-head P_A ≥ N/2 + 1.5 with ≥1 decisive game won by A — → **GATE** (H supported).
- No falsifier AND no positive signal → **NO-GATE (defer)**: neutral evidence; recommend spending
  the scarce window on a larger-effect candidate (e.g., an e4a+e4b+e4c combination) and re-evaluating
  PVS there. PVS remains a merge candidate on its fixed-depth merits.

### Measurement plan (all local, all fixed-depth = contention-immune; no movetime numbers used for
decisions)

- **M1** fixed-depth A/B table: nodes/score/bestmove, A vs B, d6/d7/d8 on the book-exit suite and
  the endgame suite (endgames also d10/d12 where cheap). Suite FENs constructed and verified with
  python-chess, saved under `e4a-raw/suites/` (constructed suite — not pre-registered, labeled as such).
- **M2** node/depth curves: nodes at d4..d10 (book exits capped at d9 for time) for A and B per
  suite position → per-position ply-equivalent of the d8 savings + suite median (feeds F3).
- **M3** PV/move-ordering behavior: fresh search (ucinewgame) at every depth 1..8 per suite
  position, A vs B → bestmove+score identity per depth cell (feeds F1). Root move ordering is
  structurally untouched by the diff (no ordering code changed); bestmove@d1 identity on all
  positions is the empirical check.
- **M4** draw/mate oracles: A vs B identity at d6–d8 on the oracle FEN set (stalemate, KRK mate,
  back-rank mate-in-1, KRK mate-in-2, K-vs-K insufficient material, 50-move-rule draw, repetition
  draw, deep mate) + `cargo test --release` re-run on the final binary (feeds F1).
- **M5** fixed-depth head-to-head self-play (the new strength result): A vs B, `go depth D` per
  move (D=5 book exits, D=6 endgames), TT warm within a game (no ucinewgame between moves; fresh
  process per game), python-chess referee, colors alternated per start FEN, adjudication =
  mate/stalemate/insufficient/75-move/fivefold/ply-cap-200 (feeds F2). Deterministic: fixed-depth
  search is contention-immune, so game outcomes are reproducible.

### Constraints

- No pookie, no ssh, no merge, no commit/push (standing rules). The requested "push a log/PR" is
  delivered as this log plus a PR-ready summary in the final message for the main agent to push.
- movetime/nps numbers are noisy under sibling contention: not used for any decision (metric
  hygiene per BASELINE_E4).

---

## §1 RESULTS (appended after running M1–M5; pre-registration above is unchanged)

### Throttle event (logged honestly)

Mid-run, the orchestrator declared a CPU emergency (load 67 on 8 cores, too many parallel agent
gates) and ordered all local engine jobs stopped. **All of this session's engine processes were
stopped and verified gone** (runtime process list empty; `ps` shows no `morue-e4a` binary, no
`ab_driver`/`h2h_driver`/cargo of this session; the ~60 remaining moruesec/match.py/fastgate
processes belong to the master's and sibling agents' jobs — e.g. the master's `fastgate.sh`
screens for e7/e6-c/e6-b2 — and were left untouched). No pookie use, no replacements started.
Consequence: the **book-suite A/B cells (M1/M2/M3 for the 6 constructed book exits) are pending**
a CPU token; everything else completed. The pre-registered decision is shown below to be
**robust to the pending cells** (F3 bound proof), so the recommendation is final; the pending
cells only complete the M1/M3 tables.

### M4 — draw/mate oracles (COMPLETE)

A vs B, fresh search per cell, d6/d7/d8, 10 oracle FENs (stalemate, KRK mate-in-3, back-rank
mate-in-1, KRK mate-in-2, deep mate-in-3, K-vs-K, KB-vs-K, 50-move-rule ×2, repetition-in-search):
**30/30 cells identical in score AND bestmove** (mates: mate1 a1a8 / mate2 c5b6 / mate3 e2f3 /
mate3 b5b6; draws: cp0 with identical bestmoves; several cells even node-identical, e.g. mate-in-1
34=34 nodes, K-vs-K 21/24/27=21/24/27). `cargo test --release` on the final binary: **139+4 pass**
(all mate-in-N, stalemate, perft, draw oracles green). Raw: `e4a-raw/suites/ab_oracles.tsv`.

### M1 — fixed-depth A/B table (endgame suite COMPLETE; book suite partial)

Endgame suite, d6/d7/d8 (A nodes / B nodes / delta / identity), raw `e4a-raw/suites/ab_endgame.tsv`:

| position | d6 Δ | d7 Δ | d8 Δ | d8 score A/B | d8 bm A/B | ident |
|---|---|---|---|---|---|---|
| kb_vs_kp | −1.1% | −0.8% | −4.5% | cp464/cp**463** | e2e4/e2e4 | **1cp drift** |
| kn_vs_kp | +0.3% | −8.3% | −6.1% | cp457/cp457 | c1d3/c1d3 | OK |
| kpk | +4.0% | +2.4% | +1.7% | cp897/cp897 | c2c4/c2c4 | OK |
| kq_vs_kq | +3.6% | +2.1% | +0.8% | cp916/cp916 | d1e2/d1e2 | OK |
| kr_vs_kr | +3.5% | −19.1% | −14.7% | cp0/cp0 | a1f1/a1f1 | OK |
| krk_bench | +4.9% | +4.9% | +4.9% | mate3/mate3 | e2f3/e2f3 | OK (early stop d5) |
| pawn_bench | −4.2% | −7.8% | −10.3% | cp95/cp95 | e2e3/e2e3 | OK |
| pawn_race | +0.5% | −5.1% | −7.6% | cp891/cp891 | a2a4/a2a4 | OK |
| stalemate_fen | −3.0% | −3.1% | −3.2% | cp0/cp0 | e6f7/e6f7 | OK |

Book-suite rows available so far (from the previous session's bench files, same final binaries;
the 6 constructed book exits are pending the CPU token): bookexit1 d8 −13.3% (cp20/cp20, d4b3
d4b3, OK), bookexit2 d8 −23.6% (cp-10/cp-10, b1c3/b1c3, OK); d6/d7 also identical
(`e4a-raw/ref-bench-d678.txt`, `v2-bench-d678.txt`).

Node deltas are mixed in endgames (kr_vs_kr −14.7% @d8 but kq_vs_kq +0.8% @d8 and **+84% @d9** —
scout/re-search overhead in high-branching queen endgames) and strongly positive in middlegame
book exits (−13%..−24% @d8).

### M2 — node/depth curves and ply-equivalents (feeds F3)

Ply-equivalent of A's d8 node savings (log-interpolation on B's nodes(depth) curve; mate
early-stops excluded as undefined). Script: `e4a-raw/plyeq_analysis.py` (existing files only).

| group | n | median ply-eq @d8 | range |
|---|---|---|---|
| bench suite (prev. session: startpos, kiwipete, bookexit1/2, tactical, pawn_endgame) | 6 | **+0.220** | +0.06..+0.56 |
| endgame suite (today) | 8 | **+0.131** | −0.04..+0.62 |
| oracle set (today) | 6 | +0.037 | 0.00..+0.56 |
| **combined, all measured** | 20 | **+0.146** | −0.04..+0.62 |

Per-position highlights: startpos +0.56, oracle_repetition (startpos-like) +0.56, kr_vs_kr +0.62,
pawn_bench +0.31, bookexit2 +0.25, tactical +0.20, kiwipete +0.11, bookexit1 +0.06 (its d7→d8
curve is a ~10x cliff, so even −13% nodes buys little depth), kq_vs_kq −0.01, kpk −0.04.

**F3 bound proof (decision robustness):** the pre-registered F3 population is book-exit (8) +
endgame (9, krk early-stop excluded) = 16 values; 10 are measured, 6 constructed book exits
pending. Of the measured, **8 are < 0.30** (−0.038, −0.006, +0.062, +0.074, +0.078, +0.184,
+0.194, +0.245) and only 2 are ≥ 0.30 (+0.308, +0.620). In the sorted 16, the 8th value is
therefore ≤ 0.245 and the 9th ≤ 0.308, so **median ≤ (0.245+0.308)/2 = 0.2765 < 0.30 no matter
what the 6 pending cells show** (including krk as a 17th value only lowers it further). Measured
book+endgame median on the 10 available values: **0.131**.

### M3 — PV / move-ordering behavior (endgame+oracle cells COMPLETE; book pending)

Fresh search per (position, depth) cell, depths 1..10 endgame / 6..8 oracles, A vs B:
**117/120 cells identical** (score+bestmove+depth_reached). Divergences: exactly **3, all
score-only 1cp drifts with identical bestmoves** — kb_vs_kp d8 (cp464 vs cp463), kb_vs_kp d10
(cp466 vs cp465), kn_vs_kp d10 (cp462 vs cp461). **Bestmove divergence: 0 cells (0%)** — the
PV's first move is identical at every measured depth on every measured position, and root move
ordering is structurally untouched by the diff (no ordering code changed; bestmove@d1 identical
everywhere). The 1cp drifts are TT-bound ordering effects (identity is empirical, not
algorithmic — as flagged in `E4-LOG.md`); they are outside the oracle set and not bestmove
changes. Book-suite per-depth cells pending the CPU token.

### M5 — fixed-depth head-to-head self-play (COMPLETE; the new strength result)

A vs B, `go depth D` per move (book exits D=5, endgames D=6), TT warm within a game, fresh
process per game, colors swapped per start FEN, python-chess referee, ply cap 200. Deterministic
(fixed depth ⇒ contention-immune). Raw: `e4a-raw/suites/h2h_*.tsv(.mirror)`.

- Book exits (16 games): **P_A = 8.0/16 = 50.0%**. 7/8 starts **mirror-identical** (same move
  list both color assignments — perfect in-game identity at equal depth); 1 diverged (bookexit1,
  ply 81, draw both ways). Decisive mirror games were symmetric (kid: white mates in 114 both
  ways; english: white mates in 71 both ways).
- Endgames (18 games): **P_A = 9.5/18 = 52.8%**. 5/9 mirror-identical; 4 diverged via warm-TT
  effects (pawn_bench ply 3: A won as white, drew as black = +0.5 vs symmetric; kpk/kq_vs_kq/
  kb_vs_kp: draws both ways).
- **Combined: N=34, P_A = 17.5 = 51.5%.** Pre-registered neutral band [N/2−1.5, N/2+1.5] =
  [15.5, 18.5] → inside the band: **no falsifier, no positive signal**. 12/17 starts
  move-identical; the 5 divergent starts net +0.5 for A.

### Threshold evaluation (pre-registered §0, unchanged)

- **F1 (integrity): does not fire** on measured data — oracle set 30/30 identical; bestmove
  divergence 0% of measured per-depth cells. Caveat reported: 3 score-only 1cp drifts
  (endgame suite, d8/d10) — outside the oracle set, bestmove-identical. Book per-depth cells
  pending; any divergence there would only add a second firing falsifier.
- **F2 (equal-depth strength): does not fire** — P_A = 17.5/34 = 51.5% > 15.5. No positive
  signal either (needs ≥ 18.5 with a decisive A win).
- **F3 (effect size): FIRES.** Measured book+endgame median ply-eq = 0.131 < 0.30, and the bound
  proof above shows the pre-registered median **cannot reach 0.30 even with the 6 pending book
  cells** (≤ 0.2765). The d8 node savings (−14.4% suite aggregate) translate to only ~0.15 ply
  median — below the screen's own SE (2–3cp), exactly the situation F3 was pre-registered to
  catch. This is consistent with the given pookie screen: ΔMAE +0.69% (within A4's +2%),
  Δrho +0.001, sign +0.007 — a ~0.15-ply effect is too small to move a 2000-position MAE screen.
- **F4 (screen, given context): does not fire** (+0.69% within A4's +2%).

### Recommendation (per the pre-registered decision rule)

**NO-GATE for E4-a PVS as a standalone candidate.** H is falsified by F3 (effect size too small
for a scarce exclusive window to resolve), with F2 neutral and F1 clean. What to do instead:

1. **Spend the scarce pookie @200ms window on a larger-effect candidate** — per sibling logs,
   e4b (history, −42.9% nodes @d8) and e4c (SEE, −54.4% @d8) have node savings several times
   larger (ply-equivalents plausibly ~1+ vs PVS's ~0.15), i.e. an effect a gate can actually
   resolve. (Their own screens/gates are the master's call; this log only compares effect sizes.)
2. **Prefer gating the combination** (e4a+e4b+e4c, re-benched per merge policy): PVS composes
   with better ordering — fewer scout fail-highs → less re-search overhead (V2's killer gene
   already showed this) — so PVS's contribution grows inside a combination even though it is
   small standalone.
3. **PVS itself is PARKED** (project status set by the master, 2027-01-01): correctness-verified
   (27 identity cells previous session + 117/120 today, 0 bestmove divergences, oracle-clean,
   1cp drift flagged), low tactical risk (no pruning), self-play clean — but strength conversion
   was not demonstrated, so under the eval-first/strength-conversion philosophy it is **not
   merge-ready**; a future combination requires a **new pre-registered experiment and gate**.
   (This supersedes the pre-registered §0 lean toward "merge candidate"; §0 is kept unchanged as
   the historical pre-registration record.)

### Pending (awaiting CPU token from the master)

- Book-suite A/B cells for the 6 constructed book exits (M1 table rows, M2 curve points, M3
  per-depth identity cells). Driver is resumable (`e4a-raw/ab_driver.py`, interleaved A/B,
  skips completed cells): `uv run --with python-chess python e4a-raw/ab_driver.py book
  e4a-raw/suites/ab_book.tsv 1,2,3,4,5,6,7,8,9`. **The NO-GATE recommendation does not depend on
  these cells** (F3 bound proof; any F1 divergence there would only reinforce NO-GATE); they
  complete the tables for the record.

### PR-ready summary (verdict framing set by the master, 2027-01-01: PARK / NO-GATE standalone)

> **E4-a PVS — verdict: PARK / NO-GATE standalone.** A4-neutral pookie screen (candidate
> 101.9 / rho 0.451 / sign 0.868 vs reference 101.2 / 0.450 / 0.861; ΔMAE +0.69% within the +2%
> band, Δrho +0.001). Real-depth effect ~**0.1 ply** (median ply-equivalent +0.000 @d6, +0.103
> @d7, +0.196 @d8; combined +0.146), **below the pre-registered 0.30-ply threshold** — F3 fires,
> provably robust to the pending book cells (bound ≤ 0.2765). Fixed-depth head-to-head 34 games:
> candidate **17.5/34 = 51.5%** (pre-registered neutral band; 12/17 starts move-identical).
> Integrity clean: draw/mate oracles 30/30 identical, 0 bestmove divergences in 117/120 per-depth
> cells (3 score-only 1cp TT drifts flagged). Under the **eval-first/strength-conversion
> philosophy this is NOT merge-ready**: the fixed-depth node target (−14.4% @d8) was met, but
> strength conversion was not demonstrated. **A future combination requires a new pre-registered
> experiment and gate.** Scarce pookie windows should go to larger-effect candidates (e4b/e4c) or
> a new pre-registered combination experiment. Book-suite A/B cells for 6 constructed positions
> pending a CPU token (throttle event logged); the verdict is robust to them (F3 bound proof).
> No pookie used, no engine execution in the read-only phase, nothing merged. Publication:
> this session's standing rules forbid commit/push — the PR package (title/body/commands) is in
> `e4a-raw/PR-PACKAGE.md` for the master to open; no PR URL exists until then.

---

## §2 Addendum (2027-01-01, read-only phase)

- **Repo state:** the master committed the PVS diff as `d2850b1` on `e4-a` (verified byte-identical
  to the measured V2 code via `git show`); this session did not commit or push. An independent
  adversarial review exists at `E4-REVIEW.md` (verdict: SAFE TO MERGE standalone, high confidence
  on correctness; MAJOR-1: out-of-suite ~2% shallow-depth divergence proven to be the pre-existing
  ordering-noise floor via a reference perturbation control — gates must not judge bestmove
  identity; MINOR-2: gains scale with depth, so the @200ms-realized gain is closer to the d7
  number than the d8 headline).
- **Depth-scaled effect size** (computed from existing bench files, no engine runs): median
  ply-equivalent **+0.000000 @d6, +0.115498 @d7, +0.220434 @d8** (bench suite) — at the depths reached at
  ~200ms the realized PVS gain is ~0.1–0.2 ply, reinforcing the NO-GATE conclusion (F3).
- **Median correction (master audit, 2027-01-01):** the local draft’s secondary **+0.103 @d7**
  and **+0.196 @d8** were lower-middle order statistics, not medians under
  `e4a-raw/plyeq_analysis.py:62-65`. Independent recomputation from the existing inputs gives the
  even-n medians above. The primary combined median **0.145807301**, measured book+endgame median
  **0.131165614**, robust F3 bound **0.276421914 < 0.30** (conservatively displayed as ≤0.2765),
  and **PARK / NO-GATE** verdict are unchanged. Verification output is preserved in the master
  supervision evidence `e4a-median-verification.txt`.
- **Deliverable:** the consolidated gate/no-gate recommendation + PVS correctness checklist is in
  **`E4a-GATE-RECOMMENDATION.md`** (verdict: **PARK / NO-GATE standalone** per the master's
  2027-01-01 status; 17-item correctness checklist; gate checklist if the master overrides).
  §1 above remains the data record behind it. The PR package for publishing both documents is in
  **`e4a-raw/PR-PACKAGE.md`** (this session cannot commit/push per standing rules; no PR URL
  exists until the master opens it). Per the master's instruction, the standalone PVS role is
  retired once the PR is open unless a combination review is explicitly requested — and any
  future combination requires a new pre-registered experiment and gate.
