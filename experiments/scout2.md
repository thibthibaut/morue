# SCOUT REPORT round 2 — fresh sources beyond chessprogramming.org / computer-chess.org

**Mission:** mine talkchess.com, GitHub small classical engines, engine author blogs, and 2024–2026 HCE-vs-NNUE discussions for **novel** eval heuristics and calibration techniques for morue (tiny zero-dep Rust, 64-array mailbox, eval-limited: node savings don't convert, time curve +110 Elo/10x).
**Novelty filter applied:** read `experiments/icca-scout.md`, `experiments/e4/e4-research-eval.md`, `BASELINE_E6.md`, `EXPERIMENTS.md`, `e5/*` logs first. Everything below is outside the already-tried/surveyed set (tapered king PST, bishop pair, passed pawns flat+tapered, pawn shield, doubled/isolated, rook open file, drawish scales OCB/wrong-bishop/KNNvK/KRvMinor, mop-up+tropism, corrhist/LMR/PVS/aspiration/history/SEE/futility, KPK bitbase, Texel joint tuning, KQKP/KBNK/fortress, bitbases, blockage interior-node, dynamic material tables, Crafty refactor, small-piece pack, hanging/islands/holes taxonomy, pawn-ending search pack, attack-units king safety, mobility, tempo, outposts, bad bishop, Tarrasch, N-vs-B).
**Method:** read-only. Cloned 15 engine repos to /tmp/scout2, read eval source + published parameter files, fetched talkchess threads and GitHub PRs. No morue code touched. This file is the only write.
**Date:** session date. All URLs verified fetchable during this session.

---

## 0. Executive summary

The richest vein this round was **reading the actual eval source and published parameter files of small modern handcrafted engines** — especially **Voraxis** (C++, Texel-style fitting), **Rust-In-Pieces** (Rust, SPSA-fitted, ~75 eval params with surprising signs), **rusty-rival** (Rust, 20+ HCE terms with SPSA-fitted values), **ProtyV2** (Rust, Texel-style fitting on *human* games only), **Inanis** (Rust, safe-check king safety), and **coeus** (Java, 832-param Gauss-Newton tuner). These engines publish concrete numeric parameter values that the classic wiki sources don't have. All values are **foreign-scale / self-reported — re-derive or re-tune before use**.

**Top-5 novel ideas** (full top-10 in §3):

1. **Threat matrix (attacker-type × victim-type)** — count how many enemy pieces of each type are attacked by each of your piece types, multiply by a published 8-entry parameter table. Voraxis published values: pawn→minor +42mg/+9eg, minor→rook +33/+14, hanging +22/+16, safe-pawn-push +9/+4. Cheap on mailbox (attacked-square occupant check). Targets the decisive bucket (|label|≥300 slice, MAE ≈ 405 — not the canonical panel metric).
2. **Safe-check king safety** — count squares from which each enemy piece type could give *safe* check (check square not attacked by defender, not adjacent to defender king). Inanis published: queen safe checks mg {−110,−104,−81,−39,+34,+82,+131,+202} by count. Voraxis/RIP independently converged on the same term. Cheap: precomputed attack tables + one safety filter.
3. **Blocked/blockaded passed-pawn penalty** — a passer whose stop square is occupied or enemy-controlled loses most (or all) of its bonus; Voraxis published the EG blockaded table *negative* {0,3,−4,−7,−11,−5,−26,0}. E5-a failed partly because it paid full rank bonus to blocked passers; this is the missing negative term.
4. **Pawn-ending scale-UP (the opposite of drawish scaling)** — Rust-In-Pieces published `endgame_scale_pawn_ending = 182%` (self-reported): pure pawn endings are *more* decisive than material suggests, so scale the score *up*, not toward zero. Every prior drawish-scale effort (E5-b, ICCA idea #2) scaled down; nobody scales up. One multiply, gated on material signature.
5. **Material-magnitude eval scaling** — Alexandria `scale = (22400 + material)/32; eval × scale/1024` and lemonate `(700 + npm/32 + 8×pawns)/1024`: scale the *final* eval by total material on board, so thin endgames produce smaller-magnitude scores. Different from tapered eval (interpolates terms) and from signature-based drawish scales (E5-b): this scales by *how much* material, not *what* material.

---

## 1. Sources scouted this round

### GitHub small engines (cloned, eval source + weights read)

| Engine | Lang | Rep | Eval style | Key file |
|---|---|---|---|---|
| **Voraxis** | C++17 | bitboard+mailbox | Texel-style fitted HCE | `src/eval_params.h`, `src/evaluate.cpp` |
| **Rust-In-Pieces** | Rust | bitboard | SPSA-fitted HCE, ~75 params | `src/config.rs`, `src/eval_service.rs` |
| **rusty-rival** | Rust | bitboard | HCE+NNUE hybrid, 20+ HCE terms | `src/evaluate.rs`, `src/engine_constants.rs` |
| **ProtyV2** | Rust | bitboard (shakmaty) | Texel-style on **human** games only | `src/eval.rs`, `src/tuned.rs`, `src/trained_params_v5.inc` |
| **Inanis** | Rust | bitboard | HCE, safe-check king safety | `src/evaluation/{pawns,safety,material,params}.rs` |
| **wompbreaker** | C++ | bitboard | classical tapered HCE | `src/eval/classical.cpp`, `src/eval/weights.hpp` |
| **coeus** | Java | bitboard | 832-param Gauss-Newton tuner | `engine-core/.../eval/Evaluator.java`, `EvalParams.java` |
| **maiolica** | C++ | **120-array mailbox** (same as morue!) | simple HCE | `src/evaluate.cpp` |
| **MinimalChessEngine** | C# | mailbox | PeSTO PSTs + attack-target table | `MinimalChess/Evaluation.cs` |
| **lemonate** | Rust | bitboard | NNUE + material/50-move scaling | `src/search/eval_scale.rs`, PR #155 |
| **Alexandria** | C++ | bitboard | NNUE + ScaleMaterial + 50-move damping | `src/eval.h` |
| rusty-chess, Chess-Challenge | Rust/C# | — | basic (nothing novel) | — |

### TalkChess / GitHub PRs / blogs fetched

- `talkchess.com/viewtopic.php?t=85633` — "Why don't engines consider the 50-move rule?" (confirms SF had halfmove-clock eval scaling in HCE era ≤ SF11)
- `talkchess.com/viewtopic.php?t=81667` — "Stuck at 2400" (advice: build auto-tuning infra, add eval terms)
- `talkchess.com/viewtopic.php?t=55955` — "Most common/top evaluation features?"
- `github.com/Toby-Faucher/lemonate/pull/155` — 50-move eval scaling, **self-reported SPRT negative result** (author-reported, not independently verified)
- `github.com/coeusyk/chess-engine/pull/469` — drawish endgame scaling with win-protection tests
- `github.com/Yagya-Jha/Voraxis/pull/1` — full classical roadmap, Texel tuning methodology, SPSA-on-search rejected
- `dogeystamp.com/chess{1..6}/` — tutorial series (SPRT methodology emphasis, no novel eval terms)
- HCE→NNUE transition discussions on talkchess — context for why handcrafted eval ceiling matters (author self-reports, not verified measurements)

---

## 2. Novelty filter — explicit do-not-redo list

Cross-checked every candidate against `icca-scout.md` §2, `e4-research-eval.md` §1, `BASELINE_E6.md`, `EXPERIMENTS.md` E1–E6, and `e5/*` logs. **Already covered (not re-recommended):** passed pawns in all forms (E1-H2, E5-a), doubled/isolated (E2-c), pawn shield (E2-b), rook open/semi-open (E2-d), OCB/wrong-bishop/KNNvK/KRvMinor scales (E5-b), mop-up + king-pawn tropism (E5-c), bishop pair flat (E2-a), tapered king PST (E1-H1), KPK bitbase (E6-a), Texel joint tuning on lichess labels (E6-b), KQKP/KBNK/fortress (E6-c), blockage/fortress interior-node (ICCA #2), dynamic material/imbalance tables (ICCA #4), Crafty refactor (ICCA #7), small-piece pack incl. trapped pieces and no-pawns penalty (ICCA #8), hanging/islands/holes/candidate taxonomy mention (ICCA #9), pawn-ending search pack (ICCA #10), attack-units king safety (ICCA honorable mention), mobility/space/tempo/outposts/bad bishop/Tarrasch/N-vs-B (E4 survey §1), all search-side terms (E3/E4).

**Partially covered, new angle flagged:** "trade pieces when ahead" (ICCA #4 mentioned Chess 4.5 hashing; rusty-rival's continuous `pieces_traded × 3cp/100` formulation is a different mechanism — see honorable mentions). "Candidate passer" (ICCA #9 name-dropped it in the taxonomy; Voraxis has *published parameter values* — see idea #8). "ThreatBonus[attacker][victim]" (E4 §1.20 name-dropped SF-classic; no weights, no mailbox implementation, not prioritized — see idea #1).

---

## 3. Top-10 prioritized NOVEL ideas

Complexity legend (morue's own): **Low** = square arithmetic/short loops on the 64-array + piece lists; **Medium** = attack ray-scans reusing move-gen deltas, or per-pawn multi-file scans; **High** = incremental attack tables / bitboard fills.

Measurement mapping uses morue's canonical panel (`METRICS.md`): `static_mae_dev` / `static_mae_heldout` (buckets: equal |label|<100, endgame <10 pieces, decisive |label|≥300), `search_mae_200ms`, `gate_sf1800_200ms` / `gate_sf2500_200ms`.

---

### Idea 1 — Threat matrix: attacker-type × victim-type attack counts

1. **What:** For each side, count how many enemy pieces of each type (minor/rook/queen) are attacked by (a) your pawns, (b) your minors, (c) your rooks. Plus: hanging pieces (attacked, undefended), and safe pawn pushes that attack pieces. Multiply each count by a published parameter value. This is a **piece-coordination term** — it prices *who attacks what*, not just where pieces stand.
2. **Source:** Voraxis `src/evaluate.cpp` (threats loop, ~line 1010–1060) + `src/eval_params.h` (published parameter values). Independently present in MinimalChessEngine (`MobilityValues[13][6]` attack-target table) and Rust-In-Pieces (`threat_*` config fields).
   - https://github.com/Yagya-Jha/Voraxis/blob/feat/classical-3000-phase1/src/evaluate.cpp
   - https://github.com/Yagya-Jha/Voraxis/blob/feat/classical-3000-phase1/src/eval_params.h
   - https://github.com/lithander/MinimalChessEngine/blob/master/MinimalChess/Evaluation.cs
3. **Published parameter values (Voraxis — foreign-scale, self-reported):**

   | threat | mg | eg |
   |---|---|---|
   | pawn attacks minor | +42 | +9 |
   | pawn attacks rook | +14 | +5 |
   | pawn attacks queen | +11 | +1 |
   | minor attacks rook | +33 | +14 |
   | minor attacks queen | +23 | +3 |
   | rook attacks queen | +24 | +7 |
   | hanging piece (attacked, undefended) | +22 | +16 |
   | safe pawn push attacks piece | +9 | +4 |

   MinimalChessEngine's attack-target table (per attacked square, by occupant): pawn→enemyK +89, pawn→enemyN +28, pawn→enemyB +36, bishop→enemyK +67, queen→enemyK +75, king→enemyQ **−99** (king attacking queen = king exposed).
4. **Complexity on 64-array:** **Low–Medium.** For each piece, iterate its attack squares (reuse move-gen deltas; knights/kings are fixed-offset, sliders are ray walks). At each attacked square, read the occupant from the array — O(1). No bitboards needed. The pawn-attack and knight-attack subsets are the cheapest entry point.
5. **How to measure:** `static_mae_dev` on the **decisive bucket** (explicit |label|≥300 slice, current MAE ≈ 405 — this is a subset slice, not the canonical panel metric) — tactical awareness should show up there first. `static_mae_heldout` spot-check. `search_mae_200ms`. Pre-register small bars (E1/E2 lesson: single terms move metrics 0.1–0.7%); batch the 8 threat types as one experiment with per-type sub-metrics via an eval-trace breakdown.

---

### Idea 2 — Safe-check king safety (king safety on a mailbox board)

1. **What:** For each enemy piece type, count the squares from which it could give **safe check** to your king: the check-giving square is (a) a square the piece attacks that is also a check square (knight attacks to king square, bishop/rook/queen rays to king square), (b) **not** attacked by any defending piece, (c) **not** adjacent to the defending king (so the king can't just capture). Feed counts into a per-type table. Three independent engines (Inanis, Voraxis, Rust-In-Pieces) converged on this term — strong signal it's real knowledge, not noise.
2. **Sources:**
   - Inanis `src/evaluation/safety.rs` (`get_safety_data` — computes safe-check counts by intersecting each piece type's check squares with squares not attacked by the defender and not adjacent to the defender's king; GPL-licensed, paraphrased here):
     https://github.com/Tearth/Inanis/blob/master/src/evaluation/safety.rs
   - Voraxis `src/evaluate.cpp` (`kSafeChecks` computation + `KING_SAFE_CHECK_WEIGHT[4]={7,5,8,8}`):
     https://github.com/Yagya-Jha/Voraxis/blob/feat/classical-3000-phase1/src/evaluate.cpp
   - Rust-In-Pieces `src/config.rs` (`king_safety_safe_{knight,bishop,rook,queen}_check_{mg,eg}`):
     https://github.com/tam137/Rust-In-Pieces/blob/master/src/config.rs
3. **Published parameter values (Inanis — foreign-scale, self-reported), mg by count 0..7:**
   - knight safe checks: {−118, −75, −34, −40, +7, 0, 0, 0}
   - bishop safe checks: {−88, −85, −54, 0, 0, 0, 0, 0}
   - rook safe checks: {−118, −70, −48, −32, +17, 0, 0, 0}
   - queen safe checks: {−110, −104, −81, −39, +34, +82, +131, +202}

   (Negative = penalty to the side whose king is exposed. Note the non-monotonicity — SPSA/Texel artifacts; start from a monotonic approximation like {−100,−70,−40,−15,0,0,0,0} per type and let morue's own tuner refine.)
4. **Complexity on 64-array:** **Low–Medium.** Check squares from the king = precomputed knight-attack table lookup + ray scans toward the king square (reuse move-gen deltas). Safety filter = check if the square is attacked by any defender (one attack scan per candidate square, or accumulate a defender attack map once per eval). The knight safe-check subset is cheapest (fixed-offset table, ≤8 squares).
5. **How to measure:** `static_mae_dev` full + per-bucket. King safety is a middlegame term — expect movement in the 10–19 piece and ≥20 piece buckets, not the endgame bucket. `search_mae_200ms`. Gate: `gate_sf1800_200ms`. E2-b (pawn shield) failed; safe checks are a *different* king-safety signal (attacking potential vs. structural weakness) — do not conflate.

---

### Idea 3 — Blocked/blockaded passed-pawn penalty (the negative term E5-a lacked)

1. **What:** A passed pawn whose stop square (the square directly ahead) is **occupied by any piece** or **controlled by an enemy piece** is blockaded and should lose most of its rank bonus — in the endgame it can be *worse than useless* (it blocks your own king). Voraxis published the EG blockaded table **negative**: {0, +3, −4, −7, −11, −5, −26, 0} by rank. rusty-rival has `BLOCKED_PASSED_PAWN_PENALTY = −54` (passer on 7th whose promotion square is guarded by the enemy king) and `KNIGHT_BLOCKADE_PENALTY = −51` (enemy knight controls any square on the passer's path). E5-a paid the full rank bonus to blocked passers — this is the missing negative term that may explain part of its failure.
2. **Sources:**
   - Voraxis `src/eval_params.h` (`PASSED_BLOCKADED_MG/EG`, `PASSED_FREE_MG/EG`) + `src/evaluate.cpp` (stop-square blocker check, ~line 950):
     https://github.com/Yagya-Jha/Voraxis/blob/feat/classical-3000-phase1/src/eval_params.h
   - rusty-rival `src/evaluate.rs` (`blocked_passed_pawn_penalty`, `knight_blockade_penalty`) + `src/engine_constants.rs` (`BLOCKED_PASSED_PAWN_PENALTY=54`, `KNIGHT_BLOCKADE_PENALTY=51`):
     https://github.com/chris-moreton/rusty-rival/blob/master/src/evaluate.rs
3. **Published parameter values (foreign-scale, self-reported; re-derive before use):** Voraxis EG blockaded by rank {0,+3,−4,−7,−11,−5,−26,0}; rusty-rival flat −54 (king guards promo square) / −51 (knight controls path). Voraxis also has `PASSED_FREE` (clear path, no enemy control of stop square) as a separate *positive* table — the free/blockaded split is the key structural insight.
4. **Complexity on 64-array:** **Low.** For each passer (already detected by E5-a's logic): read the stop square from the array (O(1)), check enemy attack on it (one short ray scan or pawn-attack lookup). The knight-blockade variant needs the enemy knight attack map (fixed-offset table lookup per enemy knight).
5. **How to measure:** `static_mae_dev` on the **endgame bucket** (<10 pieces, current MAE 158.4) — blockaded passers are an endgame phenomenon. Specifically extract a "blocked passer" sub-bucket from dev sample by FEN analysis. Guard: ensure genuine unstoppable passers (E5-a's rule-of-the-square gene) are NOT penalized — the unstoppable check must take precedence. `search_mae_200ms`.

---

### Idea 4 — Pawn-ending scale-UP (the opposite of drawish scaling)

1. **What:** Every drawish-scale effort to date (E5-b, ICCA idea #2, coeus PR #469) scales the eval *toward zero* for drawish material signatures. Rust-In-Pieces' SPSA tuner found the **opposite** for pure pawn endings: `endgame_scale_pawn_ending = 182` (percent) — when only kings and pawns remain, the side ahead is *more* likely to convert than the raw material score suggests (pawn endings are forcing, zugzwang-heavy, and the stronger side's extra pawn is worth more than its nominal value because there are no pieces to create counterplay). Scale the score *up* by ~1.8× in pure pawn endings.
2. **Source:** Rust-In-Pieces `src/config.rs` (`endgame_scale_pawn_ending: 182`, comment: "Percent of the evaluation in a pure pawn ending; above 100 the side ahead counts for more") + `src/eval_service.rs` (`scale_class`):
   https://github.com/tam137/Rust-In-Pieces/blob/master/src/config.rs
   https://github.com/tam137/Rust-In-Pieces/blob/master/src/eval_service.rs
3. **Published parameter values (foreign-scale, self-reported; re-derive before use):** 182% (RIP published, self-reported). Also `endgame_scale_drawish = 4%` (scale to 4% when ahead with no pawns by ≤ a minor piece — the drawish counterpart, already covered by E5-b's signature approach but with a different gate).
4. **Complexity on 64-array:** **Low.** Material census (already built for E5-b's `SideCensus`): if no non-pawn material on either side → multiply score by 182/128 (or 182/100). One integer multiply. Mirror-symmetric by construction.
5. **How to measure:** `static_mae_dev` on a **pawn-ending sub-bucket** (K+P only positions extracted from dev sample by material signature). The lichess labels there are TB-backed and should reflect the true decisiveness. Guard: mirror symmetry (scale must be color-agnostic); ensure the scale doesn't push scores into the mate band (clamp, see honorable mention #5). `search_mae_200ms` on pawn-ending positions. This is a one-line experiment with a clear pre-registered target.

---

### Idea 5 — Material-magnitude eval scaling (scale final eval by total material)

1. **What:** Scale the *final* eval score by a factor derived from the **total quantity** of material on the board (not the material *signature* as in E5-b, and not term interpolation as in tapered eval). As material comes off, eval magnitudes shrink — thin endgames produce smaller-magnitude scores because the remaining advantages are less decisive in absolute cp terms. Two independent implementations:
   - Alexandria: `scale = (22400 + material_value) / 32; eval = eval * scale / 1024`
   - lemonate: `scale = (700 + npm/32 + 8*pawns) / 1024` (Stockfish-style; lemonate's comment: "the net overrates thin endgames — pawnless positions it scores +150..199 cp ended drawn 99.6% of the time")
2. **Sources:**
   - Alexandria `src/eval.h` (`ScaleMaterial`, `adjustEval`):
     https://github.com/PGG106/Alexandria/blob/main/src/eval.h
   - lemonate `src/search/eval_scale.rs` + `src/search/params.rs` (`MAT_SCALE_BASE=700`, `MAT_SCALE_NPM_DIV=32`, `MAT_SCALE_PAWN=8`):
     https://github.com/Toby-Faucher/lemonate/blob/main/src/search/eval_scale.rs
3. **Published parameter values (foreign-scale, self-reported; re-derive before use):** Alexandria: `(22400 + mat)/32` out of 1024 (at starting material ~62000 cp using their values, scale ≈ 2.6; at bare kings, scale ≈ 0.7). lemonate: `(700 + npm/32 + 8*pawns)` out of 1024 (at start: npm=6200, pawns=16 → scale ≈ 1.02; at KRK: npm=1000, pawns=0 → scale ≈ 0.72).
4. **Complexity on 64-array:** **Low.** One material sum (already computed for `game_phase`) + one integer multiply-divide on the final score. Mirror-symmetric (scale depends on total material, same for both colors). Monotone in score (scale ≥ 0).
5. **How to measure:** `static_mae_dev` full + per-bucket. The effect should be largest in the **endgame bucket** (thin material → smaller scale → scores pulled toward zero → lower MAE if labels are also small-magnitude there). Watch the **decisive bucket** carefully — if labels stay large-magnitude in decisive endgames, scaling down hurts. Pre-register both directions. `search_mae_200ms`. Note: this is distinct from E5-b's signature scales (which are binary pattern matches) — this is a continuous function of material quantity.

---

### Idea 6 — Connected / phalanx pawn structure terms (beyond doubled/isolated)

1. **What:** Two count-based pawn-structure terms not in morue's eval and not tried in E2-c:
   - **Phalanx**: pawns side-by-side on adjacent files, same rank. Count per rank, multiply by a rank-indexed table.
   - **Connected/chained**: pawns defending each other diagonally (a pawn defended by a friendly pawn on an adjacent file, one rank behind). Count, multiply by a table.
   E2-c tried doubled+isolated (negative terms); these are *positive* structural terms that price pawn mass cohesion.
2. **Sources:**
   - Voraxis `src/eval_params.h` (`PHALANX_MG/EG[8]`, `CONNECTED_MG/EG[8]`) + `src/evaluate.cpp` (pawn loop):
     https://github.com/Yagya-Jha/Voraxis/blob/feat/classical-3000-phase1/src/eval_params.h
   - Inanis `src/evaluation/pawns.rs` (`chained_pawns`) + `src/evaluation/params.rs` (`CHAINED_PAWN[8]`):
     https://github.com/Tearth/Inanis/blob/master/src/evaluation/pawns.rs
3. **Published parameter values (Voraxis — foreign-scale, self-reported):**
   - PHALANX mg {0,4,3,9,11,3,0,0} / eg {0,−3,−3,4,24,10,0,0} (by rank)
   - CONNECTED mg {0,0,10,6,13,17,2,0} / eg {0,0,5,−6,6,19,−2,0}
   - Inanis CHAINED_PAWN mg {0,10,19,26,32,40,44,0} / eg {1,8,18,32,49,62,42,0} (by count)
4. **Complexity on 64-array:** **Low.** For each pawn: check the two adjacent-file squares on the same rank (phalanx) and the two adjacent-file squares one rank behind (connected/chained). Four array reads per pawn. Can be folded into the existing pawn loop.
5. **How to measure:** `static_mae_dev` on a **pawn-heavy sub-bucket** (many pawns, few pieces) + endgame bucket. These terms are most active in pawn-heavy middlegames and pawn endings. Guard against double-counting with E2-c's doubled/isolated (a phalanx pawn on a doubled file gets both — decide whether that's intended). `search_mae_200ms`.

---

### Idea 7 — Knight fork threat (piece-coordination, tactical awareness)

1. **What:** Count the number of squares a knight could move to that would simultaneously attack the enemy king and an enemy major piece (rook or queen) — i.e., one-move fork threats. Multiply by a small weight. This is a static eval term that prices *latent tactical threats* — exactly the kind of knowledge that separates deep-search labels from static eval in the decisive bucket.
2. **Source:** rusty-rival `src/evaluate.rs` (`count_knight_fork_threats`, `is_knight_fork`) + `src/engine_constants.rs` (`KNIGHT_FORK_THREAT_SCORE = 5`):
   https://github.com/chris-moreton/rusty-rival/blob/master/src/evaluate.rs
3. **Published parameter values (foreign-scale, self-reported; re-derive before use):** +5 cp per fork threat square (rusty-rival, hand-set by author, not fitted — start conservative).
4. **Complexity on 64-array:** **Low.** Precompute (or compute once per eval) the knight-attack table for all 64 squares as fixed-offset lists. For each friendly knight, for each of its ≤8 attack squares, compute the knight attacks *from* that square (another table lookup), check if the enemy king square and any enemy rook/queen square are both in the attack set. ~8×8 = 64 table lookups per knight worst case; typical case much less. No ray scans needed.
5. **How to measure:** `static_mae_dev` on the **decisive bucket** (|label|≥300) — fork threats are tactical and should correlate with large-magnitude labels. Also extract a "knight fork available" sub-bucket. `search_mae_200ms`. Risk: the term may be mostly noise at static-eval depth (the fork can be parried); pre-register a small bar and be ready to reject.

---

### Idea 8 — Candidate passed pawn (passer-to-be via lever)

1. **What:** A pawn that is not currently passed but would become passed if a single lever exchange happens (e.g., your pawn on e5, enemy pawn on d5 and f5 — if either is exchanged, e5 becomes passed). Price this potential. The ICCA scout #9 name-dropped "candidate passer" in the taxonomy but gave no weights or implementation; Voraxis has **published parameter values**.
2. **Source:** Voraxis `src/eval_params.h` (`CANDIDATE_PASSED_MG/EG[8]`) + `src/evaluate.cpp` (`candidateBB` computation, ~line 172–240):
   https://github.com/Yagya-Jha/Voraxis/blob/feat/classical-3000-phase1/src/eval_params.h
   https://github.com/Yagya-Jha/Voraxis/blob/feat/classical-3000-phase1/src/evaluate.cpp
3. **Published parameter values (Voraxis — foreign-scale, self-reported):** mg {0,−2,0,8,12,2,0,0} / eg {0,−3,0,9,18,5,0,0} by rank. (Small values — candidate passers are worth less than actual passers, as expected.)
4. **Complexity on 64-array:** **Low–Medium.** For each pawn, check if exactly one enemy pawn on an adjacent file blocks its passer status; if removing that one pawn would make it passed, it's a candidate. Per-pawn neighbor-file scan (same loop as E5-a's passer detection).
5. **How to measure:** `static_mae_dev` on pawn-heavy + endgame buckets. Small expected effect (weights are small); batch with idea #6 (connected/phalanx) as one "pawn structure beyond doubled/isolated" experiment. `search_mae_200ms`.

---

### Idea 9 — Bishop pair scaled by pawn count (dynamic refinement of E2-a's flat +40)

1. **What:** E2-a merged a flat +40 bishop pair bonus. rusty-rival scales it by how few pawns remain: `bishop_pair_bonus = VALUE_BISHOP_PAIR + (8 − pawn_count) × VALUE_BISHOP_PAIR_FEWER_PAWNS_BONUS`. Rationale (Kaufman): the bishop pair's value comes from open diagonals; fewer pawns → more open board → pair is worth more. This is a cheap continuous refinement of an already-merged term.
2. **Source:** rusty-rival `src/evaluate.rs` (`bishop_pair_bonus`) + `src/engine_constants.rs` (`VALUE_BISHOP_PAIR=5`, `VALUE_BISHOP_PAIR_FEWER_PAWNS_BONUS=4`):
   https://github.com/chris-moreton/rusty-rival/blob/master/src/evaluate.rs
3. **Published parameter values (foreign-scale, self-reported; re-derive before use):** base +5, plus +4 per missing pawn (rusty-rival values are in their internal scale where pawn≈175 — **re-derive from morue's own measurement panel; do not normalize or copy raw**). ProtyV2's published bishop pair values: mg=13, eg=120 — the *endgame* value is ~10× the middlegame value, consistent with the fewer-pawns mechanism.
4. **Complexity on 64-array:** **Low.** Already count bishops (E2-a); add a pawn count (already computed for `game_phase`). One multiply-add.
5. **How to measure:** `static_mae_dev` full + per-bucket. The change is a refinement of an existing term — expect small effect (0.1–0.3%). The interesting signal is the **mg/eg split**: ProtyV2's published eg=120 vs mg=13 suggests morue's flat +40 may be mispriced in *both* phases. Consider a tapered bishop pair (mg/eg split) as the experiment variable rather than the pawn-count scaling — simpler, same direction.

---

### Idea 10 — Castle-structure king safety patterns (pattern-based, not generic shield)

1. **What:** Instead of a generic "missing shield pawn" penalty (E2-b, failed), score **specific named pawn-structure patterns** around the castled king. rusty-rival encodes 7 patterns (A–G) as exact pawn bitmasks with individual bonuses — e.g., pattern A (f2,g2,h2 all present + rook on f1) = +30; pattern E (specific f/g/h configuration) = +17. The patterns capture *which* shield structures are actually safe, not just *how many* pawns are present.
2. **Source:** rusty-rival `src/evaluate.rs` (`white_king_early_safety`, `black_king_early_safety` — the `contains_all_bits` pattern chain with comments A–G):
   https://github.com/chris-moreton/rusty-rival/blob/master/src/evaluate.rs
3. **Published parameter values (foreign-scale, self-reported; re-derive before use):** A=+30, B=+20, C−=+5, C+=+10 (with bishop on specific square), D=+12, E=+17, F=+7 (rusty-rival, hand-set). Plus +5 per shield pawn on the back rank.
4. **Complexity on 64-array:** **Low.** Each pattern is a handful of array reads at fixed squares relative to the king square. On a mailbox board this is *simpler* than on bitboards (no mask constants needed — just read `board.pieces[sq]` at ~6 squares). Gate on king being on its castled square (g1/c1/g8/c8).
5. **How to measure:** `static_mae_dev` on middlegame buckets (≥20 pieces, 10–19 pieces). E2-b's generic shield failed; the hypothesis here is that *pattern-specific* bonuses succeed where generic counts failed because they don't penalize acceptable structures (e.g., the f-pawn advanced one square with g/h intact is fine — pattern D — but a generic "advanced shield pawn" penalty would flag it). `search_mae_200ms`. Pre-register small bars.

---

## 4. Honorable mentions (found, lower priority / caveats)

1. **50-move clock eval scaling** — Alexandria `adjustEval`: `eval × (200 − halfmove_clock)/200`; lemonate PR #155: `eval × (200 − halfmove)/200`. **CAVEAT: lemonate's self-reported SPRT was negative (author-reported, not independently verified)** — but that was an NNUE engine; morue is HCE and SF had this in the HCE era (talkchess t=85633). Nearly free to implement (one multiply at eval exit, gated on halfmove clock). Worth a cheap test with pre-registered small bars, but the external evidence is negative. Sources: https://github.com/PGG106/Alexandria/blob/main/src/eval.h · https://github.com/Toby-Faucher/lemonate/pull/155 · https://talkchess.com/viewtopic.php?t=85633
2. **Fitting on human game results (WDL) instead of engine eval labels** — ProtyV2 fits on TWIC+PGN Mentor human elite games (GM/IM titles) using game results as the signal, *no engine labels at all*. E6-b tunes on lichess cloud-eval cp labels. Different signal, different bias. Requires a human-games dataset (infrastructure cost). Source: https://github.com/MixeryMods/ProtyV2 (README + `src/tuned.rs` header comment + `tools/train_v2.py`)
3. **Hanging-piece penalty with mating-net suppression** — coeus: don't penalize an undefended attacked piece if it attacks the enemy king ring and the enemy king has ≤1 safe escape square (it's part of a mating net, not actually hanging). Novel refinement of the standard hanging-piece term. Source: https://github.com/coeusyk/chess-engine (Evaluator.java `hangingPenalty`, issue #138)
4. **Pieces attacked by pawn with few retreats** — coeus `countPiecesAtkByPawnWithFewRetreats`: count enemy pieces attacked by your pawns that have ≤1 safe retreat square (near-trapped). More precise than a flat "pawn attacks piece" bonus. Source: https://github.com/coeusyk/chess-engine (Evaluator.java)
5. **Eval clamping to avoid mate-band TT collision** — rusty-rival `clamp_to_eval_band` and Alexandria `std::clamp(eval, -MATE_FOUND+1, MATE_FOUND-1)`: clamp the static eval so it can never enter the mate-score band, because the TT reinterprets |score| > MATE_START as a mate distance. A correctness bug class worth a regression test in morue. Sources: https://github.com/chris-moreton/rusty-rival/blob/master/src/evaluate.rs · https://github.com/PGG106/Alexandria/blob/main/src/eval.h
6. **Queen on open/semi-open file** — maiolica: queen open +5, semi-open +3 (rare term; most engines only score rooks on open files). Cheap to add alongside any rook-file work. Source: https://github.com/Timdpr/maiolica/blob/master/src/evaluate.cpp
7. **Q vs N+pawns imbalance compensation** — rusty-rival `material_imbalance.rs`: when one side has Q and the other has N+pawns (no rooks/bishops), bonus for the knight side (the queen struggles against fork threats and pawn mass). Very specific signature; E5-b's signature-scale framework could host it. Source: https://github.com/chris-moreton/rusty-rival/blob/master/src/material_imbalance.rs
8. **Trade bonus (continuous form)** — rusty-rival `trade_bonus`: bonus for the side ahead proportional to material already traded off (`pieces_traded × 3cp/100`), with exceptions for Q-vs-N+pawns and minor-vs-pawns endgames. The ICCA scout #4 mentioned the Chess 4.5 hashing approach; this is a different (continuous, no hash needed) mechanism. Source: https://github.com/chris-moreton/rusty-rival/blob/master/src/evaluate.rs
9. **King opposition as a static term** — Rust-In-Pieces `king_opposition_bonus = 12`: direct opposition (kings at distance 2 on same file/rank/diagonal) scored as a small bonus in pawn endings. The E4 survey §1.17 assessed opposition as "low value as a static term" — RIP's published +12 suggests it's worth a second look at small weight. Source: https://github.com/tam137/Rust-In-Pieces/blob/master/src/config.rs
10. **Eval improvement methodology: orthogonality/collinearity checklist** — Rust-In-Pieces `skills/eval_improvement_procedure.md`: before adding a term, check it doesn't collinearly overlap existing terms (SPSA weights fight each other otherwise); every new term gets mg+eg params; performance budget per term. Directly applicable to morue's HL workflow — the E1-H2 passer failure (residuals flip sign by subset) is exactly the collinearity symptom this checklist warns about. Source: https://github.com/tam137/Rust-In-Pieces/blob/master/skills/eval_improvement_procedure.md
11. **PackedEval single-i32 tapered accumulation** — Inanis stores mg in low 16 bits and eg in high 16 bits of one i32; tapered terms accumulate with a single integer add, and the taper is one multiply-shift at the end. Implementation technique, not an eval term — relevant only if eval speed becomes a concern (morue is eval-limited, not speed-limited; deprioritized). Source: https://github.com/Tearth/Inanis/blob/master/src/evaluation/mod.rs
12. **Pawn hash with direct-mapped cache** — ProtyV2 (2^14 entries keyed by both pawn bitboards), wompbreaker (2^16), coeus (64K entries, 16B/entry packed mg+eg+connected). Speed-side; morue's finding is that node savings don't convert to strength, so deprioritized unless eval cost becomes measurable. Sources: ProtyV2 `src/eval.rs` (`pawn_feature_diffs`), wompbreaker `src/eval/classical.cpp` (`PAWN_CACHE_SIZE`)

---

## 5. Tuned-weights reference table (from this round's sources)

All values are published foreign-scale / self-reported parameters from external projects. Normalize to morue's centipawn scale before use — re-derive or re-tune against morue's own panel; do not copy raw (different engines use different internal scales). Some source repos are no-license (all-rights-reserved); values are cited as ideas, not code.

| Term | Engine | mg | eg | Source |
|---|---|---|---|---|
| Bishop pair | ProtyV2 (Texel, human games) | +13 | +120 | `trained_params_v5.inc` |
| Bishop pair | Voraxis (Texel) | +25 | +22 | `eval_params.h` |
| Bishop pair | wompbreaker | +24 | +44 | `weights.hpp` |
| Bishop pair | Inanis | +20 | +55 | `params.rs` |
| Passed pawn by rank (2..7) | ProtyV2 | −5,−15,−7,+24,+69,+156 | +26,+35,+57,+73,+99,+192 | `trained_params_v5.inc` |
| Passed pawn by rank | Voraxis | 0,+5,−5,+3,+18,+45,+51 | 0,+3,+4,+24,+46,+75,+109 | `eval_params.h` |
| Passed pawn by rank | wompbreaker | 0,0,+4,+12,+28,+56,+92 | 0,+10,+18,+36,+66,+112,+178 | `weights.hpp` |
| Passed pawn by rank | RIP (SPSA) | 0,−11,−22,−15,+3,+24,+72 | 0,+34,+28,+97,+116,+235,+450 | `config.rs` |
| Passed blockaded by rank | Voraxis | 0,+4,−8,−12,0,+5,−8 | 0,+3,−4,−7,−11,−5,−26 | `eval_params.h` |
| Passed blockaded (flat) | rusty-rival | −54 | −54 | `engine_constants.rs` |
| Isolated pawn | ProtyV2 | −9 | −27 | `trained_params_v5.inc` |
| Isolated pawn | Voraxis | −10 | −8 | `eval_params.h` |
| Isolated pawn | wompbreaker | −14 | −18 | `weights.hpp` |
| Doubled pawn | ProtyV2 | −55 | −7 | `trained_params_v5.inc` |
| Doubled pawn | Voraxis | −8 | −16 | `eval_params.h` |
| Doubled pawn | wompbreaker | −10 | −24 | `weights.hpp` |
| Backward pawn | ProtyV2 | −13 | −19 | `trained_params_v5.inc` |
| Backward pawn | wompbreaker | −8 | −12 | `weights.hpp` |
| Rook open file | ProtyV2 | +34 | +9 | `trained_params_v5.inc` |
| Rook open file | Voraxis | +23 | +10 | `eval_params.h` |
| Rook open file | wompbreaker | +26 | +12 | `weights.hpp` |
| Rook on 7th | ProtyV2 | +58 | +70 | `trained_params_v5.inc` |
| Rook on 7th | Voraxis | +12 | +28 | `eval_params.h` |
| Rook on 7th | wompbreaker | +18 | +28 | `weights.hpp` |
| Knight outpost | ProtyV2 | +36 | +21 | `trained_params_v5.inc` |
| Knight outpost | Voraxis (supp/unsupp) | +22/+16 | +9/−5 | `eval_params.h` |
| Knight outpost | wompbreaker | +22 | +10 | `weights.hpp` |
| Tempo | Voraxis | +17 | +6 | `eval_params.h` |
| Tempo | wompbreaker | +14 | +14 | `weights.hpp` |
| Tempo | Inanis | +15 | +15 | `params.rs` |
| Pawn phalanx by rank | Voraxis | 0,+4,+3,+9,+11,+3,0,0 | 0,−3,−3,+4,+24,+10,0,0 | `eval_params.h` |
| Connected pawns by rank | Voraxis | 0,0,+10,+6,+13,+17,+2,0 | 0,0,+5,−6,+6,+19,−2,0 | `eval_params.h` |
| Chained pawns by count | Inanis | 0,+10,+19,+26,+32,+40,+44 | +1,+8,+18,+32,+49,+62,+42 | `params.rs` |
| Candidate passer by rank | Voraxis | 0,−2,0,+8,+12,+2,0,0 | 0,−3,0,+9,+18,+5,0,0 | `eval_params.h` |
| Threat: pawn→minor | Voraxis | +42 | +9 | `eval_params.h` |
| Threat: minor→rook | Voraxis | +33 | +14 | `eval_params.h` |
| Threat: hanging | Voraxis | +22 | +16 | `eval_params.h` |
| Threat: safe pawn push | Voraxis | +9 | +4 | `eval_params.h` |
| King attack weight N/B/R/Q | wompbreaker | 20/20/40/80 | — | `weights.hpp` |
| King attack scale by #attackers | wompbreaker | {0,0,50,75,88,94,97,99,100,100,100}% | — | `weights.hpp` |
| Safe check weight N/B/R/Q | Voraxis | 7/5/8/8 | — | `eval_params.h` |
| Queenless discount | Voraxis | ×65/100 | — | `eval_params.h` |
| King danger max | Voraxis | 325 | — | `eval_params.h` |
| Pawn-ending scale | RIP | — | ×182% | `config.rs` |
| Drawish scale (no pawns, ≤minor ahead) | RIP | — | ×4% | `config.rs` |
| OCB scale (pure) | Voraxis | — | 48/128 | `eval_params.h` |
| OCB scale (with rooks) | Voraxis | — | 112/128 | `eval_params.h` |
| KR vs K+minor scale | Voraxis | — | 80/128 | `eval_params.h` |
| KNNvK scale | coeus | — | 4/64 | PR #469 |
| KBBvKB scale | coeus | — | 8/64 | PR #469 |
| KRBvKR scale | coeus | — | 16/64 | PR #469 |
| Material scale (Alexandria) | Alexandria | (22400+mat)/32 / 1024 | — | `eval.h` |
| Material scale (lemonate) | lemonate | (700+npm/32+8×pawns)/1024 | — | `eval_scale.rs` |
| 50-move damping | Alexandria/lemonate | ×(200−clock)/200 | — | `eval.h` / PR #155 |

**Cross-engine patterns worth noting:**
- **Passed pawns are worth dramatically more in the endgame** across all four engines with published values (ProtyV2 eg up to +192, RIP eg up to +450, Voraxis eg up to +109, wompbreaker eg up to +178 vs mg up to +92). morue's E5-a used Fruit's mg +10..70 / eg +20..140 — the published values suggest even *higher* eg values.
- **Low-rank passers can be net-negative in the middlegame** (ProtyV2 mg −5/−15/−7 for ranks 2–4; RIP mg −11/−22/−15). A passer on rank 2–3 in the middlegame may be a target, not an asset. E1-H2's flat table had all-non-negative values.
- **Doubled pawn mg/eg split is inconsistent across engines** — ProtyV2 publishes mg −55 / eg −7 (MG worse), while Voraxis publishes mg −8 / eg −16 and wompbreaker publishes mg −10 / eg −24 (both EG worse). No cross-engine consensus; do not generalize. Re-derive from morue's own panel.
- **Bishop pair: dramatically higher in EG** (ProtyV2 mg +13 vs eg +120) — supports idea #9's tapered refinement.

---

## 6. Full source list

**GitHub repos (cloned to /tmp/scout2, eval source read):**
- https://github.com/Yagya-Jha/Voraxis (branch `feat/classical-3000-phase1`) — `src/eval_params.h`, `src/evaluate.cpp`, PR #1
- https://github.com/tam137/Rust-In-Pieces — `src/config.rs`, `src/eval_service.rs`, `skills/eval_improvement_procedure.md`
- https://github.com/chris-moreton/rusty-rival — `src/evaluate.rs`, `src/engine_constants.rs`, `src/material_imbalance.rs`
- https://github.com/MixeryMods/ProtyV2 — `src/eval.rs`, `src/tuned.rs`, `src/trained_params_v5.inc`
- https://github.com/Tearth/Inanis — `src/evaluation/{mod,pawns,safety,material,params}.rs`
- https://github.com/wompbreaker/chess-engine — `src/eval/classical.cpp`, `src/eval/weights.hpp`
- https://github.com/coeusyk/chess-engine — `engine-core/.../eval/{Evaluator,EvalParams,EvalConfig}.java`, PR #469
- https://github.com/Timdpr/maiolica — `src/evaluate.cpp`
- https://github.com/lithander/MinimalChessEngine — `MinimalChess/Evaluation.cs`
- https://github.com/Toby-Faucher/lemonate — `src/search/eval_scale.rs`, `src/search/params.rs`, PR #155
- https://github.com/PGG106/Alexandria — `src/eval.h`
- https://github.com/Djuffin/rusty-chess — `src/eval.rs` (nothing novel)

**TalkChess threads:**
- https://talkchess.com/viewtopic.php?t=85633 (50-move rule in eval)
- https://talkchess.com/viewtopic.php?t=81667 (Stuck at 2400)
- https://talkchess.com/viewtopic.php?t=55955 (Most common/top evaluation features)

**Blogs:**
- https://www.dogeystamp.com/chess{1,2,3,4,5,6}/ (tutorial series; SPRT methodology, no novel eval terms)

**GitHub PRs:**
- https://github.com/Toby-Faucher/lemonate/pull/155 (50-move scaling, SPRT negative)
- https://github.com/coeusyk/chess-engine/pull/469 (drawish endgame scaling)
- https://github.com/Yagya-Jha/Voraxis/pull/1 (classical roadmap, Texel methodology)

**Local morue docs used for the novelty filter (read-only):** `experiments/icca-scout.md`, `experiments/e4/e4-research-eval.md`, `BASELINE_E6.md`, `EXPERIMENTS.md`, `METRICS.md`, `experiments/e5/{e5a,e5b,e5c,e2c-revival}-log.md`, `src/eval.rs`.

---

*Scouting performed read-only; no repository files were modified. This report is the single output file: `experiments/scout2.md`.*
