# SCOUT REPORT round 3 — targeted at loss-analysis gaps

**Mission:** find concrete, source-cited techniques for the three eval gaps identified in `/Users/thibaut/ws/morue-analysis/ANALYSIS.md`:
- **(a) King danger / safe checks** — loss analysis shows 300–690 cp king-related eval errors; morue's MG king PST spans only ~80 cp and *rewards* unsafe squares (Kb1=+30); game 0 (Ke1 uncastled, queens on, morue 0.00 vs SF −64, then c4?? → −744); game 4 (black Kb5 advanced, morue −285 vs SF +286).
- **(b) Rook activity / openness / rook-behind-passer** — game 2 (Rc5?? vs Rc4!, swing 201, ROOK_TABLE flat ±5–10 cp, Rc4/Rc5 statically identical); game 11 (+160 vs +36, diff +124); top disagreement −608 cp on `4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8` (undervalues passer + rook activity).
- **(c) Endgame conversion / scale-up** — game 11 material overvaluation (+124 cp); −734 cp diff where morue counts material at face value while pieces are uncoordinated.

**License & evidence hygiene:** morue is AGPLv3. Source repos surveyed include no-license projects (zathras, Sirius, Voraxis — no LICENSE file, all-rights-reserved), GPL-licensed projects (Inanis), and MIT-licensed projects (rookie-chess-engine). This report describes mechanisms and published numeric parameters as *ideas*; external source code is paraphrased, not reproduced verbatim (one-line identifier-level references may appear with attribution). All weight values are **published foreign-scale / self-reported values from external projects — pre-registered pins only; re-derive or re-tune against morue's own measurement panel before any use**. External Elo/CCRL claims are author self-reports, not verified measurements, and are omitted where they could imply strength transfer.
**Novelty filter:** read `experiments/scout2.md`, `experiments/icca-scout.md`, `experiments/e4/e4-research-eval.md`, `BASELINE_E6.md`, `EXPERIMENTS.md`. Cards below are either new sources or new angles on previously-surveyed terms, explicitly flagged.
**Method:** read-only. Cloned 5 new repos (zathras, Sirius, rookie-chess-engine, bloodchess, tantabus) to /tmp/scout2, read eval source + published parameter values, fetched GitHub issues/PRs. No morue engine source touched. This file + a git branch/PR are the only writes.
**Date:** session date. All URLs verified fetchable during this session.

---

## 0. Executive summary

The loss analysis points at three specific eval gaps, and this round found **directly applicable techniques with published parameter values** for each:

- **(a) King danger:** **Sirius** (mcthouacbb/Sirius) has a safe-vs-unsafe check distinction with published parameter values (safe knight check +98 mg vs unsafe +17 mg — a 6× ratio), plus weak king ring, flank attacks, and pinned/discovered attacker penalties. (Sirius's queenless attack discount is deferred as duplicative — already covered by Voraxis/RIP in scout2.md.) **rookie-chess-engine** (MIT-licensed, C++20) has uncastled-king center-ray penalties (−70 mg) and ray-battery terms (−90 mg) with author-documented tuning history ("Run 34", "Games 5, 27 refutation" — self-reported, not independently verified). **zathras** (no license) documents Eden's exponential open-file king penalty (`−30 * 2^openFiles`) and uncastled center king penalty (−35 on d1/e1/f1).
- **(b) Rook activity:** **Sirius** has a 2×2×8 passed-pawn table indexed by [blocked][controlled][rank] and a `PASSER_SLIDER_BEHIND` table (enemy rook/queen behind your passer, negative by rank down to −95 eg). **rookie-chess-engine** has separate Tarrasch bonuses for friendly rook behind own passer (+15/+30) vs enemy rook behind your passer (−10/−20), plus king-distance escort terms. **RIP** has rook-open-file-attacks-king (+30) and attacks-queen (+27) targeting bonuses.
- **(c) Endgame conversion:** **zathras** merged the **Eden trade-down bonus** (PR #183): when ahead >105 cp in endgame, `bonus = (8000 − total_material) / 100` capped at 74 — the less material on board, the bigger the bonus, directly incentivizing trades when ahead. **Sirius** has a **complexity term** that scales the eval *up* in pawn-rich endgames (`COMPLEXITY_PAWN_ENDGAME = +123 eg`, `COMPLEXITY_PAWNS_BOTH_SIDES = +127 eg`). **bloodchess** recognizes permanently blocked positions and leaves only a small fraction of the score.

---

## 1. Experiment cards

### CARD 1 — Safe vs unsafe check distinction in king danger (gap a)

**Mechanism:** Count enemy check-giving squares split into **safe** (square not occupied by the attacker's own pieces AND not attacked by any defender, OR attacked twice by attacker but only weakly defended) vs **unsafe** (the complement). Safe checks are worth 3–6× more than unsafe checks. (A queenless discount was also present in the source but is **deferred as duplicative** — already covered by Voraxis/RIP in scout2.md.)

**Source:**
- Sirius `eval.cpp` lines 200–213 (safe/unsafe check counting) and `eval_constants.h` (weights; no-license repo, paraphrased):
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval.cpp
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval_constants.h
- RIP `eval_service.rs` `king_safety()` (same safe-check concept, 12-feature version):
  https://github.com/tam137/Rust-In-Pieces/blob/master/src/eval_service.rs

**Published parameter values (Sirius — foreign-scale, self-reported; re-derive before use):**

| term | mg | eg |
|---|---|---|
| SAFE_KNIGHT_CHECK | +98 | +1 |
| SAFE_BISHOP_CHECK | +66 | +15 |
| SAFE_ROOK_CHECK | +104 | +8 |
| SAFE_QUEEN_CHECK | +61 | +16 |
| UNSAFE_KNIGHT_CHECK | +17 | 0 |
| UNSAFE_BISHOP_CHECK | +29 | +5 |
| UNSAFE_ROOK_CHECK | +36 | +2 |
| UNSAFE_QUEEN_CHECK | +18 | +3 |
| QUEENLESS_ATTACK | −119 | +331 | **DEFERRED — duplicative** (queenless discount already covered by Voraxis `KING_QUEENLESS_DISCOUNT=65%` and RIP `king_safety_no_queen` in scout2.md) |

Sirius safe-square definition (prose paraphrase; no-license repo, not reproduced verbatim): a check-giving square is "safe" when it is not occupied by the attacker's own pieces (defender-occupied squares still count, allowing capture-checks) AND (it is not attacked by any defender OR it is attacked twice by the attacker but only weakly defended). "Weakly defended" means not attacked by any defender, or attacked by the defender's king but not by two or more defending pieces — king only; the source has no queen term.

**Expected bucket:** middlegame (≥20 pieces, 10–19 pieces). Directly targets game 0 (`3b1r1k/5q1P/2Qp2r1/3Pp3/8/P5p1/2P4R/1K5R w - - 0 29` — black Q+R+g3 storm vs Kb1, morue −150 vs SF −837, diff +687) and game 4 (black Kb5 advanced, diff −571). Loss-analysis bucket: white-king-exposed +387 (n=5), queens-on +206 vs queenless −147.

**Complexity on 64-array:** **Medium.** Check squares from king = precomputed knight-attack table + ray scans toward king square. Safe filter = for each candidate check square, test if any defender attacks it (one attack scan per candidate, or accumulate a defender attack map once per eval). The knight-safe-check subset is cheapest (fixed-offset table, ≤8 squares). Start with knight+queen safe checks only.

**Failure modes:**
- Safe-check count can be noisy at static depth (the check may be parried by a non-capture). Mitigation: start with small weights, pre-register small bars.
- Queenless discount can over-discount when the attacker has strong rook/bishop battery without queen. The queenless discount concept is **deferred as duplicative** — already covered by Voraxis and RIP in scout2.md. If revisited, note that Sirius published eg=+331 (positive!) — sign flip between mg/eg suggests the term captures different things in different phases. Test mg-only first.
- Do not conflate with E2-b's failed pawn shield — safe checks measure *attacking potential*, not structural weakness.

---

### CARD 2 — Uncastled king center-ray + ray-battery penalties (gap a)

**Mechanism:** Three targeted penalties for the specific king-exposure patterns in the loss analysis:
1. **Uncastled center ray:** king on d/e file (not castled), enemy rook/queen on the same open/semi-open file with clear ray to king → large penalty.
2. **Ray battery:** enemy rook/queen on an open file directly facing the king (any file) → penalty; on adjacent file → smaller penalty.
3. **Lethal flank battery:** flank battery + enemy advanced wedge pawn (rank 4/5 relative) near castled king → very large penalty (the "fishing pole" mating pattern).

**Source:**
- rookie-chess-engine `heuristic.cpp` `eval_king_safety_side()` lines 398–560:
  https://github.com/malikarpit/rookie-chess-engine/blob/main/src/eval/heuristic.cpp
- zathras issue #182 (Eden's original uncastled center king + exponential open-file penalties):
  https://github.com/nczempin/zathras/issues/182

**Published parameter values (rookie — foreign-scale, author-documented history, self-reported; re-derive before use):**

| term | mg | eg | note |
|---|---|---|---|
| W_KING_CENTER_RAY | −70 | −10 | uncastled king d/e file, enemy R/Q on open file |
| W_KING_CENTER_SEMI_RAY | −35 | −5 | semi-open version |
| W_KING_RAY_BATTERY | −90 | −15 | enemy R/Q on open file directly facing king |
| W_KING_FLANK_BATTERY | −30 | −5 | enemy heavy on adjacent file |
| W_KING_LETHAL_FLANK_BATTERY | −380 | −20 | flank battery + enemy wedge pawn rank 4/5 |
| W_KING_OPEN_FILE | −40 | −10 | open file near king |
| W_KING_SEMI_OPEN_FILE | −20 | −5 | semi-open file near king |
| W_UNCASTLED_PENALTY | +15 | 0 | lost castling rights without castling (note: positive = bonus for castling) |

zathras/Eden original: uncastled center king −35 on d1/e1/f1, −37 extra on c1/c8, −55 if king walks up; open-file penalty `−30 * 2^openFiles` (exponential in number of open files around king).

**Expected bucket:** middlegame (≥20 pieces). Directly targets game 0 (Ke1 uncastled, morue 0.00 vs SF −64; the c4?? move opened lines toward the uncastled king). Also game 4 (black Kb5 in center). The loss analysis H1 specifically calls for "king uncastled/in center while queens on" — this card is the concrete implementation.

**Complexity on 64-array:** **Low–Medium.** Uncastled center ray = check king file (d/e), scan file for enemy R/Q, check for blocking pieces (one ray scan). Ray battery = same scan on king's file + adjacent files. All are short ray walks reusing move-gen deltas. The wedge-pawn check is 2 square reads.

**Failure modes:**
- Over-penalizing king moves in the endgame — gate on phase (rookie uses `phase < 0.80–0.85`).
- The exponential open-file penalty (`2^openFiles`) can dominate — cap it or use rookie's flat per-file values instead.
- "Uncastled" detection needs castling-rights tracking; morue's Board may not expose this cheaply. Alternative: detect "king not on back-rank castled square (g1/c1/g8/c8)" as a proxy.

---

### CARD 3 — Blockade-aware passed-pawn table + rook-behind-passer (gap b)

**Mechanism:** Two coupled terms:
1. **Blockade-aware passer value:** a 2×2×8 table indexed by [stop-square blocked?][push-square enemy-controlled?][rank]. A passer that is blocked AND controlled is worth dramatically less (or negative) than a free passer. This is the missing negative term from scout2 idea #3, now with a full published table.
2. **Rook-behind-passer (Tarrasch, both directions):** friendly rook behind own passer → bonus; enemy rook/queen behind your passer → penalty (restraining). Scale by passer rank.

**Source:**
- Sirius `eval.cpp` `evaluatePassedPawns()` lines 266–310 + `eval_constants.h`:
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval.cpp
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval_constants.h
- rookie-chess-engine `heuristic.cpp` `eval_passed_pawns()` lines 1261–1420:
  https://github.com/malikarpit/rookie-chess-engine/blob/main/src/eval/heuristic.cpp

**Published parameter values (Sirius — foreign-scale, self-reported; re-derive before use):**

`PASSED_PAWN[blocked][controlled][rank]` (mg/eg, ranks 4–7 shown):

| blocked | controlled | rank 4 | rank 5 | rank 6 | rank 7 |
|---|---|---|---|---|---|
| no | no | −31/+26 | +22/+140 | +115/+229 | — |
| no | yes | −23/−43 | −3/−12 | +23/+61 | +59/+82 |
| yes | no | −25/−43 | −7/−9 | +21/+58 | +32/+44 |
| yes | yes | −26/−54 | −6/−25 | +8/+36 | +3/+7 |

`PASSER_SLIDER_BEHIND[rank]` (enemy R/Q behind your passer): mg {0,0,0,−27,−25,−26,+8,−95}, eg {0,0,0,−13,−28,−44,−95,0}.

**Published parameter values (rookie — foreign-scale, self-reported; re-derive before use):**

| term | mg | eg |
|---|---|---|
| W_ROOK_BEHIND_PASSED (friendly rook behind own passer) | +15 | +30 |
| W_ROOK_BLOCKS_PASSED (enemy rook behind your passer) | −10 | −20 |
| W_PASSED_BLOCKADED (stop square occupied by enemy) | −10 | −25 |
| W_PASSED_FREE_PATH (unobstructed path to promotion) | +10 | +35 |
| W_PASSED_KING_DIST (per unit enemy king far) | 0 | +8 |
| W_PASSED_OWN_KING_DIST (per unit friendly king close) | 0 | +8 |
| W_PASSED_UNESCORTED_PENALTY (7th-rank passer, king dist >2) | 0 | −10/unit |

**Expected bucket:** endgame (<10 pieces) and late middlegame. Directly targets game 2 (d6 passer decisive, Rc4! vs Rc5?? — the rook-behind-passer term would differentiate these), the −608 cp disagreement (`4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8` — white f6 passer + active rooks vs R+B, morue +48 vs SF +656), and the white-advanced-passer bucket (+248, n=67).

**Complexity on 64-array:** **Low–Medium.** Blocked/controlled check = one array read (stop square) + one attack scan. Rook-behind-passer = for each passer, walk its file backward looking for rooks (short ray scan). King-distance = Chebyshev arithmetic. All reuse existing move-gen deltas.

**Failure modes:**
- Double-counting with E5-a's passer terms (if E5-a is ever revived). The blockade-aware table *replaces* the flat rank bonus — do not stack them.
- Sirius PASSED_PAWN table has negative values for low ranks even when unblocked/uncontrolled (rank 4: −31 mg) — this reflects the author's fitted values, not a bug. Start from a monotonic approximation if uncomfortable.
- Rook-behind-passer may conflict with rook-open-file bonus (E2-d, failed) on the same rook — decide precedence.
- The enemy-slider-behind penalty (Sirius −95 eg at rank 7) is very large; test at half strength first.

---

### CARD 4 — Rook open-file targeting: attacks-king / attacks-queen bonus (gap b)

**Mechanism:** When a rook is on an open or semi-open file, add a bonus if the **enemy king** or **enemy queen** is also on that file. This prices *what the open file is good for*, not just that it exists. E2-d tried a flat open-file bonus and failed; this adds the targeting dimension that makes the term actionable.

**Source:**
- RIP `eval_service.rs` `white_rook()` lines 970–1080:
  https://github.com/tam137/Rust-In-Pieces/blob/master/src/eval_service.rs
- rookie-chess-engine `heuristic.cpp` (boosted open-file weights with documented tuning):
  https://github.com/malikarpit/rookie-chess-engine/blob/main/src/eval/heuristic.cpp
- Sirius `eval_terms.cpp` `evaluateRookOpen()`:
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval_terms.cpp

**Published parameter values (foreign-scale, self-reported; re-derive before use):**

| term | engine | mg | eg |
|---|---|---|---|
| rook open file (base) | RIP | +27 | +37 |
| rook open file (base) | rookie | +30 | +25 |
| rook open file (base) | Sirius | +29 | +2 |
| rook semi-open (base) | RIP | +21 | +26 |
| rook semi-open (base) | rookie | +15 | +15 |
| rook semi-open (base) | Sirius | +19 | −1 |
| rook open file attacks king | RIP | +30 | 0 |
| rook open file attacks queen | RIP | +27 | 0 |
| rook on 7th rank | rookie | +35 | +45 |
| rook on 7th + king cutoff on 8th | RIP | +20 | +20 |
| doubled rooks on 7th ("pigs") | RIP | +25 | +25 |
| doubled rooks on same file | RIP | +25 | +35 |

**Expected bucket:** middlegame and endgame. Directly targets game 2 (Rc4! activates the rook on the c-file toward the black king/pawns vs passive Rc5) and game 11 (white's active rooks vs morue's face-value material). The loss analysis H2 specifically calls for "rook on open file / 7th rank / behind own passed pawn."

**Complexity on 64-array:** **Low.** Per rook: determine file open/semi-open status (per-file pawn counts, O(1) with precomputed counts), then check if enemy king/queen is on the same file (two array scans or piece-list lookup). The 7th-rank and doubled-rook checks are trivial rank/file tests.

**Failure modes:**
- E2-d (flat rook open/semi-open) failed its bars. The hypothesis here is that *targeting* (king/queen on file) is the missing signal. If the base open-file bonus alone failed, adding targeting may not rescue it — pre-register accordingly and be ready to reject.
- Rook-on-7th can overvalue rooks that are actually trapped (rookie has W_TRAPPED_ROOK={150,150} as a counter-term).
- Doubled-rook bonus can conflict with the redundancy principle (ICCA scout #4: Kaufman's rook-pair penalty). Test independently.

---

### CARD 5 — Eden trade-down bonus: incentive to trade pieces when ahead (gap c)

**Mechanism:** When one side is ahead by more than ~105 cp in an endgame (both sides below an endgame material threshold), award a bonus to the leading side that **grows as total material decreases**: `bonus = (8000 − total_material) / 100`, capped at 74 cp. The less material on the board, the bigger the bonus — directly incentivizing the engine to trade pieces (not pawns) when ahead, which is the classic conversion technique.

**Source:**
- zathras `Evaluator.h` lines 530–545 (merged via PR #183):
  https://github.com/nczempin/zathras/blob/main/zathras_lib/src/Evaluator.h
- zathras issue #179 (original Eden formula documentation):
  https://github.com/nczempin/zathras/issues/179
- zathras PR #183 (merge):
  https://github.com/nczempin/zathras/pull/183

**Published formula (Eden, via zathras — math paraphrase, not source code):**

The trade-down bonus is a continuous function of total non-king material on the board. When one side leads by more than a threshold (author value: ~105 cp) and the position meets an endgame material gate, the leading side receives a bonus that *increases* as total material *decreases*. The author's parameterization, expressed mathematically:

> bonus = clamp( (C₁ − (M_white + M_black − C₂)) / C₃, 0, C₄ )

where M_white and M_black are the sides' material sums, and the author's published constants are C₁=8000, C₂=500, C₃=100, C₄=74. At high total material the bonus is small or zero; as pieces come off, the bonus grows toward the cap. The effect is a smooth incentive for the leading side to exchange pieces (not pawns) as the endgame progresses.

Attribution: formula and constants as published in zathras issue #179 and merged in PR #183, originating from the Eden engine. zathras has no LICENSE file (all-rights-reserved); this is a mathematical paraphrase for research purposes, not a code reproduction. Constants are author-chosen values for the author's material scale — **re-derive for morue's scale before use**.

At starting endgame material (~4000 cp total): bonus ≈ 45 cp. At bare-bones endgame (~1000 cp total): bonus ≈ 74 cp (capped).

**Expected bucket:** endgame (<10 pieces) and late middlegame. Directly targets game 2 (Rc4! forces ...Rxc4 Nxc4 — trading rooks while ahead with the d6 passer; the trade-down bonus would make this trade *more* attractive to morue) and game 11 (morue overvalued material +160 vs SF +36; the trade-down bonus partially corrects by making material advantages less "sticky"). The loss analysis H2 explicitly calls for "when ahead, prefer trades."

**Complexity on 64-array:** **Low.** One material sum (already computed for `game_phase`) + one comparison + one divide. Mirror-symmetric by construction (apply to whichever side is ahead).

**Failure modes:**
- Can incentivize trading into drawn endgames (e.g., trading into K+B vs K). Guard: exclude signatures covered by E5-b's drawish scales, or apply the trade-down bonus *before* drawish scaling so the scale zeroes it out.
- The 105 cp threshold and 74 cp cap are author-chosen for the author's material scale; re-derive for morue's scale (P100/N320/B330/R500/Q900).
- May conflict with RIP's `endgame_scale_drawish=4%` (scale to 4% when ahead with no pawns by ≤minor) — the two terms pull in opposite directions for pawnless endgames. Test independently.
- ICCA scout #4 mentioned "trade pieces, not pawns, when ahead" via Chess 4.5 material hashing — this is a different (continuous, no hash) mechanism, but the concept is related. Flag as partially covered.

---

### CARD 6 — Complexity scale-up: eval magnitude grows with pawn-structure complexity (gap c)

**Mechanism:** In the endgame, add a **complexity bonus** to the eval, signed by which side is ahead. The bonus grows with: total pawn count, pawns on both wings, and whether it's a pure pawn endgame. The effect is to **scale up** the eval magnitude in complex endgames (where the side ahead has more winning chances) and leave simple endgames alone. This is the opposite of drawish scaling — it amplifies rather than dampens.

**Source:**
- Sirius `eval.cpp` `evaluateComplexity()` lines 312–328:
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval.cpp
- Sirius `eval_constants.h` (weights):
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval_constants.h

**Published parameter values (Sirius — foreign-scale, self-reported; re-derive before use):**

| term | mg | eg |
|---|---|---|
| COMPLEXITY_PAWNS (per pawn) | 0 | +10 |
| COMPLEXITY_PAWNS_BOTH_SIDES (pawns on both wings) | 0 | +127 |
| COMPLEXITY_PAWN_ENDGAME (pure K+P endgame) | 0 | +123 |
| COMPLEXITY_OFFSET | 0 | −208 |

Application: `egSign * max(complexity.eg(), −|eval.eg|)` where `egSign = sign(eval.eg())`. The `max` guard prevents the complexity term from flipping the sign of the eval.

**Expected bucket:** endgame (<10 pieces), especially pawn endgames. Directly targets the game 11 pattern (morue +160 vs SF +36 — morue overvalues a simple material edge; in a *complex* pawn endgame the same material edge would be worth more, and in a *simple* one worth less). Also targets the −734 cp disagreement (material face-value vs dynamic equality). Complements scout2 idea #4 (RIP pawn-ending scale-up 182%) — Sirius uses an additive complexity term, RIP uses a multiplicative scale; test both.

**Complexity on 64-array:** **Low.** Pawn count (already computed), pawns-on-both-wings (two file-range checks), pure-pawn-endgame (material census, already built for E5-b). One signed add at eval exit.

**Failure modes:**
- Can amplify already-wrong evals in complex positions (garbage in, garbage out, louder). Guard: the `max(complexity, −|eval|)` clamp prevents sign flips but not magnitude errors.
- May conflict with material-magnitude scaling (scout2 idea #5, Alexandria/lemonate) which scales *down* in thin endgames. These pull in opposite directions — test independently, do not combine without evidence.
- The COMPLEXITY_OFFSET=−208 means simple endgames get a *negative* complexity (scale-down). This is intentional (simple endgames are drawish) but overlaps with E5-b's drawish scales.

---

### CARD 7 — Permanently blocked position recognition (gap c)

**Mechanism:** Detect positions where **every pawn is permanently blockaded** (each pawn faces an enemy pawn on its stop square) and **no piece of either side can ever reach an enemy pawn** (flood-fill over reachable squares). In such positions, extra material is nearly worthless — leave only a small fraction of the score (e.g., 1/8 or 1/16). This catches the "material up but position dead" pattern that caused the −734 cp disagreement.

**Source:**
- bloodchess `blocked.blood` (full implementation with flood-fill):
  https://github.com/Faltiy/bloodchess/blob/main/src/blocked.blood
- bloodchess `eval.blood` (integration: `if is_blocked(b) { return 0 }` for mobility, `unless_blocked` wrapper):
  https://github.com/Faltiy/bloodchess/blob/main/src/eval.blood
- bloodchess issue #191 (material scaling discussion):
  https://github.com/Faltiy/bloodchess/issues/191

**Published mechanism (bloodchess):**
- `is_blocked()`: (1) every pawn's stop square is occupied by an enemy pawn (no pawn can advance), (2) no pawn capture is possible, (3) flood-fill from each piece over squares not controlled by enemy pawns — if any piece can reach an enemy pawn, not blocked.
- `BLOCKED_SHARE`: only 1/N of the score remains (tunable parameter).
- The flood-fill gives pieces squares the enemy pieces guard, and a piece that could only sacrifice itself for a pawn counts as "a way through" (errs toward "not blocked").

**Expected bucket:** endgame and locked middlegame. Directly targets the −734 cp disagreement (`rr3bk1/5p1p/6p1/n2qp3/2P1P3/4B3/P1N3PP/1R3R1K w - - 0 6` — black up ~800 material but pieces uncoordinated/blocked; morue −755 vs SF −21). Also relevant to the ICCA scout's blockage/fortress idea #2, but this is a *different mechanism*: bloodchess uses a flood-fill reachability proof, not a ram-fence pattern match.

**Complexity on 64-array:** **Medium.** The pawn-blockade check is O(pawns). The flood-fill is a BFS over ≤64 squares with per-piece move generation — more expensive than other terms but only runs when the initial pawn-blockade check passes (rare in open positions). Gate: only run the flood-fill when all pawns are blockaded.

**Failure modes:**
- False positives (declaring a winnable position blocked) are worse than false negatives. bloodchess errs toward "not blocked" (gives pieces extra reachability). Copy that conservative bias.
- The flood-fill cost may be non-trivial on a mailbox board. Profile before enabling; consider a cheaper approximation (e.g., only check if any enemy pawn is *attackable* by any piece, without full flood-fill).
- Overlaps with ICCA scout idea #2 (blockage/fortress recognizers) and E6-c (fortress recognizers in progress). This is a different detection mechanism (reachability flood-fill vs pattern matching) — flag as related but distinct.

---

### CARD 8 — King tropism + passer proximity in endgames (gap b/c crossover)

**Mechanism:** In the endgame, score king proximity to passed pawns (both own and enemy) using Chebyshev distance tables. Own king close to own passer → bonus (escort). Own king close to enemy passer → bonus (blockade). Enemy king close to your passer → penalty. This is the king-activity term that the loss analysis shows is missing (morue's endgame king PST spans only ~10 cp).

**Source:**
- Sirius `eval.cpp` `evaluatePassedPawns()` lines 290–295 + `eval_constants.h`:
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval.cpp
- rookie-chess-engine `heuristic.cpp` `eval_passed_pawns()` (king distance terms):
  https://github.com/malikarpit/rookie-chess-engine/blob/main/src/eval/heuristic.cpp
- zathras issue #185 (king-passer proximity, tapered):
  https://github.com/nczempin/zathras/issues/185

**Published parameter values (Sirius — foreign-scale, self-reported; re-derive before use):**

`OUR_PASSER_PROXIMITY[Chebyshev distance 0..7]` (own king to own passer push square):
mg {+66,+86,+32,−7,−2,+3,+18,+3}, eg {+114,+82,+75,+61,+34,+21,+9,+18}

`THEIR_PASSER_PROXIMITY[Chebyshev distance 0..7]` (own king to enemy passer push square):
mg {−65,+1,+26,+21,+11,+14,+19,+18}, eg {+18,+1,+1,+26,+61,+77,+81,+67}

**Published parameter values (rookie — foreign-scale, self-reported; re-derive before use):**
- W_PASSED_KING_DIST = {0, +8} per unit enemy king is *far* from passer (eg only)
- W_PASSED_OWN_KING_DIST = {0, +8} per unit friendly king is *close* (eg only)
- W_PASSED_UNESCORTED_PENALTY = {0, −10} per unit friendly king distance beyond 2 from 7th-rank passer

**Expected bucket:** endgame (<10 pieces). Directly targets game 2 (d6 passer + king activity decisive), the −608 cp passer undervaluation, and the endgame bucket MAE (158.4 vs 107.3 equal). The loss analysis notes morue's endgame king table spans only ~10 cp vs observed king-related errors of 300–690 cp. E5-c tried mop-up + king-pawn tropism (6:3:2 weighted) and failed — this is a *different* formulation (per-passer Chebyshev distance tables, not weighted average Manhattan distance to all pawns).

**Complexity on 64-array:** **Low.** For each passer: Chebyshev distance from both kings to the passer's push square (simple arithmetic), then two 8-entry table lookups. No ray scans.

**Failure modes:**
- E5-c's king-pawn tropism failed its screen. The hypothesis here is that per-passer distance tables (Sirius) are more precise than weighted-average tropism (Demoschach 6:3:2). If this also fails, king-activity terms may simply not move morue's metrics.
- Sirius OUR_PASSER_PROXIMITY has non-monotonic values (distance 0: +66, distance 1: +86, distance 2: +32) — author-fitted artifacts. Start from a monotonic approximation.
- Can conflict with mop-up (E5-c) which pushes the *winning* king toward the *losing* king — passer proximity pushes the winning king toward the *passer*. Test independently.
- Overlaps with E4 survey §1.15 (king centralization + tropism) and §1.2 (passed pawns with king-distance interaction). Flag as a new formulation of surveyed concepts.

---

## 2. Summary table

| # | Card | Gap | Expected bucket | Complexity | Key source |
|---|---|---|---|---|---|
| 1 | Safe vs unsafe check distinction | (a) king danger | middlegame | Medium | Sirius `eval.cpp` |
| 2 | Uncastled center-ray + ray battery | (a) king danger | middlegame | Low–Med | rookie `heuristic.cpp` |
| 3 | Blockade-aware passer + rook-behind | (b) rook/passer | endgame | Low–Med | Sirius + rookie |
| 4 | Rook open-file targeting (king/queen) | (b) rook activity | mg+eg | Low | RIP + rookie |
| 5 | Eden trade-down bonus | (c) conversion | endgame | Low | zathras PR #183 |
| 6 | Complexity scale-up | (c) conversion | endgame | Low | Sirius `eval.cpp` |
| 7 | Permanently blocked recognition | (c) conversion | endgame | Medium | bloodchess `blocked.blood` |
| 8 | King-passer proximity tables | (b/c) crossover | endgame | Low | Sirius + rookie |

**Suggested implementation order:** Card 5 (trade-down, lowest complexity, directly targets game 2's conversion failure) → Card 4 (rook targeting, low complexity, targets game 2/11) → Card 2 (uncastled king, targets game 0's 673 cp swing) → Card 1 (safe checks, medium complexity, targets the +687 cp king-attack blindness) → Card 3 (blockade-aware passer, targets the −608 cp passer undervaluation) → Card 6 (complexity scale-up) → Card 8 (king-passer proximity) → Card 7 (blocked recognition, highest complexity).

---

## 3. Full source list

**New repos cloned this round (/tmp/scout2):**
- https://github.com/mcthouacbb/Sirius — `Sirius/src/eval/{eval.cpp, eval_constants.h, eval_terms.cpp, endgame.cpp, endgame.h}`
- https://github.com/malikarpit/rookie-chess-engine — `src/eval/heuristic.cpp` (MIT-licensed; author-documented tuning history, self-reported)
- https://github.com/nczempin/zathras — `zathras_lib/src/Evaluator.h`, issues #179/#182/#185, PR #183
- https://github.com/Faltiy/bloodchess — `src/{eval.blood, blocked.blood}`, issue #191
- https://github.com/analog-hors/tantabus — `engine/src/eval.rs` (Eval type wrapper only, no eval terms)

**Repos from scout2 re-examined for specific terms:**
- https://github.com/tam137/Rust-In-Pieces — `src/eval_service.rs` (`king_safety()`, `white_rook()`, `scale_class()`, `apply_endgame_mopup()`), `src/config.rs` (published parameter values)

**GitHub issues/PRs fetched:**
- https://github.com/nczempin/zathras/issues/179 (Eden trade-down bonus formula)
- https://github.com/nczempin/zathras/issues/182 (Eden king middlegame heuristics: uncastled center, exponential open-file, pawn shield)
- https://github.com/nczempin/zathras/issues/185 (endgame TODO: rule of square, king-passer proximity, Tarrasch, OCB scaling, KNNvK/KRvMinor)
- https://github.com/nczempin/zathras/pull/183 (trade-down merge)
- https://github.com/Faltiy/bloodchess/issues/191 (material scaling discussion)

**Local morue docs used (read-only):** `/Users/thibaut/ws/morue-analysis/ANALYSIS.md`, `experiments/scout2.md`, `experiments/icca-scout.md`, `experiments/e4/e4-research-eval.md`, `BASELINE_E6.md`, `EXPERIMENTS.md`, `src/eval.rs`.

---

*Scouting performed read-only; no engine source was modified. This report is the only file write. Techniques are described as ideas/mechanisms with published numeric parameters. Source repos include no-license projects (zathras, Sirius, Voraxis) and GPL/MIT-licensed projects — external source is paraphrased with attribution, not reproduced verbatim; all formulas are math paraphrases. Weight values are foreign-scale / self-reported — re-derive or re-tune before use.*
