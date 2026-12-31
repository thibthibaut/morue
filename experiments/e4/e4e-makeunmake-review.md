# E4-e REVIEW — make/unmake with undo info + legality-path optimization

- **Reviewer:** adversarial independent reviewer (local only; read-only on source; no commit/push; no ssh to pookie)
- **Target:** `/Users/thibaut/ws/morue-e4e` @ HEAD 3c3eb35 + uncommitted diff (`src/board/mod.rs`, `src/main.rs` only)
- **Date:** 2026-12-31 (evening, siblings running concurrently — all timing numbers below are noise-flagged; fixed-depth identity numbers are contention-immune)
- **Implementer log under review:** `E4-LOG.md` (byte-identical to archived `experiments/e4/e4e-makeunmake-implementer-log.md` in main @ 3c102ad)

---

## VERDICT: **SAFE TO MERGE** (code) — with one process action required before the merge is recorded as rule-compliant

**Confidence:** HIGH on correctness/semantics preservation (independently reproduced by byte-identity fuzzing old-vs-new board code over ~350M perft nodes, 190 playout digests, 359k make/unmake round trips, and a d5–d8 identity sweep vs the reference binary — all clean). MEDIUM-HIGH on the timing magnitude (my interleaved best-of-5 at d7 under sibling load: TOTAL ratio **0.730** vs claimed 0.739; pookie must confirm on the quiet machine).

**Findings summary:** 0 BLOCKER · 1 MAJOR (process, not code — see F1) · 3 MINOR · 2 NIT. No correctness defect found in the diff.

---

## 1. Scope & philosophy checks (all PASS)

- `git diff --name-only`: `src/board/mod.rs`, `src/main.rs` only. `eval.rs`, `search.rs`, `uci.rs`, `tt.rs`, `tests/uci_cli.rs`, `tools/` **untouched** — matches log §7. `make_null_move` has **0 diff lines** (verified). `src/main.rs` diff is **additions-only** (99 +, 0 −): pre-existing tests/oracles untouched.
- `piece/mod.rs`, `moves.rs`, `zobrist.rs` byte-identical to HEAD (verified by diff) — pseudo-legal movegen and Zobrist tables unchanged; the diff is confined to move *application* and the *legality filter*.
- No new `unwrap`/`expect`/`panic!`/`assert!` in non-test code (diff grep + `clippy` deny lints, exit 0, 0 warnings). The two pre-existing castling `assert!`s are preserved verbatim at `src/board/mod.rs:559,570` (log claim verified).
- Array board preserved; no bitboards; no new tables; tests added in `src/main.rs` per repo convention. `size_of::<Board>() = 160` bytes exactly as the log claims (measured; `Undo` = 56 bytes).
- `cargo test --release`: **141 passed, 6 ignored, 0 failed** + **4 passed** in `tests/uci_cli.rs` — matches log exactly (139 pre-existing + 2 new + 6 pre-existing ignored = 147 `#[test]`). All 6 ignored deep perft oracles pass when run explicitly (`--ignored`): incl. kiwipete d4 = 4,085,603 with full stats (captures/ep/castles/promotions/checks/discovery/double/checkmates). Debug `cargo test` also 141+4 (log claim verified). `cargo clippy --release --all-targets`: clean.

## 2. Pre-registration status — **F1 (MAJOR, process)**

**E4-e is not pre-registered in `BASELINE_E4.md`.** That file pre-registers only E4-a (PVS), E4-b (history), E4-c (SEE); no E4-d/E4-e entry exists there or in `BASELINE_E3.md`, `PLAN.md`, `METRICS.md`, `experiments.jsonl`, or the E4 research reports (exhaustive grep, incl. main @ af20602). The E3 §3 acceptance rule incorporated by reference into E4 conditions KEEP on "(d) target metric improvement **as specified per hypothesis**" — for E4-e no such pre-registered target exists, so criterion (d) cannot be evaluated as written.

Mitigating context (stated for fairness): (i) the idea and its expected magnitude were documented **before implementation** in `EXPERIMENTS.md`'s ranked lever list — "#3 cheaper legality check (pieces-only scratch make/unmake, ~15–25%)" (commit "Log perf analysis: move gen is 92% of search time…", 2026-12-31 14:40, i.e. hours before the E4-e worktree existed; measured −21% stage-2 / −26% final sits inside the predicted range, which materially reduces the cherry-picking risk pre-registration exists to guard against); (ii) the main agent already tracks E4-e as an "E4 winner" pending pookie gates (`BASELINE_E5.md:78`); (iii) the sibling e4b review also flagged the gap. **Required action:** log an amendment (A5-style, like A1–A4) formalizing E4-d/E4-e scope, targets and guards before recording this merge as rule-compliant. This is a paper-trail gap, not a code defect; every general guard (a/b/c/e/f) passes.

## 3. Claim-by-claim reproduction (implementer numbers vs my independent runs)

| Claim | Implementer | My reproduction | Status |
|---|---|---|---|
| Tests 141+4, 6 ignored pass, clippy 0 warnings, debug tests pass | §7 | 141+4 / 6 ignored all pass / clippy exit 0 / debug 141+4 | **exact match** |
| Identity d5–d8, all 7 positions, vs reference binary | §1, §6 | d5, d6, d7, d8 all byte-identical depth/nodes/score/bestmove (own sweep, `tools/search_eval.py bench`) | **exact match** |
| −26% time, best-of-5 interleaved median, TOTAL 0.739 @d7 | §6 | own best-of-5 interleaved @d7: TOTAL **0.730**, median-of-medians 0.770 (impl 0.772); per-position 0.60–0.78 on the five measurable positions | **reproduced** (noise-flagged: siblings running) |
| Stage-3 traversal make/unmake null (1.000/0.994) → revert | §4 | own A/B of preserved binaries `moruesec-stage2-final` vs `moruesec-stage3` @d6 best-of-3: TOTAL 0.988, median-of-medians **1.000**, identity OK | **reproduced** — revert decision sound |
| Stage-2b pieces-only make ~5% (0.946/0.943) | §5 | own A/B `moruesec-stage2` (pre-2b) vs current binary @d7 best-of-3: TOTAL **0.940**, median 0.947, identity OK | **reproduced** |
| Perft green | §7 | cargo perft oracles + own old-vs-new perft battery (below) | **reproduced** |
| "160-byte Board clone" | §4 | `size_of::<Board>() = 160` | **exact match** |
| bench5.py protocol = interleaved best-of-N + identity check across ALL runs of BOTH engines | §1 | read `experiments/e4/bench5.py`: implements exactly that; all raw `bench-*.txt` files show `identity … OK` and their tables match the log's numbers | **verified, no cherry-picking found** (all sessions reported: 3× stage-2, 2× stage-2b, 2× stage-3, final; short positions honestly flagged) |

## 4. Deep traces (task items a–f)

### (a) Zobrist/key correctness — PASS, extensively fuzzed
`make_move` is now `clone + make_move_inplace::<true>` (`src/board/mod.rs:467-470`); I verified line-by-line that the incremental key update sequence is **identical** to the original `make_move` (XOR-out piece/castling/ep/captured → place → XOR-in placed → ep-pawn out → rook out/in → rights re-XOR → ep re-XOR → counters → turn → `SIDE_KEY`), including the subtle orderings: `is_castling`/`is_en_passant` are evaluated on the pre-mutation board in both versions; the fullmove increment tests the pre-flip turn in both.

Empirical (my `/tmp/e4e_fuzz` harness, original HEAD board code vs worktree board code compiled side by side):
- **359,419 full make/unmake round trips** across 11,365 random plies (4 start FENs incl. kiwipete/promo-rich/castling-rich): made board FEN+key == clone-based `make_move`; made key == fresh `compute_key`; unmake restores **exact** pre-make FEN+key. **359,419 pieces-only round trips**: key untouched throughout, exact restore.
- **1,140 twenty-deep make chains** unmade in reverse order, with `key == compute_key` asserted at every chain depth — all exact.
- 190 deterministic playout digests (per-ply mix of key, FEN hash, pseudo/legal/capture move lists, chosen move; legal-choice and pseudo-legal-choice batches) — **byte-identical old vs new**, with coverage counters confirming castling (34+9), en passant (3), promotions (183+19) exercised in random play, plus 16 scripted sequences forcing castling both sides/colors, ep captures both colors, the illegal-ep-pin position, promotions ±capture both colors, rook-capture-drops-rights.
- Pre-existing oracles (untouched) additionally pin the key: `test_zobrist_random_playouts` (400 plies vs `compute_key`), `test_zobrist_incremental` (castling/ep/promo/rook-capture cases), `test_zobrist_transposition` (repetition-relevant key equality), `test_null_move_key` — all green in my runs.

**Consequence for TT/repetition:** `board.key()` exactness after make/unmake is what TT probe/store and path-repetition detection (`search.rs:105,182,189,268,296,401,478`) depend on; search.rs is untouched and the key semantics are proven preserved, so TT bound flags, mate-score normalization (tt.rs untouched) and draw detection are unaffected.

### (b) Undo struct completeness — PASS
`Undo` (`src/board/mod.rs:26-41`) saves: moved piece, captured piece, ep square + ep piece, rook from/to + both rook-square prior contents, both castling-rights structs, en passant field, halfmove clock, fullmove number, key, turn — i.e. **every `Board` field** (Board has no king-square cache field; `king_square` is a scan). Write/read set analysis: make touches {start, target, ep_square, rook_from, rook_to}; unmake restores exactly that set (`src/board/mod.rs:630-657`); the squares are mutually disjoint for any real move (ep and castling are pawn-vs-king exclusive; rook squares start±1/±3/∓4 never coincide with start/target start±2), so restoration is order-independent and exact. No-op move (no piece on start) returns early in both make and unmake — identical to the original's early-return clone. Edge cases verified empirically incl. castling with no rook on the rook square (invalid FEN): saved `rook_*_piece = None` restores as no-op writes, matching the original's `if let Some(rook)` skip.

### (c) Legality-path scratch-clone approach — PASS (incl. the king-cache scan-order claim)
`generate_legal_moves_inplace` (`src/board/mod.rs:203-218`) / `generate_legal_captures_inplace` (`:230-245`): one scratch clone per call (in the public wrappers `:194-197`, `:222-225`), per-move `make_move_inplace::<false>`/`unmake_move::<false>` (`:279,289`), mover's king square cached once per call (`:213,240`), king moves re-scan post-make (`:269-277`).
- **Aliasing/state leakage:** none possible — each move is made and unmade before the next filter iteration; my fuzz asserts the scratch board's FEN+key are unchanged after every gen call (11,374 checks) and old-vs-new legal/capture move lists are byte-identical (order-sensitive) on 19 targeted FENs + ~11k random positions + 46 random perft-d4 positions.
- **King-cache exactness:** for non-king moves the mover's king set is untouched by the move (pseudo-legal moves never target own pieces), so the pre-move first-in-scan-order king square equals the post-move scan — exact. For king moves the code re-scans post-make, matching the original's post-make scan even in multi-king invalid FENs where scan order changes. I tested this **directly** with multi-king FENs (`7k/8/8/8/8/8/8/2K1K2R w - - 0 1` etc.) and kingless-side FENs: old and new legal-move lists identical in every case. The log's claim "exact everywhere" is accurate.
- **Castling legality:** transit-square checks on the pre-move board (`:256-263`) are character-identical to the original `is_legal_move`; destination checked on the post-make board like any move. The pieces-only make still performs the ep-pawn removal and the castling rook move (both outside the `FULL` guard) — required for discovered-check legality — verified via the illegal-ep-pin FEN (`7k/8/8/KPp4r/8/8/8/8 w - c6 0 1`: bxc6 e.p. correctly excluded) and castling out-of/through/into-check FENs, old-vs-new identical, plus CPW perft position 3 (ep/pin-rich) at d5 = 674,624 on both code versions.
- **Filter-order equivalence** in `generate_legal_captures_inplace` (collect captures first, then legality-filter, vs the original's interleaved filter chain): both preserve relative order and each predicate is evaluated on the pristine board — proven equivalent by the byte-identical capture-list digests.

### (d) Pieces-only const-generic make — PASS (confinement verified)
`make_move_inplace<const FULL: bool>` (`:485`) / `unmake_move<const FULL: bool>` (`:630`): `FULL=false` skips exactly the Zobrist key XORs, castling-rights updates, en-passant field update, counters and turn flip; piece placement (incl. promotion placement, ep-pawn removal, castling rook move) is shared. **Caller census (grep over all of `src/`):** `::<false>` is used ONLY in `is_legal_move_inplace` (`:279,289`); `::<true>` only in the `make_move` wrapper (`:469`) and tests. `is_legal_move_inplace` reads only piece placement afterwards (`attackers_to`/`king_square`/`is_square_attacked` read `pieces` + explicit color args — verified they never read `turn`/`en_passant`/rights/counters), so the un-flipped turn and stale fields during the check window are never observed. One shared monomorphized implementation — no duplicated move logic. No other caller needs full fields from the pieces-only path.

### (e) Perft byte-identity at depth 4–5 (and beyond) — PASS, measured myself
Old-code vs new-code perft, byte-identical node counts, **and** both anchored to CPW/python-chess ground truth: startpos d4/d5/**d6** = 197,281 / 4,865,609 / 119,060,324; kiwipete d3/d4/**d5** = 97,862 / 4,085,603 / 193,690,690; pos3 d4/d5 = 43,238 / 674,624; pos4 d3/d4/d5 = 9,467 / 422,333 / 15,833,292; pos5 d3/d4 = 62,379 / 2,103,487; pos6 d3/d4 = 89,890 / 3,894,594; plus 19 edge FENs at d2–d4 (ep pins, castling-through-check, promotions, multi-king, kingless) and **46 random midgame positions at d4** — all identical old vs new. ~350M nodes per side. The full battery output diff between the original-code binary and the candidate-code binary is **empty except the two lines of the new-only fuzz section**.

### (f) Honest null result on traversal make/unmake — PASS (measurement sound; artifact caveat → F2)
The protocol is real: `bench5.py` interleaves ref/cand run pairs and verifies identity across all runs of both engines; the raw `bench-stage3-vs-stage2.txt` shows TOTAL 0.994 / median-of-medians 1.000 with identity OK. I independently re-ran the preserved binaries (`moruesec-stage2-final` vs `moruesec-stage3`, d6, best-of-3 interleaved): TOTAL 0.988, median-of-medians **1.000**, identity OK — the null reproduces, so accepting the revert (smaller diff, less merge surface with e4a/e4b/e4d which all edit `negamax`) is sound. The stated reason (160-byte clone is cheap next to make/unmake work) is consistent with `EXPERIMENTS.md`'s earlier measurement "copy-make in the tree walk (1%, 29ns — fine)".

## 5. Findings register

**BLOCKER:** none.

**MAJOR:**
- **F1 (process, not code):** E4-e has no pre-registered target/guards in `BASELINE_E4.md` (only E4-a/b/c are registered; exhaustive search found no E4-d/e registration anywhere pre-batch). Acceptance criterion (d) of the E3 §3 rule (incorporated by reference) cannot be evaluated as written. *Action:* main agent logs an amendment formalizing E4-d/E4-e before recording the merge as rule-compliant. Mitigants: idea + expected magnitude (~15–25%) pre-documented in `EXPERIMENTS.md` lever list at 14:40 before implementation; main agent already tracks E4-e as an E4 winner (`BASELINE_E5.md:78`); all general guards pass; every implementer number independently reproduced (§3) — no cherry-picking detected.

**MINOR:**
- **F2:** The preserved stage-3 artifact `experiments/e4/search-stage3.rs` **does not compile against the final tree**: it calls `make_move_inplace(&m)`/`unmake_move(&m, &undo)` without the const generic (lines 194, 198, 305, 309, 412, 416 — E0284) and references `make_null_move_inplace`/`unmake_null_move` (line 275+) which exist in **no** preserved artifact (the stage-3-era `board/mod.rs` changes were not saved). The log §4/§8 offer to "re-test on the quiet remote machine" is therefore only actionable at **binary** level (binaries are preserved; I re-ran them, §4f). *Action:* either also preserve the stage-3 board/mod.rs or annotate the file as "search.rs only, needs `::<true>` + null-move helpers ported".
- **F3:** The two new tests' *equivalence* asserts are partially **circular** post-refactor: `test_make_unmake_round_trip` compares `make_move_inplace::<true>` against `board.make_move` (`src/main.rs:2243-2253`), but `make_move` is now defined as clone+`make_move_inplace::<true>` (`src/board/mod.rs:467-470`); `test_inplace_legal_gen_matches_clone_based` compares `generate_legal_moves_inplace` against the public wrapper (`src/main.rs:2305-2317`), but the wrapper delegates to the same inplace code (`:194-197`). A semantic drift in the legality predicate or key update would move both sides together and **not** be caught by these asserts. The non-circular parts have real teeth (unmake restores pre-make FEN+key; board untouched after gen; pieces-only mode never touches the key), and the suite-level safety net against semantic drift is the **pre-existing** oracles — CPW perft values (extremely sensitive to legality semantics), `compute_key` playout oracles, transposition test — all green in my runs, plus my independent old-vs-new byte-identity fuzz (§4). *Action (optional):* reword the test comments/log claim ("matches clone-based make_move" → "matches the public wrapper") or add one anchor against an independent reference (e.g. a python-chess-derived divide table).
- **F4:** Stage-2b (pieces-only make) is kept at ~5–6% total — below the 10% vs-reference noise threshold the mission set. The implementer flagged this honestly and offered the minimal-diff fallback (drop the const generic). My independent A/B reproduced the effect (0.940, §3), so the evidence is real, but it rests on interleaved A/B resolution rather than the vs-reference threshold. *Action:* main agent decision; both options are safe (the const generic is semantics-preserving either way, proven by the round-trip fuzz for both `FULL` modes).

**NIT:**
- **F5:** `experiments/e4/` holds ~1.9 MB of untracked binaries (`moruesec-stage2/-final/-stage3`) plus `sample` profiles. If the main agent commits the worktree wholesale these get swept in; the E3 archive pattern committed `.md` logs only. Commit selectively.
- **F6:** `krk`/`pawn_endgame` bench positions run 10–20 ms; their time ratios are quantization noise (raw files show 0.500/2.000 swings). The final table flags them "too short to measure"; `bench-stage3-vs-stage2.txt` shows 2.000 ratios without remark. Cosmetic; exclude both from any ratio aggregation (bench5.py's median-of-medians already dilutes them).

Checked and cleared (no finding): start==target degenerate moves (pre-existing behavior, identical old/new, unreachable from the generator); no-op moves in the legality path (identical old/new); castling asserts reachable only from generator-emitted moves (rook presence gated in `generate_castling_moves`); stop paths / MAX_PLY / null-move / draw rules / ucinewgame reset (search.rs, uci.rs, tt.rs untouched; e4e introduces **no new persistent state** — nothing new to reset on `ucinewgame`; the UCI worker clones the board per search, so the in-place scratch never escapes a call); test count arithmetic 139+2+6=147 (exact).

## 6. Merge risk (sibling diffs read, not touched)

| Sibling | Files touched | Textual conflict with e4e | Semantic interaction |
|---|---|---|---|
| e4a (PVS) | `src/search.rs` only (+32/−1, uncommitted) | none | composes cleanly (e4e is identity-preserving); re-bench combination per pre-reg |
| e4b (history) | `src/main.rs` (+134, hunk @2759), `src/search.rs`, `src/uci.rs` — **committed** b7cbec9 (violates no-commit rule; main agent aware) | unlikely: e4e's main.rs hunk is @2220, different region | history ordering on top of e4e's order-preserving gen — fine; re-bench |
| e4c (SEE) | `src/board/mod.rs` (hunks @ orig lines 228–338: `attackers_to`/`first_piece_on_ray` → free fn `attackers_to_in`; @649+: new free fns), `src/main.rs`, `src/search.rs`, new `src/see.rs` — **committed** ff07b10 | likely auto-merge clean: e4e's board hunks (@17–22, 163–208, 376–422, 430–485) do **not overlap** e4c's | **watch this one:** e4c rewrites the attack detection that e4e's new legality path calls (`is_square_attacked` → `attackers_to` → `attackers_to_in`). Combination must re-run perft + d5–d8 identity before merge (pre-reg already requires combination re-bench) |
| e4d (futility) | `src/main.rs` (+21, hunk @1713), `src/search.rs` (uncommitted) | unlikely (different main.rs region) | re-bench combination |

All siblings append tests in `src/main.rs` at distinct locations — probable clean auto-merge, but run the full suite after any combination merge.

## 7. What the pookie @200ms gate must check

1. **`search_mae_200ms` / `search_spearman_200ms` / `search_sign_200ms`** vs a fresh main reference (standard reset-per-position, plus `--no-reset` auxiliary): expect **no regression** — fixed-depth nodes/scores are byte-identical (verified locally at d5–d8), so at equal movetime e4e reaches equal-or-deeper depth. Apply the amendment-A4 SE-based noise band.
2. **`gate_sf1800_200ms` and `gate_sf2500_200ms` winrates**, self-contained A/B vs fresh main reference blocks in the same session, two-proportion z-test (E3 §3(e), p>0.05 = no significant regression). Expect neutral-to-positive (same nodes at fixed depth ⇒ more depth at fixed time).
3. **`bench_nps_100ms` on the quiet machine:** expect ≈ **+30–35% nps** (inverse of the 0.73–0.74 fixed-depth time ratio I reproduced). `bench_nodes_d8` must be **unchanged** (contention-immune; verified identical locally).
4. **Combination re-bench** if merged together with e4a/e4b/e4c/e4d — mandatory per pre-registration, and specifically required for **e4c** (rewrites attack detection used by the new legality path): re-run perft oracles + the d5–d8 identity sweep on the combined tree.
5. Cheap re-verifications (all untouched code, but gate hygiene): `tests/uci_cli.rs` stop/new-game tests (passed in my run), `ucinewgame` TT clear, and one `go movetime 200` + `stop` spot-check with the standard sleep pattern.

## 8. Methods appendix (reproducibility)

- **Identity sweep:** `tools/search_eval.py bench --engine <ref|e4e> --depth {5,6,7,8}` on all 7 `BENCH_POSITIONS`; compared columns name/depth/nodes/score/bestmove (nps/time excluded). All four depths identical.
- **Timing:** `experiments/e4/bench5.py --ref /Users/thibaut/ws/morue-main-ref/moruesec --cand target/release/moruesec --depth 7 --runs 5` (my run: TOTAL 0.730); stage-3 null: same tool, `--ref experiments/e4/moruesec-stage2-final --cand experiments/e4/moruesec-stage3 --depth 6 --runs 3` (0.988/1.000); stage-2b: `--ref experiments/e4/moruesec-stage2 --cand target/release/moruesec --depth 7 --runs 3` (0.940). All under sibling load — noise-flagged, interleaved protocol.
- **Old-vs-new byte-identity fuzz:** `/tmp/e4e_fuzz` — two binaries (`orig`, `new`) compiled from `git show HEAD:src/board/*` vs the worktree `src/board/*`, sharing one deterministic battery (known-value perfts, 19 edge FENs incl. multi-king/kingless, 16 scripted special-move sequences, 190 LCG playout digests, 46 random perft-d4 positions); outputs diffed byte-for-byte (clean except the new-only section). The `new` binary additionally ran the inplace fuzz: 359,419 full + 359,419 pieces-only make/unmake round trips, 11,374 inplace-gen equivalence + board-untouched checks, 1,140 twenty-deep chains, with `key == compute_key` asserted on every made board. All passed. Harness sources in `/tmp/e4e_fuzz` (rebuild: copy `src/board` from the two revisions, `cargo build --release`; no worktree files were modified — all scratch work lived in `/tmp`).
- **Static traces:** full read of old vs new `src/board/mod.rs` (make/unmake key-update ordering, Undo field coverage, square-disjointness of the restore set, FULL-gating), caller census of `::<false>`/`::<true>`, hunk-level overlap analysis of all sibling diffs.

---

*Review written to `E4-REVIEW.md` (the one file this reviewer was permitted to create). No source files modified; no commit, no push; nothing outside the worktree touched except read-only reads of sibling diffs and /tmp scratch builds.*
