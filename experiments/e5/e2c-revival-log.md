# E2-c revival — implementer log

Re-base of the preserved E2-c experiment (doubled + isolated pawn
structure penalties) onto current main. Worktree
`/Users/thibaut/ws/morue-e2cr`, branch `e2-c-revival` (from main
@44e9c2e). Original diff: `/tmp/e2c_diff.patch` (169 lines). Local
machine only; nothing committed or pushed.

## Provenance / why revived

E2-c was measured in the E2 batch against the post-H1 base: full dev
static MAE **138.5 -> 137.6 (−0.65%)**, Spearman 0.301, sign 0.756,
all no-regression checks passed — but it was reverted because it
failed the old over-strict pre-registered bars (EXPERIMENTS.md E2
table: "FAIL both bars (sim-proven) … revert per rule"). Under the
current H1-style acceptance rule (BASELINE_E3.md §3) and the canonical
panel (METRICS.md) it is a KEEP candidate. Current main has since
gained E2-a (bishop pair +40, eval.rs) and E3-perf (search only), so
the preserved diff needed a manual re-base.

## Merge report

`git apply /tmp/e2c_diff.patch` **failed on both files** (context
mismatch: E2-a added bishop-counting lines inside `evaluate` and the
bishop-pair block after the impl). Applied manually, hunk by hunk:

- **src/eval.rs**
  - `let mut score = 0;` → `let mut score = pawn_structure_score(board);`
    (applied cleanly as a one-line change).
  - Pawn-structure block (`pawn_structure_score`, `structure_penalty`,
    `DOUBLED_PAWN_PENALTY = 20`, `ISOLATED_PAWN_PENALTY = 8`) inserted
    verbatim between the `impl Evaluate` block and the E2-a
    bishop-pair block. **Constants kept exactly as in the patch — no
    retuning** (retuning is a separate experiment).
  - **Both terms preserved**: the score now starts from
    `pawn_structure_score(board)`, accumulates material + piece-square
    tables, and still ends with `score + bishop_pair_bonus(...)`
    (E2-a untouched, `BISHOP_PAIR_BONUS = 40` intact). Struct comment
    updated to name all three terms.
- **src/main.rs**
  - 3 pawn-structure FENs added to `test_eval_mirror_symmetry`
    (doubled, tripled+isolated, three isolated pawns), inserted after
    the asymmetric-kings FEN, before the E2-a bishop-pair FENs.
  - The patch's two new test functions (`test_eval_doubled_pawns`,
    `test_eval_isolated_pawns`) inserted verbatim after
    `test_eval_promotion`. Coverage: doubled pawns, tripled pawns on
    one file (3 on a file), doubled+isolated composition, isolated
    pawns, connected pawns NOT isolated, lone-pawn exemption (K+P vs K
    not penalized), black mirrors.

## Mirror symmetry

The term is color-symmetric by construction: file counts use
`square % 8`, which a vertical color mirror preserves, so mirroring
swaps `white_files`/`black_files` and negates
`structure_penalty(black) − structure_penalty(white)`. Verified
empirically three ways: (a) `test_eval_mirror_symmetry` now includes
the 3 pawn-structure FENs and passes; (b) explicit black-mirror
asserts in both new tests (−290, −199); (c) all pre-existing
symmetry tests (`test_eval_startpos_is_zero`,
`test_color_mirror_symmetry`, bishop-pair mirrors) still pass.

## Tests and clippy

- `cargo test --release`: **141 passed, 0 failed, 6 ignored** +
  **4/4** in `tests/uci_cli.rs` (baseline at E4a was 139 + 4; +2 new
  tests). First run after the merge — green.
- `cargo clippy --release --all-targets`: **clean** (0 warnings).
- **Pinned values: ZERO needed updating.** Every existing pin was
  hand-checked against the new term and legitimately unchanged:
  - No-pawn positions (material, castling, bishop-pair, all king
    taper/endgame pins, mate searches, KRK): term is 0.
  - Lone-pawn positions (piece-values P b3/a2, promotion c7/c2,
    capture, en passant, turn-independence, pawn_endgame bench): the
    `total >= 2` guard exempts them — term is 0.
  - Symmetric/full structures (startpos, 1. e4, 1. e4 e5, Ruy Lopez
    quiet middlegame — verified file-by-file: one pawn per file, no
    isolated): term is 0.
  - Stalemate-oracle search pins (`test_search_stalemate_at_horizon_*`,
    `test_search_time_stop_*`): pinned score is the terminal 0, not an
    eval; Kf7! remains best (see oracles below).
  - The patch's new-test values (290/246/164/199/215/271/90 and
    mirrors) were re-derived by hand against the CURRENT tables
    (unchanged since post-H1; no bishops in those FENs, so E2-a does
    not interact) and match exactly.

## Bench d6 vs reference (fixed depth, deterministic)

Reference: `/Users/thibaut/ws/morue-main-ref/moruesec`. Protocol:
`uv run --with python-chess tools/search_eval.py bench --engine <bin>
--depth 6`. **Identity check first**: a fresh build of the unmodified
worktree (stash → build → pop) is **byte-identical to the reference on
all 7 positions** (nodes, scores, bestmoves) — so the reference equals
current main and all deltas below are attributable to E2-c alone.

| position | ref score | E2-c score | Δcp | ref bestmove | E2-c bestmove | flip |
|---|---|---|---|---|---|---|
| startpos | cp 0 | cp 0 | 0 | b1c3 | b1c3 | no |
| kiwipete | cp 70 | cp 65 | −5 | e2a6 | e2a6 | no |
| bookexit1 | cp 35 | cp 40 | +5 | d4b3 | d4b3 | no |
| bookexit2 | cp −15 | cp −15 | 0 | b1c3 | b1c3 | no |
| krk | mate 3 | mate 3 | 0 | e2f3 | e2f3 | no |
| pawn_endgame | cp 95 | cp 95 | 0 | e2e3 | e2e3 | no |
| tactical | cp 5 | cp 0 | −5 | b1c3 | b1c3 | no |

**No |Δ| > 100 cp (max |Δ| = 5 cp); zero bestmove flips.** Node counts
moved slightly on pawn positions (expected: new leaf evals alter
ordering/cutoffs): startpos 63,444→63,265; kiwipete 780,305→783,104;
bookexit1 224,920→224,564; bookexit2 209,849→210,932; tactical
195,752→183,588. `krk` (no pawns) and `pawn_endgame` (lone pawn,
exempt) are **byte-identical including nodes** (15,438 / 2,311), as
predicted. (nps columns recorded in `target/bench_*_d6.txt`; nps is
contention-sensitive, nodes/scores at fixed depth are not.)

## Oracles (UCI sleep pattern, `go depth 6`)

`{ printf 'uci\nisready\nposition fen <FEN>\ngo depth 6\n'; sleep 10;
printf 'quit\n'; } | <bin> | grep -E '^info depth|^bestmove'`

- KRK `1R6/8/8/8/8/7k/4K3/8 w - - 0 1`: ref and E2-c **byte-identical** —
  stops at depth 5, `score mate 3 nodes 15438`, `bestmove e2f3`.
- Stalemate `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1`: ref and E2-c
  **byte-identical** — `info depth 6 score cp 0 nodes 974`,
  `bestmove e6f7` (Kf7! still found, still scores 0). Explained: no
  pawn move exists anywhere in this tree (all pawn pushes/captures
  blocked), so the pawn-structure delta (+28 cp static, hand-computed:
  White a5+h6 isolated ×2 = −16; Black a7+a6 doubled+isolated and h7
  isolated = +44; net +28) is invariant across all leaves and changes
  no comparison.

## Self-play vs greedy

`tools/match.py --engine target/moruesec-e2c --opponent greedy --games 8`
(movetime 100 ms, seed 42): **8W 0D 0L 0E, 100%**, all wins by
checkmate (19–43 plies), 4W/4B split. Matches the baseline pattern
(E4a reference: 8W 0D 0L). No engine faults.

## Pending — static MAE target (main agent's pookie screen)

Not measured here (movetime/static-panel runs belong to the exclusive
pookie window per METRICS.md rules). The KEEP case rests on the
original E2-c measurement (full dev static MAE 138.5 → 137.6, −0.65%,
all no-regression checks pass) re-confirmed on current main:
**target = full dev MAE improvement beyond the +0.5% band vs current
main's 138.6 dev baseline, with no bucket regression > +2%**, per the
H1-style rule (BASELINE_E3.md §3) on the canonical panel (METRICS.md
#1, `hl_measure.py mae --split dev`, full clean sample 46,553).
Slow-loop gates (search MAE @200 ms, SF gates) also remain for the
main agent. Local evidence above (tests, clippy, oracles unchanged,
d6 deltas ≤ 5 cp with no flips, 8/8 vs greedy) shows no regression
risk on the contention-immune checks.

## Diff summary

```
 src/eval.rs | 61 +++++++++++++++++++++++++++++++++++++++++++++++--
 src/main.rs | 75 +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 134 insertions(+), 2 deletions(-)
```

Uncommitted, in-worktree only, per experiment convention (diffs stay
uncommitted for combination experiments).
