# BASELINE E8 — loss-driven heuristic batch (pre-registration, rev 3)

Date: 2027-01-01. Reference base: origin/main @ 4546630. Idea source:
`ANALYSIS.md` + `analysis/` + `games/` (PR #11) — 24-game morue vs SF19
loss study with per-loss critical-ply analysis and a 230-position static
eval comparison. **Rev 2** incorporated E5-a2/E5-a3 failures, the
offline blocked-passer zeroing miss, scout rounds 2–3, and research-search.
**Rev 3** (this revision) incorporates the master's reproduction result:
the depth-8 no-bestmove anomaly is **NOT REPRODUCED** on the same binary
hash — the P0 blocker is removed and replaced by a watch note
(`analysis/bench/ANOMALIES.md` rev 3, reproduction artifacts in
`analysis/bench/repro/`).

**Naming caution:** E8-a/b/c implement ANALYSIS.md hypotheses H1/H2/H3
(loss-driven, 2027-01-01). They are NOT E1's H1/H2/H3 (tapered king /
passed pawn / bishop pair, all REJECT 2026-12-31).

**Acceptance rule (fixed, all cards):** H1-style rule (BASELINE_E3.md §3)
+ canonical panel (METRICS.md) + E5-style static bands (full dev within
+0.5%, no bucket regresses >+2%) + A6 (sealed heldout primary; winrate
gate + fixed-depth A/B before merge). Screens by main agent on pookie;
implementers local only.

---

## P0 — watch note (rev 3: anomaly NOT REPRODUCED; blocker removed)

Rev 2 elevated the depth-8 no-bestmove observation
(`analysis/bench/ANOMALIES.md`) to a correctness blocker for all E8
strength screens. **Rev 3 removes that blocker:** the master reproduced
the exact FEN at depth 8 on the same binary (sha256
`ddb9027fc73b8d7ddbd6f164ac690620452fa44687acbedc3456223956e89f1c`,
matching this benchmark's recorded `morue_sha256`) — raw UCI with both
`go depth 8` and `go depth 8 movetime 300000` returned
`info depth 8 score cp -20 nodes 6368503` + `bestmove b3c4`, and the
current `tools/loss_bench.py` passed twice deterministically (19.56s,
`morue_error: null`, stderr empty, `capped: false`). Artifacts and
hashes: `analysis/bench/repro/` + `analysis/bench/ANOMALIES.md` rev 3.

**Standing down:** the anomaly is reclassified as a suspected original
harness-or-load artifact (original run executed at load 82–87 with ~76
concurrent sibling gate processes; the old driver preserved neither
returncode nor stderr, so the cause is undeterminable retrospectively).
The stack-overflow hypothesis is **withdrawn as unconfirmed**; no stack
fix is asserted as needed. **E8 strength screens are not blocked.**

**Watch note (kept):** if a null-morue/no-bestmove row recurs in a
future `loss_bench.py` run, re-open as a correctness issue — the current
driver records `morue_error`, `morue_stderr_tail`, and `morue_returncode`
(rev 3) so a recurrence comes with diagnosable evidence. Watch owner:
analysis agent (this worktree), re-running
`tools/loss_bench.py --fens analysis/critical_fens.txt --depths 4,6,8`
under a CPU token when triggered by master. Reproduction owner for the
original report: master agent (completed — NOT REPRODUCED); verification
owner stands down unless a recurrence appears.

## Closed lines — do not repeat (rev 2)

- **Positive passed-pawn bonuses:** E5-a (screened), **E5-a2 and E5-a3
  both FAILED** (user-reported, 2027-01-01; metrics.csv rows 82–83 were
  still "pending" at last local read).
- **Blocked-passer zeroing:** offline evaluation still **missed target**
  (user-reported) — the clawback/zeroing variant of the passer line is
  closed too.
- **Blockade-aware passer tables** (scout2 idea #3, scout3 Card 3):
  deprioritized pending new evidence; do not re-propose as E8.
- E1 tapered king / bishop pair (REJECT), E3 LMR + aspiration
  (NO-MERGE), E5-b OCB win guard (refuted).

## Relation to scout rounds 2–3 (read before implementing, rev 2)

`experiments/scout3.md` was produced **from this PR's ANALYSIS.md** and
contains 8 cards plus implementation-ready Cards A/B/C (commit 6f8b421).
De-dup rule: **one variant per gap per branch** — do not stack my card
with a scout card covering the same mechanism.
- E8-a (king safety) ≈ scout3 Cards 1+2 / 6f8b421 Card A (uncastled
  center-ray + ray-battery, published rookie/zathras/Sirius weights).
  Recommended vehicle: the scout3 implementation-ready variant; my loss
  FENs remain the pre-registered diagnostics/targets.
- E8-b (rook activity) ≈ scout3 Card 4 / 6f8b421 Card B (rook open-file
  *targeting* attacks-king/queen) and Card 3's rook-behind-passer. My
  variant is *positional activity* (open file / 7th rank / behind own
  passer) — distinct mechanism, same gap; pick exactly one per branch.
- E8-c′ (below) is **not covered** by scout rounds 2–3.
- Optional candidate for master pre-registration (not carded here):
  scout3 Card 5 / 6f8b421 Card C — Eden trade-down bonus, directly
  targets game 2's conversion failure; scout3's own suggested order
  puts it first.

## Batch rules

- Each card on its OWN branch from origin/main @ 4546630; do NOT combine
  cards in one branch; combination experiments are a separate later
  pre-registration.
- **Sealed heldout stays sealed** — no card may read, print, or tune
  against it; main-agent spot-check only after dev-side gates pass.
- Eval hot path stays allocation-free (origin/main eb29114 philosophy):
  stack-only, no new dynamic allocation in `evaluate()`.
- Win-flip protection mandatory (E5-b lesson): no term may flatten a
  genuine win; every card carries explicit win-preservation pins.
- Logs to `<worktree>/E8-LOG.md`; panel rows appended to
  `experiments/metrics.csv` in the merge commit; exact pin values are
  measured and recorded in the log BEFORE screening (E5-a-log practice).
- Diagnostics use `tools/loss_bench.py` (this PR): fixed-depth,
  fresh-process-per-search, contention-immune; dev diagnostic only.

---

## E8-a — King-safety term (ANALYSIS.md H1) — Priority P1

**Evidence:** morue's king-safety signal is the tapered king PST (span
~80cp MG) vs observed king-related static errors of 300–690cp. Game 0
`rnbq1rk1/pp2bppp/8/3pQ3/P7/1N6/1PP2PPP/R1B1KB1R w KQ - 4 7` (Ke1
uncastled): morue static 0 vs SF -64; c4?? → -744 (swing 673cp); later
-150 vs SF -837 on `3b1r1k/5q1P/2Qp2r1/3Pp3/8/P5p1/2P4R/1K5R w - - 0 29`
(morue's PST *rewards* Kb1 +30). Game 4
`2r4r/pp1b3p/3Qp3/1k1p2P1/3PN2b/3q4/P4P1P/R4RK1 w - - 7 5` (black Kb5):
morue -285 vs SF +286 (SF d20 finds Rab1! +974). Buckets: white-king-
exposed +387 (n=5), queens-on +206 vs queenless -147, MG +229 vs EG -61.
loss_bench: morue plays c2c4/f1d3 at d4–d8 vs SF e5h5/f1e2 — depth does
not fix it.

**Proposed change (small):** `king_safety_score(board)` in `src/eval.rs`
— missing shield pawns in front of king (−15cp each, max 3), semi-open
file toward king with enemy R/Q (−20cp each, max 2), enemy queen within
Chebyshev 2 of king (−30cp); phase-tapered (full ≥2400, linear to 0 at
phase 0); per-side cap ±150cp; color-symmetric, stack-only.
**Implementation vehicle (rev 2):** prefer the scout3/6f8b421 Card A
variant (uncastled center-ray −35..−70 + ray-battery −90, published
rookie/zathras weights) if the master prefers source-cited weights;
either way exactly one variant per branch, with the FENs above as
pre-registered diagnostics.

**Target bucket:** dev slice "exposed-king middlegame" (queens on AND
(either king ≤1 shield pawn in front OR king outside back two ranks)).
Target: **slice static MAE −3%+**; full dev within +0.5%; no
piece-count bucket regresses >+2%.

**Guards:** mirror-symmetry tests with card FENs; startpos eval
unchanged; turn-independence; oracle suite unchanged; clippy clean;
zero-alloc; win-flip pins (K+Q/K+R mate-in-1 keep mate-dominant
scores); ±150cp cap unit-tested.

**Falsification:** REJECT/revert if slice MAE improves <3%, full dev
regresses >+0.5%, any bucket >+2%, slow-loop gate @200ms significant
regression (z p<0.05 at 1800/2500/pooled), sealed-heldout spot-check
regresses, or any guard fails. Diagnostic (not a gate): game-0 FEN
static 0 → negative and game-4 FEN static -285 → positive, each by
≥100cp toward SF; fixed-depth moves shift away from c2c4 / d6d7.

**Prior art:** E1-H1 tapered king REJECT (different gene); scout3 Cards
1+2 / 6f8b421 Card A (same gap, source-cited weights — de-dup per batch
rules).

---

## E8-b — Rook-activity term (ANALYSIS.md H2) — Priority P2

**Evidence:** game 2 `6k1/2B5/3P1n2/6bp/1r2pp2/7P/P1RN2PK/8 w - - 5 24`
(15 pieces, npm 2300 < morue's 2400 taper cap): static evals AGREE
(+101 vs +85) yet morue chose passive Rc5 over Rc4! — swing 201cp at
d18; Rc4 forces ...Rxc4 Nxc4 (trade rooks while ahead) for +169, Rc5
allows ...Bh4! counterplay (-32). ROOK_TABLE is flat (±5–10cp), so Rc4
and Rc5 are statically identical; loss_bench confirms morue plays c2c5
at d4/d6 (c7a5 at d8) vs SF c2c4 at all depths. Game 11
`r5k1/ppp3b1/6R1/3n4/3P4/8/PP3PPP/5RK1 b - - 0 3`: morue +160 vs SF
+36 (diff +124); loss_bench: morue d5f4 at d4–d8 vs SF a8d8/g8f7.
Top disagreements show face-value material pricing both directions
(~700cp: `r5k1/ppp3b1/4Rnp1/3Q4/...` +980 vs +260;
`rr3bk1/5p1p/6p1/n2qp3/...` -755 vs -21).

**Proposed change (small):** `rook_activity_score(board)` in
`src/eval.rs` — per rook +25 open file, +12 semi-open, +20 7th rank
(relative), +15 behind own pawn with no enemy pawn ahead (passer proxy;
reuse E5-a detector only if it ever merges); endgame-weighted taper
(full ≤1200 phase, half ≥2400); per-side cap ±100cp; en-prise halving
guard (rook attacked by lesser piece and undefended → bonus halved);
color-symmetric, stack-only. **Variant note (rev 2):** scout3 Card 4 /
6f8b421 Card B is the *targeting* variant (rook open-file attacks
king +30 / queen +27, RIP/rookie weights) — same gap, different
mechanism; pick exactly one per branch.

**Target bucket:** dev slice "rook endgame" (no queens AND ≥2 rooks).
Target: **slice static MAE −3%+**; bands as E8-a.

**Guards:** mirror tests (open/semi-open/blocked files, 7th rank, edge
files a/h); startpos delta pinned and within band; oracle suite
unchanged; clippy clean; zero-alloc; win-flip pins (KR/KRR mate-in-1
keep mate-dominant scores); ±100cp cap unit-tested; en-prise halving
tested.

**Falsification:** same rule shape as E8-a. Diagnostic (not a gate): on
the game-2 FEN, morue's fixed-depth move changes away from c2c5 and
static(post-Rc4) ≥ static(post-Rc5) (currently identical); on game-11
FEN the +160 vs +36 gap narrows by ≥50cp.

**Prior art:** none for positional rook activity in the log; scout3
Card 4 / 6f8b421 Card B (targeting variant, same gap — de-dup).

---

## E8-c′ — Exposed advanced-pawn penalty (ANALYSIS.md H4 pawn-safety
evidence; rewritten rev 2 as penalty-only) — Priority P3, low confidence

**Why rewritten (rev 2):** the original E8-c (claw back the flat PST
rank bonus for blocked/capturable advanced pawns) is the
blocked-passer-zeroing line — **offline evaluation still missed target**
and E5-a2/E5-a3 (positive-passer variants) both failed. The entire
positive-passer / blockade line is closed (see Closed lines). This card
is a **genuinely distinct penalty-only hypothesis**: it penalizes
*exposed advanced pawns regardless of passed status* — a different
detector, different target positions, and no passer bonus is added,
removed, or re-shaped. **If the master judges the evidence base too
thin (one game), withdraw this card instead** — that is the explicit
alternative.

**Evidence:** game 6 critical FEN
`3qr1k1/3bppb1/3p2p1/ppr3B1/2nNPQ1P/1B3P2/PPP5/1K1R3R w - - 0 1` —
morue's first move h4-h5?? hangs the pawn to the 2-ply sequence ...f6
(kicking Bg5) Bh4 ...Rxh5 (swing 118cp at d18; static evals agree
+75 vs +49). The h5 pawn is advanced (rank 5), attacked by the g6 pawn,
and undefended. loss_bench: morue plays h4h5 at d4 (SF agrees at d4,
+225 vs +25 — both miss the refutation at shallow depth), diverges at
d6 (morue f4c1 vs SF h4h5). Honest caveat: single-game evidence,
118cp swing, and SF itself liked h5 at d4 — low confidence.

**Proposed change (small, penalty-only):** `exposed_pawn_score(board)`
in `src/eval.rs` — for each pawn on relative rank ≥5: −30cp if
undefended AND attacked by an enemy rook/queen; −20cp if undefended AND
attacked by an enemy pawn; −15cp if its advance square is controlled by
an enemy pawn. Per-side cap −60cp; never fires on a pawn whose promotion
square is unreachable by the enemy king in time (race-math exclusion,
E5-b win-flip lesson); color-symmetric, stack-only. **No passer bonus
is added, removed, or re-shaped** — distinct from every closed line.

**Target bucket:** dev slice "exposed advanced pawns" (≥1 pawn on
relative rank ≥5 that is undefended and enemy-attacked, or with
enemy-pawn-controlled advance square). Target: **slice static MAE
−3%+**; bands as E8-a. Pin values to be measured and recorded in
E8-LOG before screening (E5-a-log practice); anchors already measured:
game-6 FEN static +75 (morue) vs +49 (SF); loss_bench d4 row morue
h4h5 +25 vs SF h4h5 +225.

**Guards:** mirror-symmetry tests; startpos unchanged (no advanced
pawns); oracle suite unchanged; clippy clean; zero-alloc; win-flip pins
(7th-rank passer about to promote must NOT be penalized — race-math
exclusion unit-tested); per-side cap −60cp unit-tested; detector unit
tests (attacked-by-pawn vs attacked-by-major, defended pawns exempt,
edge files).

**Falsification:** REJECT/revert under the same rule shape as E8-a;
additionally **auto-withdraw** if the dev slice contains <200
qualifying positions (evidence too thin to measure). Diagnostic (not a
gate): on the game-6 FEN, static(post-h5) − static(pre-h5) becomes
more negative by ≥20cp vs the reference binary, without regressing
non-exposed positions.

---

## Revised E8 priorities (rev 3, summary)

1. **P1 E8-a king safety** — highest expected value (300–690cp errors,
   2 of 5 losses); implement via scout3 Card A/2 variant or the card
   above, one per branch. **No correctness blocker stands in front of
   E8 screens** (rev 3: anomaly not reproduced; watch note only).
2. **P2 E8-b rook activity** — targets game 2 conversion + game 11;
   positional variant (this card) or scout3 Card B/4 targeting variant,
   one per branch.
3. **P3 E8-c′ exposed advanced-pawn penalty** — penalty-only, distinct
   from all closed lines; low confidence (single-game evidence);
   auto-withdraw if the dev slice is too small, or master may withdraw
   outright.
4. **Optional (master to pre-register):** scout3 Card 5 / 6f8b421
   Card C Eden trade-down — directly targets game 2's conversion
   failure; scout3's own suggested first card.
5. **Watch note (not a priority, not a blocker):** depth-8 anomaly —
   NOT REPRODUCED by master on the same binary hash; re-open only on
   recurrence with returncode/stderr evidence (driver now records both).
6. **Closed — do not repeat:** positive passer bonuses (E5-a/a2/a3),
   blocked-passer zeroing (offline miss), blockade-aware passer tables
   (scout3 Card 3), E1 genes, E3 search-efficiency lines, check
   extensions / qsearch quiet checks (research-search §11: net-negative
   on its own Elo merits, independent of the withdrawn stack hypothesis).
