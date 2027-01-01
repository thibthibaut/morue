# E4-a PVS — gate/no-gate recommendation + correctness checklist

- Date: 2027-01-01. Author: E4-a implementer session. Mode: **read-only documentation task** —
  no engine, cargo, match, static-screen, or pookie command was run for this document (CPU
  throttle in effect until the master issues a CPU token). All numbers below come from existing
  files: `E4-LOG.md`, `E4a-GATE-ANALYSIS.md` (pre-registered §0 + measured §1), `E4-REVIEW.md`
  (independent adversarial review), `e4a-raw/` (bench tables, A/B TSVs, h2h TSVs).
- Repo state note: the PVS diff is now **committed as `d2850b1` on branch `e4-a`** (committed and
  pushed by the master after the implementer and reviewer sessions; this session did not commit
  or push anything). The committed `src/search.rs` diff was verified byte-identical to the V2 code
  all measurements in `E4-LOG.md` / `E4a-GATE-ANALYSIS.md` were taken on (`git show d2850b1`).
- A/B convention: **A = candidate (PVS V2), B = reference (main @ morue-main-ref)**.

> **VERDICT: PARK / NO-GATE standalone** (project status set by the master, 2027-01-01).
> A4-neutral screen (101.9/0.451/0.868 vs 101.2/0.450/0.861); ~0.1-ply real-depth effect, below
> the pre-registered 0.30-ply threshold; fixed-depth head-to-head 17.5/34 = 51.5% (neutral).
> Under the **eval-first / strength-conversion philosophy this is NOT merge-ready**: the
> fixed-depth node target was met, but strength conversion was not demonstrated. **A future
> combination requires a new pre-registered experiment and gate.** The independent review's
> SAFE-TO-MERGE verdict (`E4-REVIEW.md`) applies to implementation *correctness* only and is kept
> here as historical record; it does not make standalone PVS merge-ready under the eval-first
> philosophy. This document is published as a documentation-PR record; the standalone PVS role is
> retired unless the master explicitly requests a combination review.

---

## 1. RECOMMENDATION: **NO-GATE for E4-a PVS as a standalone candidate**

Spend the scarce pookie @200ms exclusive window elsewhere (larger-effect candidates or the
re-benched combination). PVS is **PARKED**: correctness-verified (the independent review's
SAFE-TO-MERGE verdict applies to implementation correctness only), but strength conversion was
not demonstrated — under the eval-first/strength-conversion philosophy it is **not merge-ready**,
and a future combination requires a new pre-registered experiment and gate.

### Evidence (pre-registered thresholds in `E4a-GATE-ANALYSIS.md` §0, fixed before any new measurement)

| # | Evidence | Value | Pre-registered threshold | Verdict |
|---|---|---|---|---|
| 1 | Pookie MAE@200ms screen (given context) | A 101.9 / rho 0.451 / sign 0.868 vs B 101.2 / 0.450 / 0.861 | A4 band: ΔMAE ≤ +2%, Δrho ≥ −0.01 | **Neutral PASS** (ΔMAE +0.69%, Δrho +0.001) — no positive strength signal |
| 2 | Effect size: ply-equivalent of the −14.4% @d8 node savings | median **+0.146** (n=20, all suites); book+endgame **+0.131** | F3: median ≥ **0.30** | **F3 FIRES** — and provably cannot reach 0.30 even with the 6 pending book cells (bound ≤ 0.2765; 8 of 16 population values already measured < 0.30) |
| 3 | Effect size at the depths actually reached @200ms (reviewer MINOR-2: ~d7–d9) | median ply-eq **+0.000000 @d6, +0.115498 @d7, +0.220434 @d8** (bench suite) | same F3 logic | realized gain at 200ms ≈ **0.1–0.2 ply** — below the screen's own SE (2–3cp); a gate cannot resolve it |
| 4 | Equal-depth strength: fixed-depth head-to-head, 34 games (book d5 + endgame d6, warm TT, colors swapped) | **P_A = 17.5/34 = 51.5%**; 12/17 starts move-identical | F2 falsifier: P_A ≤ 15.5; positive: ≥ 18.5 | neutral band — no regression, no gain |
| 5 | Integrity: draw/mate oracles (10 FENs × d6–d8) | **30/30 identical** score+bestmove; cargo test 139+4 green | F1: any oracle divergence | clean |
| 6 | Integrity: per-depth PV identity (fresh search per cell) | 117/120 cells identical; **0 bestmove divergences**; 3 score-only **1cp** drifts (kb_vs_kp d8/d10, kn_vs_kp d10) | F1: bestmove divergence > 10% of cells | clean (drifts flagged, see checklist item 15) |
| 7 | Out-of-suite identity (reviewer fuzz, 160 random middlegames @d6 + 48 warm-TT) | ~2% shallow-depth divergences incl. one 55cp score+bestmove case — **proven pre-existing ordering-noise floor** (reference + benign tie-break perturbation reproduces it exactly; all engines converge at d8) | gate-interpretation risk (reviewer MAJOR-1) | a gate must judge score stability within A4, **not** bestmove identity — adds interpretation cost to any gate |

**Median correction (master audit, 2027-01-01):** the local draft’s **+0.103 @d7 / +0.196 @d8**
were lower-middle order statistics, not even-n medians. Independent recomputation gives
**+0.000000 @d6 / +0.115498 @d7 / +0.220434 @d8**. The primary combined median **0.145807301**,
robust F3 bound **0.276421914 < 0.30**, and **PARK / NO-GATE** verdict are unchanged; the pending
six constructed book A/B analyses remain pending and no CPU is authorized to close them.

**Decision rule applied (pre-registered):** any of F1–F3 firing ⇒ NO-GATE. F3 fires (items 2–3);
F2 neutral (item 4); F1 clean (items 5–6). The given screen (item 1) is neutral, consistent with
a ~0.1-ply effect being invisible to a 2000-position MAE screen with SE 2–3cp.

**Why not gate anyway (cost side):** (a) the expected effect (~0.1 ply at 200ms depths) is smaller
than the measurement noise, so the gate would most likely return another neutral screen while
consuming an exclusive window; (b) per the reviewer's MAJOR-1, the gate output needs careful
interpretation against the ~2% out-of-suite divergence noise floor (do not gate on bestmove
identity), which raises the skill/time cost of running it; (c) sibling candidates have much
larger effects to measure (e4b history −42.9% nodes @d8, e4c SEE −54.4% @d8 per their logs).

**What to do instead:** (1) gate larger-effect candidates (e4b/e4c) or a **re-benched
combination** — PVS composes favorably there (better ordering ⇒ fewer scout fail-highs ⇒ less
re-search overhead; the V2 killer gene already showed this), so PVS's contribution grows inside a
combination even though it is small standalone — but any such combination is a **new
pre-registered experiment with its own gate**, not an extension of this one; (2) keep PVS
**parked on record** (correctness-verified, oracle-clean, exactness-preserving, low tactical
risk — no pruning heuristics introduced; strength conversion not demonstrated); (3) if the
master overrides and gates PVS standalone anyway,
use the gate checklist in §3 and **pre-register the gate's success threshold first** (given SE
2–3cp and a ~0.1-ply expected effect, define in advance what result would count as a win —
otherwise the gate cannot produce a decision).

---

## 2. CORRECTNESS CHECKLIST (PVS-specific)

Status legend: ✅ verified (proof and/or instrumentation, implementer + independent reviewer) ·
⚠️ verified with flagged caveat · 📋 merge-time item.

| # | Check | Why it matters (classic PVS bug) | Status | Evidence |
|---|---|---|---|---|
| 1 | Scout window is a true null window around alpha: `(-alpha-1, -alpha)` | wrong window ⇒ unsound bounds | ✅ | code `src/search.rs` (commit d2850b1); implementer + reviewer traces |
| 2 | Re-search only on **in-window** fail-high (`alpha < scout < beta`); `scout ≥ beta` used directly as a cutoff storing `Lower(beta)` | re-searching cutoffs wastes nodes; using a bound as exact corrupts scores | ✅ | path-by-path trace (implementer §design; reviewer §2: every direct-use path yields a valid lower bound); instrumentation: `scout < beta` avoids ~95% of would-be re-searches (startpos d8: 2,363 fail-highs → 120 re-searches) |
| 3 | Null-window nodes degenerate to plain alpha-beta (scout window == full window; re-search unreachable for integer scores) | behavior change confined to width ≥ 2 windows | ✅ | proved (implementer + reviewer §2); confirmed empirically |
| 4 | **Stopped scout never contributes**: `!self.stopped` blocks re-search; post-`path.pop()` stopped check runs **before** alpha raise / killer update / TT store; push/pop balanced on all call sites | the classic PVS stop bug: a stopped scout's garbage score raising alpha or storing a bound | ✅ | code trace; exercised empirically — 8 stopped scouts in time-limited tests (implementer), 1–4 (reviewer), all stop-consistency tests green (stopped search == fresh search at completed depth), UCI `go infinite`+`stop` spot-check clean |
| 5 | **TT flags from scout (null-window) nodes: Lower on fail-high, Upper on fail-low, never Exact** | a scout fail-high stored as Exact poisons the TT | ✅ | proved (width-1 window ⇒ `best_move` never set ⇒ end-of-loop Exact store unreachable); **instrumented 0 occurrences** across oracle suite + d8 searches + stopped searches (implementer and reviewer independently) |
| 6 | End-of-loop Exact store soundness: only full-window / re-searched (exact) scores can raise alpha; directly-used scout scores never do | inexact value stored as Exact | ✅ | code ordering trace (implementer + reviewer §3); 4 "tight-window" Exact stores in the suite (entry window `(-INF, beta)`, alpha rose to beta−1 mid-loop) analyzed sound — pre-existing class, not PVS-specific |
| 7 | Root unchanged: all root moves get the full window | pre-registered default; root scouting would change bestmove selection | ✅ | diff touches only the `negamax` move loop; root loop untouched |
| 8 | Mate scores through scout windows: no overflow (`|alpha| ≤ INF = 1e9`, mate ≈ 1e6); TT mate normalization (`store_score`/`probe_score`) applies at every store | mate mis-scoring through narrow windows | ✅ | reviewer §2 trace; mate oracles identical (mate1 a1a8, mate2 c5b6, mate3 e2f3/b5b6 at all depths) |
| 9 | Draw rules interact correctly (path repetition, 50-move, insufficient material); repetition path never corrupted mid-abort | draw mis-scored as win/loss | ✅ | oracle set 30/30 identical (incl. 50-move ×2, repetition, K-vs-K, KB-vs-K, stalemate); path push/pop balance verified on stop |
| 10 | Quiescence and null-move pruning untouched (no PVS inside qsearch; null-move window unchanged) | scope creep changing heuristic behavior | ✅ | diff scope: `src/search.rs` negamax loop only, +32/−1 |
| 11 | Killers updated only on real cutoffs (scout ≥ beta reaches the cutoff branch; stopped path returns first) | phantom killers from aborted/scouted moves | ✅ | code trace (implementer + reviewer §4) |
| 12 | No new persistent state; `ucinewgame`/TT lifecycle unchanged; killers fresh per `Searcher` | state hygiene across games | ✅ | code reading (implementer + reviewer §4) |
| 13 | `src/eval.rs` untouched (static eval is a guard metric); diff scope `src/search.rs` only | guard metric integrity | ✅ | `git show d2850b1 --stat`: search.rs only, +32/−1 (implementer + reviewer reproduced) |
| 14 | Oracle suite + clippy green | regression net | ✅ | 139 passed + 4/4 integration, 6 ignored; clippy `--release --all-targets` clean — reproduced independently by the reviewer |
| 15 | Identity evidence **and its limits** disclosed | identity is empirical (TT interactions), not algorithmic | ⚠️ | registered sweep 27/27 (prev. session) + 117/120 today, **0 bestmove divergences**; 3 score-only 1cp drifts (kb_vs_kp d8/d10, kn_vs_kp d10); reviewer out-of-suite fuzz: ~2% @d6 divergences incl. one 55cp score+bestmove case, **proven pre-existing ordering-noise floor** (reference + benign perturbation reproduces it; converges at d8) — any gate must not judge bestmove identity |
| 16 | Known node regressions disclosed | honest per-position spread | ⚠️ | krk **+4.9%** nodes @all depths (score/bestmove identical; reviewer §6: benign, V1 gene worse at +5.1%, inherent scout overhead in a ~15k-node mate tree); kiwipete −7.9% @d8; d6/d7 aggregates (−5.0%/−7.8%) below the −10% bar — only d8 meets it |
| 17 | Merge-time items | combination correctness | 📋 | reviewer §7/M2–M3: E4-b/E4-c auto-merge cleanly but shift the full-window gene (re-bench every combination); E4-d = textual conflict + required decisions (futility node-type gating at PV nodes; `first_move` consumption ordering vs the futility block); add 2–3 regression tests pinning the PVS invariants (items 4–5) at merge time; record the accepted gene (V1/V2) in the merge commit |

---

## 3. If a gate is run anyway (master override): gate checklist

From the independent review §10/M1, plus this analysis — in priority order:

1. **Pre-register the gate's success threshold before running it** (this analysis's addition):
   given screen SE 2–3cp and an expected effect of ~0.1 ply, define what MAE/rho delta counts as
   a win; otherwise the gate cannot produce a decision.
2. MAE@200ms on the 2000-position screen vs reference, judged **within the A4 band** (ΔMAE ≤ +2%,
   Δrho ≥ −0.01) — the decisive strength criterion.
3. Score-delta **distribution** vs reference against the ~2% out-of-suite noise floor (reviewer
   §5): investigate only >50cp deltas or systematic one-direction bias; **do not gate on
   bestmove identity** (equal-score flips are expected noise).
4. Depth reached @200ms vs reference (PVS should reach equal-or-deeper; nps noisy under load —
   flag, don't decide).
5. Mate/oracle positions exact (mate scores, stalemate, KRK, draw rules) — any miss = reject.
6. Warm-TT behavior across a game (TT persists across `go` commands): watch for compounding
   drift over sequences (reviewer's 48-search warm-TT fuzz: 2 small divergences, no compounding).
7. Stop-path behavior under real time controls (movetime/clock): stopped scouts must not corrupt
   results (verified locally, checklist item 4; the gate runs the real deadlines).

---

## 4. Method note

Read-only phase: no engine, cargo, match, static-screen, or pookie command was executed for this
document; all figures were computed from the existing files listed in the header (python data
analysis only). The pre-registration (`E4a-GATE-ANALYSIS.md` §0, timestamped 2027-01-01T11:16Z)
was written before any new measurement in the previous phase; the throttle event and the pending
book-suite cells are logged in §1 there, together with the proof that the recommendation is
robust to the pending cells. The independent review (`E4-REVIEW.md`) reproduced every
implementer number byte-exactly and adds its own instrumentation and fuzz evidence cited above.

**Publication:** the master requested this document and `E4a-GATE-ANALYSIS.md` be published as a
documentation PR with verdict PARK/NO-GATE standalone. This session's standing rules forbid
commit/push, so the PR package (title, body, exact commands) is prepared in
`e4a-raw/PR-PACKAGE.md` for the master to open; no PR URL exists until the master runs it.
Per the master's instruction, the standalone PVS role is retired once the PR is open, unless a
combination review is explicitly requested.
