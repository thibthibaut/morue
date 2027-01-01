# BASELINE E8 — loss-driven heuristic batch (pre-registration)

Date: 2027-01-01. Reference base: origin/main @ 4546630. Idea source:
`ANALYSIS.md` + `analysis/` + `games/` (PR #11, branch
`loss-analysis-e8-prep`) — a 24-game morue vs SF19 loss study
(UCI_Elo 1800/2500, 150ms/move; morue 6W-5L-13D, all 5 losses in
book-exit midgames) with per-loss critical-ply analysis (SF depth 14/18,
swing >100cp) and a 230-position static-eval comparison (morue `--eval`
vs SF `eval`, MAE 279cp). Written BEFORE any implementation.

**Naming caution:** E8-a/b/c implement ANALYSIS.md hypotheses H1/H2/H3
(loss-driven, 2027-01-01). They are NOT E1's H1/H2/H3 (tapered king /
passed pawn / bishop pair, all REJECT 2026-12-31) — different genes.

**Acceptance rule (fixed now, same for all three cards):** H1-style rule
(BASELINE_E3.md §3: tests+clippy pass, oracle suite unchanged, guard
metrics no regression, target metric improvement as specified, slow-loop
gate @200ms no significant regression — two-proportion z, p>0.05 at both
levels and pooled, reviewer verdict no blockers) + canonical panel
(METRICS.md) + E5-style static bands (full dev within +0.5%, no bucket
regresses >+2%) + A6 (sealed heldout is the primary accept/reject
signal; winrate gate + fixed-depth A/B required before any merge).
Screens run LATER on pookie by the main agent; implementers local only.

**Batch rules:**
- Each card is implemented on its OWN branch from origin/main @ 4546630.
  Do NOT combine all three in one branch; combination experiments are a
  separate, later pre-registration.
- **Sealed heldout stays sealed.** No card may read, print, or tune
  against heldout; main-agent spot-check only, after dev-side gates pass.
- Eval hot path stays allocation-free (repo philosophy, origin/main
  eb29114): stack-only, no new dynamic allocation in `evaluate()`.
- Win-flip protection is mandatory (E5-b lesson): no term may flatten a
  genuine win; every card carries explicit win-preservation pins.
- Logs to `<worktree>/E8-LOG.md`; panel rows appended to
  `experiments/metrics.csv` in the merge commit.
- Diagnostics use `tools/loss_bench.py` (added in this PR): fixed-depth,
  fresh-process-per-search, contention-immune; dev diagnostic only, not
  a substitute for pookie screens. Benchmark outputs live in
  `analysis/bench/` (CSV + JSON + schema README).

---

## E8-a — King-safety term (ANALYSIS.md H1)

**Evidence (loss-driven):** morue's entire king-safety signal is the
tapered king PST (span ~80cp MG / ~10cp EG) vs observed king-related
static-eval errors of 300–690cp. Game 0 critical FEN
`rnbq1rk1/pp2bppp/8/3pQ3/P7/1N6/1PP2PPP/R1B1KB1R w KQ - 4 7` (white Ke1
uncastled, queens on): morue static **0** vs SF **-64**; morue played
c2-c4 opening lines toward its king → SF eval -744 (swing 673cp); later
in the game morue sat at -150 while SF saw -837 during a direct attack
(`3b1r1k/5q1P/2Qp2r1/3Pp3/8/P5p1/2P4R/1K5R w - - 0 29` — note morue's
king PST *rewards* Kb1 at +30). Game 4 critical FEN
`2r4r/pp1b3p/3Qp3/1k1p2P1/3PN2b/3q4/P4P1P/R4RK1 w - - 7 5` (black Kb5
advanced): morue static **-285** (material-dominated: black's extra
bishop) vs SF **+286** (SF depth-20 finds Rab1! +974, a queen trap).
Eval-comparison buckets: white-king-exposed +387cp mean (n=5), queens-on
+206 vs queenless -147, middlegame +229 vs endgame -61.

**Proposed change (small):** in `src/eval.rs`, add
`fn king_safety_score(board: &Board) -> i32` called once from
`evaluate()`: per side, (1) missing pawn-shield squares in front of the
king (−15cp each, max 3); (2) semi-open file toward the king with an
enemy rook/queen on it (−20cp each, max 2); (3) enemy queen within
Chebyshev distance 2 of the king (−30cp). Total per side capped at
±150cp; tapered by `game_phase` (full at phase ≥ 2400, linear to 0 at
phase 0 — reuse the existing taper pattern). White-perspective,
color-symmetric by construction. Magnitudes are starting pins, not
tuned values (tuning = separate experiment, E6-b-style rules).

**Target bucket:** dev slice "exposed-king middlegame" = queens on board
AND (either king has ≤1 shield pawn in front OR king outside its back
two ranks). Pre-registered target: **slice static MAE −3% or more** on
dev; full dev within +0.5%; no piece-count bucket (≥20 / 10–19 / <10)
regresses >+2%.

**Guards:** mirror-symmetry tests extended with the card's FENs (exact
negation); `test_eval_startpos_is_zero` unchanged; turn-independence
(White-perspective contract — same FEN both side-to-move values);
oracle suite (mate-in-N, stalemate, perft) unchanged; clippy clean;
zero-alloc hot path; win-flip pins: K+Q vs K and K+R vs K mate-in-1
FENs must keep mate-dominant scores (term must not flatten genuine
wins); per-side cap ±150cp enforced by a unit test.

**Falsification criterion:** REJECT/revert if (a) dev slice MAE improves
<3%, OR (b) full dev regresses >+0.5% or any piece-count bucket >+2%,
OR (c) slow-loop gate @200ms shows significant regression (z-test
p<0.05 at 1800, 2500, or pooled), OR (d) sealed-heldout spot-check
regresses, OR (e) any guard test fails. Diagnostic (not a gate):
loss_bench on the two game FENs above — morue static should move toward
SF by ≥100cp in the correct direction (game-0 FEN: 0 → negative;
game-4 FEN: -285 → positive) and fixed-depth moves should shift away
from c2c4 / d6d7.

**Prior art:** E1-H1 (tapered king PST) REJECT — different gene (that
retuned the king table; this adds shield/attacker terms). E5-b win-flip
lesson applied via the mate-preservation pins.

---

## E8-b — Rook-activity term (ANALYSIS.md H2)

**Evidence (loss-driven):** game 2 critical FEN
`6k1/2B5/3P1n2/6bp/1r2pp2/7P/P1RN2PK/8 w - - 5 24` (15 pieces, non-pawn
material 2300 < morue's own 2400 king-taper cap): static evals AGREE
(morue +101 vs SF +85) yet morue chose passive Rc5 (c2c5) over Rc4!
(c2c4) — swing 201cp at depth 18; Rc4 forces ...Rxc4 Nxc4 (trading
rooks while ahead with the d6 passer + Bc7) for +169, while Rc5 allows
...Bh4! counterplay (-32). morue's ROOK_TABLE is nearly flat (±5–10cp,
no open-file/activity term), so Rc4 and Rc5 are statically identical;
loss_bench confirms morue plays c2c5 at fixed depths 4 AND 6 while SF
plays c2c4. Eval-comparison top disagreements show morue pricing
material at face value in both directions (~700cp errors:
`r5k1/ppp3b1/4Rnp1/3Q4/3P4/8/PP3PPP/5RK1 b - - 0 2` morue +980 vs SF
+260; `rr3bk1/5p1p/6p1/n2qp3/2P1P3/4B3/P1N3PP/1R3R1K w - - 0 6` morue
-755 vs SF -21).

**Proposed change (small):** in `src/eval.rs`, add
`fn rook_activity_score(board: &Board) -> i32` called from `evaluate()`:
per rook, +25 open file (no pawns of either color on the file), +12
semi-open (no own pawns), +20 on the 7th rank (relative), +15 behind an
own pawn on the same file with no enemy pawn ahead of it (passed-pawn
proxy; if E5-a's detector has merged by implementation time, reuse it
instead). Per-side total capped at ±100cp; tapered: full weight at
phase ≤ 1200 (endgame), half weight at phase ≥ 2400 (middlegame),
linear between. Color-symmetric, stack-only.

**Target bucket:** dev slice "rook endgame" = no queens AND ≥2 rooks
total on board. Pre-registered target: **slice static MAE −3% or more**
on dev; full dev within +0.5%; no piece-count bucket regresses >+2%.

**Guards:** mirror-symmetry tests with rook FENs (open/semi-open/blocked
files, 7th rank, edge files a/h); startpos eval unchanged (all rooks
start on semi-open files — pin the exact startpos delta and keep it
within the +0.5% full-dev band); oracle suite unchanged; clippy clean;
zero-alloc; win-flip pins: KR-vs-K and KRR-vs-K mate-in-1 FENs keep
mate-dominant scores; per-side cap ±100cp unit-tested; activity bonus
never fires for a rook that is en prise to a lesser piece (static
check: rook attacked by enemy pawn/knight/bishop and undefended → bonus
halved) — E5-b-style win/loss-flip protection.

**Falsification criterion:** REJECT/revert under the same rule shape as
E8-a (slice <3%, band breach, gate regression, heldout regression, guard
failure). Diagnostic (not a gate): loss_bench on the game-2 FEN — with
the term, morue's fixed-depth (d4/d6) move should change away from
c2c5, and the static eval of the position after Rc4 must be ≥ the
eval after Rc5 (currently identical).

**Prior art:** none for rook activity in the log (E1/E2/E5 covered
king taper, pawn structure, passed pawns, bishop pair, drawish terms).

---

## E8-c — Context-aware passed-pawn gating (ANALYSIS.md H3)

**Evidence (loss-driven):** endgame disagreement
`4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8 b - - 0 45` (white f6 passer + active
rooks vs R+B): morue static **+48** vs SF **+656** (diff -608cp) —
morue has no passed-pawn term, only the flat PAWN_TABLE rank bonus
(+50 for ANY rank-7 pawn, passed or blocked or en prise). Game 2's d6
passer was likewise invisible statically. Eval-comparison bucket:
white-advanced-passer +248cp mean (n=67; sign confounded by the
loss-only sample — re-measure on the dev slice before tuning).

**Proposed change (small):** in `src/eval.rs`, add
`fn passed_pawn_context_score(board: &Board) -> i32` called from
`evaluate()`: detect passed pawns (no enemy pawn on same/adjacent file
on any rank ahead — the standard definition; if E5-a has merged by
implementation time, reuse its detector instead of duplicating it). For pawns on relative ranks 6–7 that are NOT passed, or whose
next square is occupied/attacked by an enemy pawn or king (blocked or
immediately capturable), SUBTRACT the flat PAWN_TABLE rank bonus that
`piece_square_value` already granted (claw back up to +50/+30). Never
subtract from a true unstoppable passer (race-math exclusion per E5-a:
enemy king cannot catch it). Net effect: advanced-pawn credit becomes
context-aware instead of rank-flat. Color-symmetric, stack-only.

**Target bucket:** dev slice "advanced pawns" = ≥1 pawn on relative
rank 6 or 7 (either color). Pre-registered target: **slice static MAE
−3% or more** on dev; full dev within +0.5%; no piece-count bucket
regresses >+2%.

**Guards (with exact pre-registered pins; current values measured with
`moruesec --eval` on the reference binary, whose `src/eval.rs` is
verified byte-identical to origin/main @ 4546630 — `git diff origin/main
-- src/eval.rs` is empty and 7c895da..4546630 touches no src files):**
- Blocked/capturable rank-7 pawn: `r7/P7/8/8/8/8/8/4K2k w - - 0 1`
  currently **-344** → term must move it DOWN by ~50 (claw back the
  flat +50); mirror `4k2K/8/8/8/8/8/p7/R7 b - - 0 1` currently **+344**
  → must move UP by ~50. Exact negation preserved (mirror test).
- True passer keeps credit: `4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8 b - - 0 45`
  currently **+48** → must NOT decrease (win-flip protection, E5-b
  lesson: never flatten a 7th-rank pawn about to promote).
- Mirror-symmetry tests extended; startpos unchanged (no advanced
  pawns); oracle suite unchanged; clippy clean; zero-alloc; passed
  detector unit tests (edge files a/h, blocked, capturable, connected
  pawns NOT passed).

**Falsification criterion:** REJECT/revert under the same rule shape as
E8-a. Diagnostic (not a gate): loss_bench static column on the passer
FEN above — morue static should move from +48 toward SF's +656 by
≥100cp on passer-rich endgame FENs while the blocked-pawn pins move by
~∓50cp as specified.

**Prior art / sequencing:** E5-a (passed pawns: tapered rank bonus +
king-distance scaling + unstoppable race bonus) is reviewed SAFE TO
SCREEN with the pookie screen PENDING — E8-c is the complementary
*context-gating* gene (blockade/capturability clawback of the flat PST
bonus), NOT a re-implementation of E5-a's bonus ladder. **Sequence
E8-c AFTER E5-a's screen result**; if E5-a merges, rebase E8-c onto it
and reuse its passed-pawn detector. E2-c revival (doubled/isolated
penalties, KEEP candidate) is a different gene; watch composition at
merge time (all three touch `evaluate()`).
