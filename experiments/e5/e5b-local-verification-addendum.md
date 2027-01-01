# E5-b local verification addendum — IMPLEMENTER-RECORDED

Source: local `/Users/thibaut/ws/morue-e5b/E5-LOG.md` lines 489–594, copied verbatim below this header. The tracked main log ends at line 487. A7 local verification is implementer-recorded, not an independent replication of the pookie screens. A8’s “PR #22 NOT merged” wording is stale historical publication status, superseded by merged PR #22 and the final main CSV/screen records. No audit or engine was rerun for this archival copy.

Source hashes supplied by the read-only audit: lines 489–558 `d34031742fb795f94dd6a1a206b03142aea06610f6ec81bb1a5c14498f51bdf4`; lines 511–543 `f5550c73f515dc3e65300a0b43bc4979cde69b1e087aa32845e956b63957bbdc`; lines 559–594 `c17660e0bb40d2520792bdc29c4c78fa3d3a45cf6979239e29eda4c9792f286e`.

---

## A7. Pookie screen round 1 result + gene-iteration variants (e5-b2, e5-b3)

### Screen data (pookie, full 46,553-position dev set; main canonical in parentheses)

| bucket | e5-b | main | delta |
|---|---|---|---|
| full dev | 136.5 | 138.6 | **-2.1cp (-1.5%)** — beyond the +0.5% band in the GOOD direction |
| equal (|label|<100) — pre-registered target | 104.8 | 107.3 | **-2.5cp (-2.3%)** — just SHORT of the -3% target |
| 100-500 | 216.5 | 216.4 | flat (+0.1) |
| >=500 | 516.0 | 515.8 | flat (+0.2) |
| >=20 pieces | 122.0 | 122.0 | flat |
| 10-19 pieces | 139.3 | 140.4 | -1.1 |
| <10 pieces (endgame) | 151.9 | 158.4 | **-6.5cp (-4.1%)** — big gain |
| rho / sign | 0.299 / 0.760 | 0.300 / 0.760 | flat |

Verdict: consistent improvement everywhere (no bucket regresses), but the
specific pre-registered target (equal bucket -3%) was just missed (-2.3%).
Per protocol the bar is NOT amended post-hoc; instead genes are iterated.
(For context: E5-a was rejected at +4.3% full-dev per main commit 4973875.)

### Variant branches produced for re-screening (both committed + pushed to origin)

**e5-b2** — worktree `/Users/thibaut/ws/morue-e5b2`, branch `e5-b2`,
commit **3b6f533** (from origin/main 033a3fd). Same signatures as e5-b
post-review-fix, but **OCB_SCALE gene 32 -> 50** (wrong-bishop 0,
lone-minor 0, RvM 64 unchanged; MAJOR-1 imminent-promotion gate
retained). Milder OCB scaling keeps more mid-range score, aiming to
push the equal bucket past -3%. Local verification: 148+4 tests pass,
clippy clean, all 31 pin FENs binary == independent Python reference
(gene 50), fuzz 1500 = 0 problems, bench d6 byte-identical vs
main-ref, oracles preserved (ocb_fire now cp45; 3 intended flags;
controls delta 0), self-play vs greedy 8W 0D 0L. Pins updated
hand-computed: ocb_fire 20->31, raw-300 boundary 75->117, 6th-rank
e6 31->48, black 3rd-rank e3 -32->-50, midrange control 31->48,
win-guard drawish ocb entry 20->31.

**e5-b3** — worktree `/Users/thibaut/ws/morue-e5b3`, branch `e5-b3`,
commit **f3036f1** (from origin/main 033a3fd). **ABLATION**: only the
theoretical-draw zeroing signatures stay active (KBvK/KNvK/KNNvK -> 0,
wrong-colored bishop + rook pawn -> 0); **OCB_SCALE = 128 and
ROOK_VS_MINOR_SCALE = 128** (= SCALE_ONE, identity; raw*128/128 == raw
exactly), so OCB and rook-vs-minor positions evaluate to raw. Purpose:
isolate which family drives the -1.5% full-dev gain. The zeroing
signatures are search-invisible per reviewer MINOR-1, so **if e5-b3
retains most of the gain, the gain is metric-only; if it drops, OCB/RvM
scaling does the work**. Local verification: 148+4 tests pass, clippy
clean, 30/30 pin FENs binary == reference (all OCB/RvM pins now equal
raw: ocb_fire 80, raw-300 boundary 300, raw-301 301, counterexamples
153/153/-153, e6 125, e7 150, black e2 -150, black e3 -130, KRvKB 160,
KRvKN 165, midrange control 125; zeroing pins unchanged at 0),
fuzz 1500 = 0 problems, bench d6 byte-identical vs main-ref, oracles:
KRK mate3 + stalemate cp0 preserved, 3 flagged cells all intended
zeroing effects (wb_draw -371, knnvk -672 + bestmove flip; every
must-match-ref control delta 0, incl. ocb_fire cp117 = ref and krvkb
cp163 = ref since OCB/RvM are off), self-play vs greedy 8W 0D 0L.

### Reading the re-screen (for the main agent)

- e5-b2 equal bucket < -3% and full dev still within band -> take gene 50.
- e5-b2 equal bucket still short -> the OCB gene is not the lever; look
  at the e5-b3 ablation decomposition before touching more genes.
- e5-b3 full dev ~ -1.5% (retains the gain) -> the gain is metric-only
  (zeroing signatures); OCB/RvM scaling contributes ~nothing on dev and
  could be dropped or kept for search quality only.
- e5-b3 full dev ~ 0 (gain gone) -> OCB/RvM scaling does the work;
  e5-b2's gene-50 result then says how much milder OCB is worth.
- All three branches edit src/eval.rs + src/main.rs on top of the same
  main (033a3fd); merging more than one will conflict in evaluate() and
  in the E5-b test module — pick ONE variant for merge, do not stack.

## A8. Pookie static screens of e5-b2 / e5-b3 (master CPU token, deterministic static only)

Screens run on pookie under explicit master token (static only, sequential, unique
detached worktrees `~/ws/token-e5-b2` @ 3b6f533 and `~/ws/token-e5-b3` @ f3036f1,
`CARGO_BUILD_JOBS=2`, `~/venv/bin/python ~/static_mae_precise.py --jobs 4`,
`~/data/sample_dev.tsv` md5 c69bf2733da4ad8d5a10c79da6a4b978 verified). No
search_eval/movetime/matches/heldout/other branches; token expired after both
screens. Full log + verdicts pushed as docs PR **#22** (branch `e5-b-local-screen`
@ 6b9d5ef, file `experiments/e5/e5b-variants-screen-log.md`) — NOT merged.

Exact results vs canonical main (138.613237 / 107.304463 / 216.371212 /
515.758142 / 122.018990 / 140.371551 / 158.429500, rho 0.299540, sign 0.759565):

| metric | e5-b2 (OCB 50) | e5-b3 (zeroing-only) |
|---|---|---|
| full | 136.645737 (−1.42%) | 137.584968 (−0.74%) |
| equal (target −3%) | 104.926081 (**−2.22% FAIL**) | 106.074561 (−1.15% FAIL) |
| 100–500 | 216.481602 (+0.05%) | 216.371212 (exact) |
| ≥500 | 515.932471 (+0.03%) | 515.758142 (exact) |
| ≥20pc | 122.018990 (exact) | 122.018990 (exact) |
| 10–19 | 139.439150 (−0.66%) | 140.371551 (exact) |
| <10 eg | 152.160081 (−3.96%) | 154.387876 (−2.55%) |
| rho | 0.299010 (−0.0005) | 0.299993 (+0.0005) |
| sign | 0.759565 (exact) | 0.759565 (exact) |

Verdicts: **e5-b2 FAILs the pre-registered equal-bucket −3% target** (−2.22%);
all guard bands pass; gene 50 marginally worse than gene 32 on every improved
bucket → raise-gene hypothesis refuted. **e5-b3 ablation answered**: zeroing
signatures alone retain ~half the gain → the gain is NOT metric-only; OCB/RvM
scaling (search-visible) does the other half (caveats: round-1 gene-32 numbers
rounded; b3 bundles search-invisible KBvK/KNvK with search-visible WB/KNNvK
zeroing). Batch conclusion: no target-passing candidate; best remains e5-b @
gene 32 (−2.3% rounded). Exact-zero buckets (b3: 100–500/≥500/≥20pc/10–19
bit-identical to canonical) confirm the signatures fire only in the endgame
bucket — pipeline sanity. Mac temp worktrees morue-screen-b2/b3 were built but
never used (Mac stayed throttled); removed after the pookie screens.
