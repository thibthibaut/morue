# ICCA Scout Report — computer-chess.org (ICCA site) & linked pages

**Mission:** scout `https://computer-chess.org/doku.php` and linked pages (ICCA wiki/Journal ecosystem, engine pages, tournament reports) for **novel** ideas for morue — a small classical alpha-beta engine (negamax + TT + killers + null-move + quiescence + draw knowledge; eval = material + PST + tapered king PST + bishop pair) on an **offset-based 64-square array board, piece lists, no bitboards** (Rust, `src/eval.rs`).
**Constraint honored:** node savings do NOT convert to strength in an eval-limited engine → this report prioritizes **eval content, endgame knowledge, and things that change WHAT is evaluated**, not search speed.
**Method:** read-only web scouting (web_search + page fetches). No code touched. This file is the only write.
**Date:** 2027-01-01 (session date). All URLs verified fetchable during this session unless noted.

---

## 0. Executive summary

- `computer-chess.org` itself is a thin DokuWiki (engine download pages, lists, Winboard FAQ, FACE tournament crosstables). The **technical gold** is in (a) engine-page changelogs hosted there (esp. **Myrddin**), (b) the **EGTB/bitbases list** and **EPD test-suite catalog** hosted there, and (c) the **linked Chess Programming Wiki** (`chessprogramming.org`, linked from the site's Links page and SecondChess page), which carries the ICCA/ICGA Journal publication record and per-term eval/endgame theory with concrete code.
- I cross-checked every candidate against morue's own `experiments/e4/e4-research-eval.md`, `e4-research-search.md` and `EXPERIMENTS.md` (E1/E2/E5 results) so that nothing below re-recommends what you already tried or surveyed. Section 2 lists the "do-not-redo" set explicitly.
- **Top-5 novel ideas** (full top-10 in §3):
  1. **Embedded endgame bitbases (KPK 12 KB/side, extendable to KQKR/KRKN/…) probed as interior-node recognizers deep in search, combined with heuristic "progress" scores** — perfect knowledge exactly where your eval is weakest (<10-piece bucket MAE 158.8 vs 108.1 equal).
  2. **Blockage/ram-fence + fortress recognizers with search interaction** (`beta = DRAW_SCORE` narrowing at interior nodes) — beyond E5-b's material-signature scales; attacks overestimated winning chances in blocked/fortress endgames.
  3. **KQKP (queen vs pawn-on-7th) stalemate recognizer with king-distance win areas + KBNK correct-corner table** — concrete conversion/avoidance knowledge for endgames your search can't see.
  4. **Dynamic material/imbalance tables (Kaufman-style) + "trade pieces, not pawns, when ahead" (Chess 4.5 material-hash approach) + Rybka-style imbalance tables** — changes what your material term says at exactly the endgame-transition decisions; targets your worst bucket (decisive MAE ≈ 405).
  5. **Texel-style automated joint weight tuning on your existing MAE harness** (discrete local search over integer term weights; precedent hosted on computer-chess.org: Frank-Walter "tuned using texels tuning method", Myrddin v0.88 "rudimentary tuning system") — your E1/E2 showed hand-picked single terms move MAE only 0.1–0.7% and fail pre-registered bars; joint fitting attacks the eval-limited bottleneck directly.

---

## 1. What was scouted (site map)

**On computer-chess.org (all `doku.php?id=…`):**

| Page | Value |
|---|---|
| `computer_chess:engines:myrddin:index` | **High** — version changelog reads like an eval-term history (see §3, §8) + test-suite results (Eigenmann endgame: Myrddin 51/100) |
| `computer_chess:engines:frank-walter:index` | **High** — "Mostly Piece-Square value based evaluation (tuned using texels tuning method)"; Syzygy via Fathom |
| `computer_chess:engines:secondchess:index` | Medium — didactical engine on a **64-int array board** (same rep as morue), eval = material + PST only |
| `computer_chess:wiki:lists:egtbs_list` | **High** — full bitbase/EGTB ecosystem (KPK bitbase generators, Scorpio/Patzer/Ghost/Kiwi/Yace bitbases, Robbobases, Shredderbases, "Chess Academy Endgame Classification, 176 keys") |
| `computer_chess:wiki:download:epd_contents` + `…:download:index` | **High** — EPD test-suite catalog incl. endgame suites + "Mega-EPD Testsuite Download" (70 suites, 7-Zip) → §5 |
| `computer_chess:wiki:lists:chess_engine_list` | Medium — comments: Scorpio "own endgame bitbases", Alex "uses Scorpio bitbases"; an engine literally named "Fortress" exists |
| `computer_chess:wiki:links` | Medium — outbound links: Chess Programming Wiki, Glarean Magazine (Walter Eigenmann endgame tests), CCRL, TalkChess |
| `winboard:faq:part_c` | Low-Medium — EGTB FAQ C.6–C.11 (incl. "why does the engine refuse to promote the pawn") |
| `computer_chess:tournaments:index` + `edition_7/10/12/15` | **Low** — FACE tournament crosstables only, no reports/analysis |
| `computer_chess:wiki:lists:index`, `…:wiki:links`, main page | Low — navigation/blueprint pages |

**Linked pages fetched (chessprogramming.org — linked from computer-chess.org):** Evaluation, Endgame, KPK, Endgame_Bitbases, Endgame_Tablebases, Interior_Node_Recognizer, Mobility, King_Safety, Pawn_Structure, Trapped_Pieces, Tempo, Texel's_Tuning_Method, King_Pawn_Tropism, King_Centralization, Rule_of_the_Square, Unstoppable_Passer, Passed_Pawn, Outside_Passed_Pawn, Tarrasch_Rule, Bishops_of_Opposite_Colors, Wrong_Color_Bishop_and_Rook_Pawn, Queen_versus_Pawn, KBNK_Endgame, Mop-up_Evaluation, Pawn_Endgame, Corresponding_Squares, Fortress, Zugzwang, Blockage_Detection, Outposts, Bad_Bishop, Material, Evaluation_of_Pieces, Crafty, Fruit, Glaurung, Rybka, ICGA_Journal. (Note: the wiki is currently a read-only recovery mirror; content is intact.)

---

## 2. Novelty filter — what morue has ALREADY tried/surveyed (do not redo)

From `EXPERIMENTS.md`, `experiments/e4/e4-research-eval.md`, `e4-research-search.md`, `experiments/e5/*`:

- **Merged:** tapered king PST (E1-H1), bishop pair +40 (E2-a), TT+killers+null-move+draw knowledge (A1).
- **Tried, negative/failed bars:** passed-pawn rank bonus (E1-H2, exhaustive 120k-table search — net-negative because PAWN_TABLE already prices advancement), pawn shield (E2-b), doubled+isolated pawns (E2-c, failed bars though full MAE −0.65%), rook open/semi-open file (E2-d). Lesson recorded: single classic terms move metrics ~0.1–0.7%; size pre-registered bars accordingly.
- **Implemented in E5 worktrees:** e5a passed pawns, e5b drawish scales (OCB 32/128, wrong-colored bishop + rook pawn → 0 with Uri's-rule/Chebyshev gate, lone minor/KNNvK → 0, KR-vs-minor 64/128), e5c mop-up (Chess 4.x `4.7·CMD + 1.6·(14−MD)`) + king-pawn tropism 6:3:2.
- **Surveyed in E4 docs (considered):** king safety suite incl. attack units, mobility, space, tempo, outposts, bad bishop, Tarrasch rule, N-vs-B endgame, opposition/corresponding squares, blockage (as eval scale), trapped/threatened pieces, tapered-eval plumbing; search side: LMR, PVS, history, SEE, futility, verified null-move (David-Tabibi & Netanyahu, ICGA J 25(3)), singular extensions, multi-cut, check extensions; Reckless borrow-list (corrhist, continuation histories, staged movepicker, aspiration, score smoothing, draw randomization, GHI).
- **Already present:** null-move guard `has_non_pawn_material` (zugzwang guard), draw knowledge, mop-up, corrhist (per mission brief).

Everything in §3 is **outside** this set (or a genuinely new angle on it, flagged as such).

---

## 3. Top-10 prioritized NOVEL ideas

Complexity legend (morue's own, from `e4-research-eval.md`): **Low** = square arithmetic/short loops on the 64-array + piece lists; **Medium** = attack ray-scans reusing move-gen deltas, or per-pawn multi-file scans; **High** = incremental attack tables / bitboard fills (not recommended on mailbox).

Measurement mapping uses morue's canonical panel (`METRICS.md`): `static_mae_dev` / `static_mae_heldout` (lichess cloud-eval cp labels, depth ≥ 30; buckets: equal \|label\|<100, endgame <10 pieces, decisive \|label\|≥300), `search_mae_200ms` / `search_spearman_200ms` / `search_sign_200ms`, `gate_sf1800_200ms` / `gate_sf2500_200ms` (40-game book-exit paired vs SF19 skill levels + Syzygy adjudication), `bench_nodes_d8`. "Endgame gate suite" = proposed new gate from EPD resources, see §5.

---

### Idea 1 — Embedded endgame bitbases probed as interior-node recognizers deep in search + WDL×progress-heuristic combination

1. **What:** Store tiny perfect-knowledge endgame tables **in RAM** (1 bit/position win/not-win, or 2 bits won/draw/loss/invalid) and probe them **inside the search at interior nodes**, not just at the root. KPK needs only **12 KB per side** (64×64×4×6 = 98 304 configs per wing; always win-or-draw for the pawn side). Extendable to other cheap signatures (KQKR, KRKN, KBBKN — the Scorpio/Patzer/Ghost/Kiwi/Yace bitbase ecosystem). Key insight from the literature: **WDL/bitbase info "lacks any sense of progress in won positions"** — so combine the bitbase result with heuristic progress scores (material, ply-distance to root, pawn closeness to promotion, distance of pieces to the opponent king), or probe full tablebases at the root for distance-to-mate. This is exactly the **interior-node recognizer** pattern (Slate 1984; Heinz 1998) applied to bitbases (Heinz 1999, as implemented in DarkThought with 4-men).
2. **Sources:**
   - https://www.chessprogramming.org/KPK (12 KB/side bitbase; "Boolean win or not information requires some distance heuristics though to ensure progress"; imperfect-heuristic recognizer code included)
   - https://www.chessprogramming.org/Endgame_Bitbases (1–2 bits/position, in RAM, "intended to use deep inside the search"; WDL + heuristic progress combination quote; Heinz 1999 ICCA Journal Vol. 22 No. 2, DarkThought)
   - https://www.chessprogramming.org/Interior_Node_Recognizer (Slate 1984 ICCA J. 7(4) "Interior-node Score Bounds"; Heinz 1998 ICCA J. 21(3) "Efficient Interior-Node Recognition")
   - https://www.chessprogramming.org/Endgame_Tablebases (bitbase metrics; probe = index → lookup; search = probe children; speed caveats)
   - https://computer-chess.org/doku.php?id=computer_chess:wiki:lists:egtbs_list (Eucalyptus **KPK bitbase generator**, Scorpio/Patzer/Ghost/Kiwi/Yace/Slow-Chess bitbases, Robbobases, Shredderbases, Pupsi 3-men oracle, Leapfrog generator algorithm)
   - Crafty precedent (probed 3-4-5-men EGTBs **during search, not just at root**): https://www.chessprogramming.org/Crafty (1997 ICGA description)
3. **Why for an eval-limited small engine:** your weakest measured bucket is endgames (<10 pieces, MAE 158.8 vs 108.1 equal). Bitbases replace *heuristic* eval with *perfect* knowledge at interior nodes in precisely that bucket — they don't just save nodes, they change what the search concludes (exact bounds instead of noisy static scores). KPK alone decides a large fraction of pawn-endgame transitions, which is where "should I trade into this ending" decisions are made. The progress-heuristic combination fixes the classic failure mode (engine knows it's won but drifts/repeats because WDL has no gradient).
4. **Complexity on 64-array:** **Medium.** Index arithmetic on square numbers (king squares + pawn square + side-to-move + wing) → flat `static` array lookup; no bitboards needed. Table can be embedded precomputed or generated at startup by retrograde analysis over the 98 304 configs (the KPK page and ICCA J. KPK series document the algorithms; Eucalyptus generator listed on computer-chess.org can produce reference data). Probing at interior nodes = one material-signature check + array read. Guard: only probe when the material signature matches exactly; keep root probe for best-move selection (probe children).
5. **How to measure:**
   - **Static/exhaustive:** verify the embedded KPK table against all 98 304 configs per wing (truth from an independent generator, e.g. Eucalyptus) — 100% agreement required; then static MAE on the endgame bucket should drop mechanically.
   - **Search MAE:** `search_mae_200ms` on an endgame-bucket split of `sample_dev.tsv` (positions with ≤ 6 pieces incl. KPK) — expect large gains since lichess labels there are TB-backed.
   - **Endgame gate suite:** KPK/KQKR positions from EPD suites (§5) at fixed movetime; solve-rate and score-sign agreement vs tablebase truth.
   - **Slow loop:** `gate_sf1800/2500_200ms` winrate; watch specifically for fewer drawn/drifted won endgames (adjudication logs).

---

### Idea 2 — Blockage (ram-fence) + fortress recognizers WITH search interaction (interior-node `beta = DRAW_SCORE` narrowing)

1. **What:** Statically detect rammed/blocked pawn structures (a "ram fence": own fixed pawns + opponent pawn attacks dividing the board into two disconnected regions, kings permanently locked out) and fortress patterns, then use them **inside the search as interior-node recognizers** that prune or narrow the window — published code:
   ```c
   if ( beta > DRAW_SCORE ) {
     if ( blockage() ) {
       if ( alpha >= DRAW_SCORE ) return DRAW_SCORE;
       beta = DRAW_SCORE;   // narrow the window
     }
   }
   ```
   Fortress detection generalizes this: material configuration + pawn-structure properties → **scale the winning advantage toward the draw score 0** in eval or recognizers ("the fuzzier the heuristics, the less the draw scaling"). Programs without this knowledge "seem to claim a winning advantage, although they are not able to achieve the win."
2. **Sources:**
   - https://www.chessprogramming.org/Blockage_Detection (definition, ram fence, the search-application code above; "best not only applied in leaf node evaluation, but as interior node recognizer")
   - https://www.chessprogramming.org/Fortress (eval/interior-node detection strategy; scaling toward zero; R-vs-Q fortress sample pattern)
   - https://www.chessprogramming.org/Interior_Node_Recognizer (Slate 1984 ICCA J. 7(4); Heinz 1998 ICCA J. 21(3))
   - https://www.chessprogramming.org/Endgame ("Special Knowledge": Blockage Detection, Draw Evaluation — activated below a material threshold)
   - Related on computer-chess.org: an engine named "Fortress" exists in the download list (`computer_chess:wiki:download:engine_download_list`)
3. **Why for an eval-limited small engine:** E5-b already scales *material signatures* (OCB, wrong-bishop+RP, KR-vs-minor). What's missing is the **pawn-structure** side: blocked pawn endgames and fortresses where material says +2..+4 but the position is drawn. Your endgame-bucket MAE gap is largely overestimated winning chances in exactly such positions; a recognizer that caps the score at DRAW_SCORE changes what search concludes (not just leaf eval), and it makes the engine *avoid entering* such endings when ahead. Note E4 §1.19 surveyed blockage only as an eval scale factor — the search-interaction form is the novel part.
4. **Complexity:** **Low–Medium.** Ram-fence detection = per-pawn front-square occupancy + pawn-attack maps (ray scans reuse move-gen deltas) + a flood-fill/region check on the 64-array (simple BFS over squares, no bitboards). Fortress patterns = small predicate list over material census (already built in E5-b's `SideCensus`) + king/pawn square relations.
5. **How to measure:**
   - **Static MAE:** endgame bucket + a new "blocked/fortress" bucket (positions with rammed pawns, e.g. from `fine`/`speelman`/`ece3` EPDs) — expect MAE drop where labels say 0.00 but morue says +200.
   - **Search MAE:** `search_mae_200ms` on the blocked-pawn bucket; check score-sign flips vs labels.
   - **Endgame gate suite:** blocked/fortress positions from EPDs (§5) — solve-rate at fixed nodes; specifically test "engine ahead in material but position drawn" cases.
   - **Guard metric:** ensure no clear-win position (label ≥ +300) ever gets capped (mirror E5-b's "scales must never flip a clear win" guard).

---

### Idea 3 — KQKP (queen vs pawn on the 7th) stalemate recognizer + KBNK correct-corner mop-up table

1. **What:** Two concrete endgame knowledge packs:
   - **Queen vs pawn on 7th rank (KQKP):** usually won, but **rook-pawn and bishop-pawn on the 7th are stalemate draws** with the defending king in the corner. Published win area for the rook-pawn case: attacking king needs **Chebyshev distance ≥ 4 to the promotion square AND Manhattan distance < 8**; bishop-pawn case splits into lee/luff sub-cases with critical squares; discovered-check exceptions exist. Encode as a recognizer: if the defender's pawn is a RP/BP on the 7th and the attacking king is outside the win area → scale toward draw.
   - **KBNK:** mate is only possible in the corner **of the bishop's square color** → use a separate PST/table for the *opponent king* driving it to the correct corner (published Manhattan corner-distance table + bit-trick code; SF-classic `KBNKMateTable` does the same).
2. **Sources:**
   - https://www.chessprogramming.org/Queen_versus_Pawn (rook-pawn/bishop-pawn on 7th stalemate motives; Chebyshev ≥4 & Manhattan <8 win area; lee/luff critical squares; "often occurs after a KPKP pawn race with unstoppable passers")
   - https://www.chessprogramming.org/KBNK_Endgame (correct-corner requirement; corner-distance Manhattan table + code by Gerd Isenberg)
   - https://www.chessprogramming.org/Mop-up_Evaluation (context: mop-up terms; Chess 4.x formula — already in E5-c)
   - https://www.chessprogramming.org/Endgame (Pieces list: Queen versus Pawn, KBNK Endgame)
3. **Why for an eval-limited small engine:** KQKP arises directly out of the pawn races your passed-pawn work (E5-a) creates — "should I promote/allow promotion" decisions are exactly where a small engine without this knowledge hangs queens or claims wins in drawn stalemate traps. KBNK correct-corner is a pure conversion fix: E5-c's generic mop-up pushes to *any* corner; the bishop-color refinement prevents the classic "drove the king to the wrong corner and stalemated/drew" failure. Both are perfect-knowledge-flavored terms that change WHAT is evaluated in endgames.
4. **Complexity:** **Low.** KQKP = material signature (K+Q vs K+P) + pawn file/rank check + two distance computations (Chebyshev/Manhattan on square indices). KBNK = material signature + bishop square color + a 64-entry corner-distance table (precomputed const array).
5. **How to measure:**
   - **Static MAE:** new buckets "KQKP" and "KBNK" (extract from lichess dev sample by material signature; labels there are TB-backed) — expect large MAE drops; verify sign agreement on drawn KQKP positions.
   - **Endgame gate suite:** KQKP/KBNK positions from `tb`/`ece3`/`eg` EPDs (§5); KBNK: mate-in-N solve rate at fixed depth (does the engine mate in the correct corner?).
   - **Slow loop:** gate winrate; inspect conversion of KBNK/KQKP wins in game logs (Syzygy adjudication will flag wrong-corner drifts as draws).

---

### Idea 4 — Dynamic material / imbalance tables (Kaufman-style) + "trade pieces, not pawns, when ahead" + Rybka-style imbalance tables

1. **What:** Replace flat piece values with **material-signature-dependent values**: knights gain value with many pawns on the board, rooks gain value as pawns disappear; penalize the rook pair (Kaufman's "principle of redundancy") and the knight pair; devalue rook pawns vs center pawns; score specific imbalances (R vs two minors, Q vs two rooks/three pieces, three pawns vs a piece) from statistical tables. Plus the **Chess 4.5 material-hash trick**: when ahead, *encourage exchanging pieces but not pawns* (hash the material signature and adjust). Rybka-era engines shipped exactly such **material- and material-imbalance tables** (public via the Strelka/Ippolit disclosures); Myrddin's changelog shows the same tuning direction (queen 900→950, minor 310→320, bishop pair 20→30).
2. **Sources:**
   - https://www.chessprogramming.org/Material ("increase the values of rooks when there are less pawns… prefer knights when there are many pawns. Larry Kaufman performed statistical tests"; rook-pair redundancy penalty; knight-pair penalty; rook-pawn devaluation; imbalances list; "encourage exchanging pieces but no pawns if ahead, see the hashing approach of Chess 4.5"; Material Hash Table / Material Tables; publications: Kaufman 1994 *Computer Chess Reports* 4(2) "The Relative Value of the Pieces"; Sturman 1996 ICCA J. 19(2) "Beware the Bishop Pair"; Timoshchenko 1993 ICCA J. 16(4) "Bishop or Knight?")
   - https://www.chessprogramming.org/Rybka → "Program Internals" (material- and material-imbalance tables; Larry Kaufman as evaluation expert on Rybka 3; Zach Wegner's Rybka-1-beta-vs-Fruit eval comparison; Mark Watkins "BB+" follow-ups)
   - https://www.chessprogramming.org/Evaluation_of_Pieces (knight: "decreasing value as pawns disappear"; rook: "increasing value as pawns disappear")
   - https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index (v0.84: Q 900→950, minor 310→320, bishop pair 20→30)
3. **Why for an eval-limited small engine:** your worst measured bucket is **decisive positions (MAE ≈ 405 cp)** — mispriced material imbalances are a prime suspect, and flat values systematically misjudge endgame transitions ("up a piece, trade everything" vs "keep pawns"). The trade-pieces-not-pawns-when-ahead rule directly improves conversion in your weakest bucket (endgames) without any search change. It also gives Texel-style tuning (§idea 6) a compact, high-leverage parameter space (a small signature→value table instead of dozens of term weights).
4. **Complexity:** **Low.** Material census already exists (E5-b `SideCensus`); add pawn-count buckets and a small const lookup table indexed by (piece counts, pawn count bucket); optional material-signature hash for the trade-down bonus. All integer arithmetic on the 64-array piece lists.
5. **How to measure:**
   - **Static MAE:** decisive bucket (\|label\|≥300) and a new "imbalance" bucket (R-vs-2-minors, Q-vs-2R, etc., extracted by material signature from dev sample) — this is where flat material hurts most.
   - **Endgame bucket MAE:** the trade-down rule should show up as better scores in won-endgame transitions.
   - **Search MAE + gates:** `search_mae_200ms`, then `gate_sf1800/2500_200ms` winrate (conversion of won positions is the slow-loop signal).
   - Pre-register small bars (E1/E2 lesson: expect 0.1–0.7% per change; batch several imbalance entries per experiment).

---

### Idea 5 — "Sense of progress" terms for won endgames (Glaurung/Tord philosophy) — ply-to-root, pawn-closeness-to-promotion, piece-to-enemy-king distance

1. **What:** Tord Romstad's stated Glaurung eval philosophy is **orthogonality, continuity, sense of progress, and good worst-case behavior**, with tapered eval for smooth phase transition. Concretely for won endgames: add small bonuses that reward *making progress* — decreasing ply-distance from the root (anti-repetition/anti-drift), pawn closeness to promotion, and piece proximity to the enemy king — and combine them with any WDL/bitbase score (see Idea 1: "WDL information… lacks any sense of progress in won positions. Therefor, programs either probe full tablebases at the root… or combine WDL-scores with heuristic evaluation scores, considering material, ply-distance to the root, pawn closeness to promotion, distance of pieces to opponent king").
2. **Sources:**
   - https://www.chessprogramming.org/Glaurung ("Evaluation" section: orthogonality, continuity, sense of progress, good worst-case behavior; tapered eval)
   - https://www.chessprogramming.org/Endgame_Bitbases (the WDL-lacks-progress quote and the exact list of progress heuristics)
   - https://www.chessprogramming.org/Tapered_Eval / https://www.chessprogramming.org/Evaluation (game-phase handling; evaluation discontinuity)
3. **Why for an eval-limited small engine:** an eval-limited engine's classic endgame failure is not misevaluating the position but **failing to convert**: repeating moves, shuffling the king, letting the 50-move clock run out, because no term rewards progress. Progress terms are cheap distance arithmetic and directly raise win-conversion in the gate games — a strength gain that does not depend on searching deeper. They also compose with Idea 1 (bitbase WDL + progress) and with your existing draw knowledge (50-move clock buckets).
4. **Complexity:** **Low.** Ply-from-root is a search parameter passed to eval (or a TT/root-ply field); pawn-closeness = rank of most advanced passer; piece-to-king distance = Chebyshev over piece lists. Gate everything on "winning side + low material" like E5-c's mop-up gate.
5. **How to measure:**
   - **Slow loop (primary):** `gate_sf1800/2500_200ms` — track conversion rate of won endgames and draw-by-50-move/repetition frequency in game logs (Syzygy-adjudicated games make this visible).
   - **Search MAE:** `search_mae_200ms` on endgame bucket — progress terms should reduce score oscillation across iterations (watch `search_depth_mean_200ms` stability).
   - **Static MAE:** endgame bucket (small effect expected; the term is mostly search-behavioral — pre-register accordingly).

---

### Idea 6 — Texel-style automated JOINT weight tuning on your existing MAE harness

1. **What:** Fit **all** eval term weights jointly by discrete local search (coordinate descent / Gauss-Newton / conjugate gradient over integer parameters) minimizing the average error between quiescence-search score and game result — the **Texel tuning method** (logistic regression with a single scaling constant K fit once; positions extracted from fast self-play games, excluding book positions and mate scores). Precedent hosted right on computer-chess.org: **Frank-Walter** ("Mostly Piece-Square value based evaluation (tuned using texels tuning method)") and **Myrddin v0.88** ("Created rudimentary tuning system and tuned all eval parameters except PSTs"). Kaufman's material values came from the same statistical spirit.
2. **Sources:**
   - https://www.chessprogramming.org/Texel%27s_Tuning_Method (full method + pseudo-code: 64k fast games → ~8.8M FENs; E = mean error vs result R∈{0,0.5,1} with qScore from quiescence; K fit once; integer params → local search; proposed by Ballicora 2009/Gaviota, applied by Österlund/Texel)
   - https://computer-chess.org/doku.php?id=computer_chess:engines:frank-walter:index ("tuned using texels tuning method")
   - https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index (v0.88 tuning system; v0.90 "Tuned PST files for the first time, and re-tuned all other eval terms")
   - https://www.chessprogramming.org/Material (Kaufman statistical tests on material configurations)
   - https://www.chessprogramming.org/Evaluation (tuning caveat: features must be independent, else "hidden dependencies make the evaluation hard to maintain with undesirable nonlinear effects" — see Idea 7)
3. **Why for an eval-limited small engine:** your E1/E2 record shows the bottleneck is **weight choice**, not term inventory: hand-picked single terms moved MAE 0.1–0.7% and failed pre-registered bars, while H2's exhaustive table search proved no per-rank passer table passes. Joint fitting over all weights (with your dev/heldout split discipline and sealed heldout) is the systematic answer — it uses your existing `hl_measure.py` MAE harness as the objective (lichess cloud cp labels ≈ the "result" signal; or true self-play results for the classic Texel setup). Philosophy fit: this is **discrete local search on integer weights of a handcrafted eval** — no neural net, no gradient descent through a network — so it is compatible with your HL "edit the eval code" stance; flag it in the experiment log either way.
4. **Complexity:** **Medium** (tooling, not engine code): a runner that evaluates N positions with parameter vector p (eval params already integers in `eval.rs`), plus a coordinate-descent loop; can reuse `sample_dev.tsv` and the existing MAE tooling. Engine-side change: route term weights through a params struct (small refactor).
5. **How to measure:** this idea *is* a measurement method — objective = `static_mae_dev` (tune on dev only), verification = sealed `static_mae_heldout` + `search_mae_200ms` + `gate_sf1800/2500_200ms` winrate, exactly your ship rule ("stays only if held-out MAE improves AND slow-loop winrate does not regress"). Pre-register the parameter set and the K constant protocol (Texel fits K once and never changes it).

---

### Idea 7 — Crafty-style eval refactor for tunability: mutually exclusive pawn classes + one consolidated passed-pawn eval

1. **What:** Crafty's late changelog describes a "complete re-factor of pawn evaluation code. There were too many overlapping terms that made tuning difficult. Now **a pawn is classified as one specific class, there is no overlap between classes**, which simplifies the code significantly… the passed pawn evaluation was rewritten and **consolidates all the passed pawn evaluation in one place**." Same direction in Myrddin v0.85 ("almost complete rewrite of the evaluation, in particular the pawn structure evaluation"). The Evaluation page warns the same thing from the theory side: with tuning, "features [must] be independent… hidden dependencies may otherwise make the evaluation function hard to maintain with undesirable nonlinear effects."
2. **Sources:**
   - https://www.chessprogramming.org/Crafty (changelog quote above; also 2008 CCC post: "I don't think there's anything remarkable in my evaluation… other than tuning adjustments")
   - https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index (v0.85 pawn-structure/king-safety rewrite; v0.83 passer-eval distance bugfix)
   - https://www.chessprogramming.org/Evaluation (first/second-order terms; feature-independence caveat for tuning)
   - https://www.chessprogramming.org/Pawn_Structure (the full pawn-term taxonomy to partition into exclusive classes: backward, candidate passer, doubled, faker, hidden passer, isolated, passed, sentry, connected, hanging, chain, islands, majority, holes, weak pawns…)
3. **Why for an eval-limited small engine:** your HL loop edits eval code from worst-error MAE feedback. Overlapping terms make attribution noisy — e.g. E1-H2's passer residuals "flip sign by subset" because PAWN_TABLE advancement pricing overlapped the new bonus; E2-c's doubled+isolated interacted with existing terms. Exclusive pawn classes + a single passer-eval site make each MAE residual attributable to one term, which is exactly what your feedback-driven workflow needs, and it prepares the ground for Idea 6 (joint tuning converges better with independent features).
4. **Complexity:** **Medium** (refactor of `eval.rs` pawn section; no new board machinery). Behavior-preserving first (pure refactor, MAE must be bit-identical), then re-tune.
5. **How to measure:**
   - Refactor step: `static_mae_dev` must be **bit-identical** (regression test), `bench_nodes_d8` unchanged.
   - After re-tuning individual classes: per-bucket MAE (pawn-heavy bucket), worst-error backlog clarity (qualitative but central to your HL loop), and `static_mae_heldout` + gates for any weight change.

---

### Idea 8 — Small-piece term pack (cheap eval content not yet tried)

1. **What:** A batch of small, independent eval terms, each Low complexity, sourced from the per-piece reference and engine changelogs:
   - **Penalty for having no pawns** (avoid trading down into pawnless endgames like R-vs-minor) — Myrddin v0.83.
   - **Significant bonus for pawns on the 7th rank** — Myrddin v0.89 (distinct from rank-based passer bonuses: it prices *imminent promotion*).
   - **Rook blocked by own uncastled king** penalty; **rooks defending each other** bonus (Rebel uses a PST for this); small bonus for rook sharing a file with the enemy queen.
   - **Queen early-development penalty**.
   - **Knight defended by a pawn** marginal bonus; **undefended minor piece** penalty (Stockfish); **Crafty's knight-blocks-c-pawn penalty** (Nc3 with pawns c2+d4 and no e4-pawn); knight mobility omitting squares controlled by enemy pawns.
   - **d/e pawns blocked on their initial squares** penalty.
   - **Trapped-piece patterns with published values:** bishop on h7 blocked by f7+g6 pawns ≈ **−150**; bishop h6 with g5+f6 ≈ −50; knight h8 with h7/f7 pawn; knight h7 with g7+h6 (or g7+f6); rook h1/g1/h2/g2 hemmed in by own king on f1/g1 ≈ −40.
2. **Sources:**
   - https://www.chessprogramming.org/Evaluation_of_Pieces (per-piece quick reference with engine attributions: Crafty, Fruit, Stockfish, Rebel)
   - https://www.chessprogramming.org/Trapped_Pieces (the concrete penalty list above)
   - https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index (v0.83 no-pawns penalty; v0.89 7th-rank pawn increase + bishop outposts)
   - https://www.chessprogramming.org/Pawn_Structure (outposts, rook on (semi-)open file as pawn-structure-dependent terms)
3. **Why for an eval-limited small engine:** none of these are in your E4 top-8 or E1/E2/E5 experiments (E4 §1.20 only name-drops trapped/threatened pieces). They are independent, cheap, and each removes a specific class of static-eval error; the **no-pawns penalty** and **7th-rank pawn bonus** directly shape endgame-transition decisions (your weakest bucket). Batch them 3–4 per experiment per your E1/E2 parallel-batch pattern, with bars sized for 0.1–0.7% effects.
4. **Complexity:** **Low** each (square relations, piece-list scans, small const tables).
5. **How to measure:** `static_mae_dev` full + per-bucket (equal/endgame/decisive) with worst-error inspection feeding your heuristic backlog; `static_mae_heldout` spot-check; `search_mae_200ms`; gates for any merged batch. Pre-register per-term targets like E2 did.

---

### Idea 9 — Extended pawn-structure terms that add NEW information (hanging pawns, islands, holes, color weakness, candidate/hidden passers)

1. **What:** Beyond the doubled/isolated/backward you already tried (E2-c), the pawn-structure taxonomy includes terms that carry information your current eval lacks: **hanging pawns** (neighboring pawns on adjacent files with no support), **pawn islands** count, **holes** (squares no own pawn can ever defend → outpost targets), **color weakness** (pawns fixed on one color vs the opponent's bishop), **candidate passed pawn** (passer-to-be if a lever exchange happens), **hidden passed pawn**, **sentry/faker** patterns, **minority attack** structure.
2. **Sources:**
   - https://www.chessprogramming.org/Pawn_Structure (full standard-terms list: single pawns — backward, candidate passer, doubled, faker, hidden passer, isolated, passed, sentry; groups — blockage, connected, hanging, minority attack, chain, islands, majority; general — holes, pawn center, pawn race, weak pawns; dependent — bad bishop, color weakness, king-pawn tropism, outposts, rook on (semi-)open file)
   - https://www.chessprogramming.org/Passed_Pawn (candidate/hidden/protected/connected passers; stop & telestop control; "in case of doubled pawns, it is wrong to score the back twin as passed")
   - https://www.chessprogramming.org/Outposts (holes → outposts)
   - https://www.chessprogramming.org/Bad_Bishop (color weakness interaction; Crafty's forward-mobility rule)
3. **Why for an eval-limited small engine:** E1-H2 proved a *pure rank bonus* for passers is net-negative because your PAWN_TABLE already prices advancement — but **candidate/hidden passers and stop/telestop control add genuinely new information** (lever potential, blockade status) rather than re-pricing rank. Holes/color-weakness interact with your bishop pair term and give the eval a positional memory that PSTs lack. These are the terms that decide pawn-heavy endgames (your <10-piece bucket).
4. **Complexity:** **Low–Medium** (per-pawn neighbor-file scans; per-color file pawn counts make open/half-open tests O(1); hole detection = pawn-attack ray scans).
5. **How to measure:** static MAE on a **pawn-heavy bucket** (many pawns, few pieces) + endgame bucket; worst-error inspection on positions with hanging pawns/holes; `search_mae_200ms`; gates. Beware double-counting with E5-a passer terms (E4 pitfall list applies).

---

### Idea 10 — Pawn-ending search pack: transition extension on last-piece capture (Rebel-style) + TT emphasis + null-move test positions

1. **What:** Pawn endings are a different game domain: low mobility, zugzwang, opposition/corresponding squares, triangulation. Published practice: (a) **switch null-move pruning off in pawn endings** (your `has_non_pawn_material` guard already approximates this; verified null-move is in your E4 search survey §5); (b) **extend the search when the last piece is captured and the game transitions into an "unclear" pawn ending — Ed Schröder's Rebel extends by three plies, considering bounds**; (c) **TT is essential in pawn endings** (Lasker-Reichhelm/Fine #70 and Réti study positions reach astonishing depths only with TT); (d) the hard part is the eval *before* entering the pawn ending ("the main problem is the point where the chess engine has to decide whether to enter a certain pawn ending"). Plus a **null-move test-position suite** exists for regression-testing zugzwang handling.
2. **Sources:**
   - https://www.chessprogramming.org/Pawn_Endgame (null-move switching; Rebel +3-plies transition extension quote; TT essential, Lasker-Reichhelm/Réti; considerations list incl. opposition, corresponding squares, KPK db/rules)
   - https://www.chessprogramming.org/Zugzwang (null move fails in zugzwang, "most programs do not use null move in the late endings"; mutual zugzwang/Trébuchet; publications: Roycroft 1990 ICCA J. 13(4); Althöfer & Walter 1994 ICCA J. 17(2); **Plenkner 1995 ICCA J. 18(2) "A Null-Move Technique Impervious to Zugzwang"**; Haworth et al. 2001 ICGA J. 24(4) "Maximals and mzugs"; see-also: Null Move Test-Positions)
   - https://www.chessprogramming.org/Corresponding_Squares (why entering pawn endings is the hard decision; Moshammer's on-the-fly retrograde algorithm — bitboard-heavy, stretch goal only)
   - Your own survey already covers verified null-move: `experiments/e4/e4-research-search.md` §5 (David-Tabibi & Netanyahu, ICGA J. 25(3), arxiv 0808.1125)
3. **Why for an eval-limited small engine:** this changes **what the search finds** in pawn endings (not node speed): without the transition extension, the engine evaluates the pre-pawn-ending position with middlegame terms and misjudges whether to enter the ending — exactly the decision the Corresponding Squares page identifies as the hard one. Zugzwang/triangulation positions are where null-move-based search silently blunders in K+P endgames.
4. **Complexity:** **Low** (a material-transition detector in make/unmake or search entry + depth extension conditional; test-suite runner for null-move positions). Corresponding-squares proper is **High** on a mailbox board (Moshammer's algorithm is bitboard-based) — treat as stretch goal or skip.
5. **How to measure:**
   - **Search MAE:** `search_mae_200ms` on a **pawn-ending bucket** (K+P only positions from dev sample); watch score stability across depths.
   - **Null-move test positions** (linked from the Zugzwang page) as a correctness suite: positions where null move fails due to zugzwang must not be cut.
   - **Endgame gate suite:** pawn-ending EPDs (`speelman`, `ece3`, `fine`, `eg` — §5) solve-rate at fixed nodes; gate winrate for conversion.

---

## 4. How strong engines evaluate ENDGAMES specifically (synthesis from the scouted sources)

The user cares about endgame planning; this is what the ICCA-ecosystem sources say strong engines do:

1. **Activate special endgame knowledge below a material threshold** — "Usually chess engines activate this special Endgame knowledge as soon as the material on board reaches a certain lower-bound" (https://www.chessprogramming.org/Endgame). The knowledge menu: blockage detection, draw evaluation, mop-up; king & pawns: corresponding squares, king centralization, king-pawn tropism, KPK, rule of the square; pieces: opposite-colored bishops, wrong-color bishop + rook pawn, bishop vs knight, KBNK, KRK, rook/queen endgames, queen vs pawn.
2. **Probe perfect knowledge deep in the search, not just at the root** — Crafty's 1997 ICGA description: it "uses 3-4-5 piece endgame databases during the search (not just at the root of the tree)" (https://www.chessprogramming.org/Crafty). Bitbases (1–2 bits/position) exist precisely so this probing fits in RAM and cache (https://www.chessprogramming.org/Endgame_Bitbases, https://www.chessprogramming.org/Endgame_Tablebases).
3. **Combine WDL with heuristic progress scores** — bitbases/tablebases give win/draw/loss but "lack any sense of progress"; strong engines add material, ply-distance-to-root, pawn-closeness-to-promotion, piece-distance-to-king terms, or probe full DTM tablebases at the root (https://www.chessprogramming.org/Endgame_Bitbases). Heinz implemented exactly this with 4-men bitbases in DarkThought (ICCA J. 22(2), 1999).
4. **Use interior-node recognizers** — eval-like functions called at interior nodes to prune or narrow bounds when perfect knowledge exists (Slate, ICCA J. 7(4), 1984; Heinz, ICCA J. 21(3), 1998: https://www.chessprogramming.org/Interior_Node_Recognizer). Blockage detection is explicitly recommended "not only in leaf node evaluation, but as interior node recognizer" with `beta = DRAW_SCORE` narrowing code (https://www.chessprogramming.org/Blockage_Detection).
5. **Encode drawn fortresses in the eval because search cannot see them** — wrong-color bishop + rook pawn is "one of typical drawn fortress positions that need to be encoded in the evaluation function, as search would not evaluate them properly" (https://www.chessprogramming.org/Wrong_Color_Bishop_and_Rook_Pawn); fortress detection scales the advantage toward zero in eval/recognizers (https://www.chessprogramming.org/Fortress); opposite-colored-bishop endings get material scaled down, with winning chances only via passers on both wings or connected passers (https://www.chessprogramming.org/Bishops_of_Opposite_Colors).
6. **Change king evaluation completely in the endgame** — middlegame: king on the edge is bad; endgame: king centralization is good (endgame PST on center distance, tapered against the MG table) and king-pawn tropism (weighted 6:3:2 Manhattan distance to pawns, Bobby/Demoschach) drives king activity (https://www.chessprogramming.org/King_Centralization, https://www.chessprogramming.org/King_Pawn_Tropism). Mop-up drives the *losing* king to the edge/corner with weighted Chebyshev+Manhattan terms (Chess 4.x: `4.7·CMD + 1.6·(14−MD)`) and, for KBNK, to the corner **of the bishop's color** (https://www.chessprogramming.org/Mop-up_Evaluation, https://www.chessprogramming.org/KBNK_Endgame).
7. **Handle pawn endings as a separate domain** — switch off null-move pruning, extend on transition into unclear pawn endings (Rebel +3 plies), rely on TT (Lasker-Reichhelm, Réti) (https://www.chessprogramming.org/Pawn_Endgame); zugzwang is the reason null move fails late (https://www.chessprogramming.org/Zugzwang).
8. **Price passed pawns with king geometry** — rule of the square / unstoppable passer as a one-line Chebyshev test ("can this pawn run and promote before the opposing king can get there?" — Crafty, one line of code), stop/telestop control, outside passer (Crafty's decoy passer on a/h files), Tarrasch rule (rooks behind passers) (https://www.chessprogramming.org/Rule_of_the_Square, https://www.chessprogramming.org/Unstoppable_Passer, https://www.chessprogramming.org/Outside_Passed_Pawn, https://www.chessprogramming.org/Tarrasch_Rule, https://www.chessprogramming.org/Crafty).
9. **Know the specific theoretical draws/wins** — KQKP stalemate areas for RP/BP on the 7th (https://www.chessprogramming.org/Queen_versus_Pawn), KPK bitbase or heuristic recognizers (https://www.chessprogramming.org/KPK), KNNvK draw, KR-vs-minor drawishness (https://www.chessprogramming.org/Endgame).
10. **Taper everything** — Glaurung's tapered eval for "smooth transition between game phases" under a philosophy of orthogonality, continuity, sense of progress, worst-case behavior (https://www.chessprogramming.org/Glaurung); Fruit's phase formula `eval = (opening·(256−phase) + endgame·phase)/256` (referenced in your E4 doc).

---

## 5. Measurement resources found on computer-chess.org (build an endgame gate suite)

Your panel (`METRICS.md`) has static MAE (dev/heldout, with equal/endgame/decisive buckets), search MAE @200 ms, and book-exit winrate gates vs SF1800/2500 — but **no endgame-specific gate**. computer-chess.org hosts exactly the raw material for one:

- **EPD suite catalog:** https://computer-chess.org/doku.php?id=computer_chess:wiki:download:epd_contents — endgame suites: `ece3` (1797 pos, Encyclopedia of Chess Endgames vol. 3), `eg` (2826, A. Herrmann), `eigenmann_endgame_test` (100, W. Eigenmann), `tb` (628), `mes` (1258), `jenoban` (202), `speelman` (167), `fine` (47), `endtest` (16), `gmg3` (63); positional/middlegame: `ambbm` (175), `mg` (3744), `gmg1/2`, `okelly` (184), `iq81` (182).
- **Bulk download:** https://computer-chess.org/doku.php?id=computer_chess:wiki:download:index — "Mega-EPD Testsuite Download" (70 suites incl. wacnew, nolot, covax, fine, iq, okelly; 7-Zip).
- **Eigenmann endgame tests** also via Glarean Magazine, linked from https://computer-chess.org/doku.php?id=computer_chess:wiki:links. Note the Myrddin page reports only **51/100 on the Eigenmann endgame suite** — evidence these suites discriminate small engines hard (https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index).
- **KPK exhaustive check:** all 98 304 configs/wing vs an independent bitbase (Eucalyptus KPK generator listed at https://computer-chess.org/doku.php?id=computer_chess:wiki:lists:egtbs_list) — a perfect unit test for Idea 1.
- **Null-move test positions** (zugzwang cases where null move fails), linked from https://www.chessprogramming.org/Zugzwang — regression suite for Idea 10.
- Suggested new panel rows: `endgame_gate_epd_<suite>_<movetime>` (solve-rate @ fixed nodes/movetime on EPD subsets), `static_mae_kpk_exhaustive`, `search_mae_pawnending_200ms` — appended to `experiments/metrics.csv` with protocol tags per your rules.

---

## 6. Tournament / WCCC nuggets (what winners did)

- **ACM 1984 (predecessor of the WCCC), last round: Nuchess (2/3) vs Cray Blitz (3/3)** — the decisive position (`2n1k1r1/p7/3B1Rp1/2P2pKp/8/4P1P1/5P1P/8 w - - 17 45`, after 44...Nc8) turned on **rule-of-the-square passer racing**, anatomized by Boris Baczynskyj (https://www.chessprogramming.org/Rule_of_the_Square). Endgame eval knowledge decided a championship.
- **Freedom and Papa used mobility as their PRIMARY evaluation term** (Tony Marsland's notes on Hayes & Levy, *The World Computer-Chess Championship*) — https://www.chessprogramming.org/Mobility. (Your E4 survey deprioritized mobility for cost on a mailbox board; the safe-mobility/knight-vs-pawn-squares variants are the cheap subset.)
- **WCCC 2005 Reykjavík: Fruit's breakthrough** (shared first; the Shredder–Fruit 0-1 round-5 game is reproduced on https://www.chessprogramming.org/Fruit). Vas Rajlich on Fruit 2.1's impact: "Rybka, Hiarcs, Fritz, Zappa, Spike, List… took a massive jump in its wake… I went through the Fruit 2.1 source code forwards and backwards and took many things… wild guess Rybka would be 20 rating points weaker had Fruit not appeared" (https://www.chessprogramming.org/Rybka) — i.e., **eval-term borrowing from open engines was the strength lever of that era**.
- **Rybka won WCCC 2007–2010** with **Larry Kaufman as evaluation expert** (Rybka 3) — his statistical material-value work underlies the imbalance-table idea (#4) (https://www.chessprogramming.org/Rybka, https://www.chessprogramming.org/Material).
- **Crafty** played WCCC 2004/2005/2006, won CCT1/5/6; its public description emphasizes full endpoint eval + EGTB probing during search (https://www.chessprogramming.org/Crafty).
- computer-chess.org's own tournament pages (FACE editions 7/10/12/15) are **crosstables only** — no strategic content (https://computer-chess.org/doku.php?id=computer_chess:tournaments:index).

---

## 7. ICCA/ICGA Journal primary sources (pointers)

- The **ICCA/ICGA Journal Database (PDF, via Wayback Machine) maintained by Heiner Marxen and Ernst A. Heinz** is linked from https://www.chessprogramming.org/ICGA_Journal — the place to read the primary articles below.
- Articles cited by the scouted pages (all ICCA Journal unless noted):
  - David Slate (1984), *Interior-node Score Bounds in a Brute-force Chess Program*, Vol. 7(4) — interior-node recognizers.
  - Ernst A. Heinz (1998), *Efficient Interior-Node Recognition*, Vol. 21(3); (1999), *Knowledgeable Encoding and Querying of Endgame Databases*, Vol. 22(2) — bitbases in DarkThought.
  - Ken Thompson (1996), *6-Piece Endgames*, Vol. 19(4); Ren Wu & Don Beal (2001), *Fast, Memory-efficient Retrograde Algorithms*, ICGA J. 24(3) — tablebase generation.
  - KPK series: Ard van Bergen (1985), *An Ulti-Mate Look at the KPK Data Base*, Vol. 8(4); van Bergen & van der Storm (1986), *The KPK Endgame: a Unit Correction*, Vol. 9(1); Max Bramer (1986), *KPK Endgame Databases: a Response From the Source*, Vol. 9(3); Hans Zellner (1989), *The KPK Database Revisited*, Vol. 12(2); earlier: Beal & Clarke (1980), Bramer (1980), Shapiro & Niblett (1982) in *Advances in Computer Chess*.
  - Zugzwang: John Roycroft (1990), *Identifying Three Types of Zugzwang*, Vol. 13(4); Althöfer & Walter (1994), *Weak Zugzwang: Statistics on some Chess Endgames*, Vol. 17(2); Stefan Plenkner (1995), *A Null-Move Technique Impervious to Zugzwang*, Vol. 18(2); Haworth, Karrer, Tamplin & Wirth (2001), *3-5-man chess: Maximals and mzugs*, ICGA J. 24(4).
  - Material/eval values: Larry Kaufman (1994), *The Relative Value of the Pieces*, Computer Chess Reports 4(2); Mark Sturman (1996), *Beware the Bishop Pair*, Vol. 19(2); Gennady Timoshchenko (1993), *Bishop or Knight?*, Vol. 16(4); Slate & Atkin (1977), *CHESS 4.5* (material hashing approach).
  - KRKN: Kopec & Niblett (1980), *How Hard is the Play of the King-Rook-King-Knight Ending?*, Advances in Computer Chess 2; Verhoef & Wesselius (1987), *Two-ply KRKN*, Vol. 10(4).
  - Robert Hyatt, *The history of BLITZ/CRAY-BLITZ/CRAFTY* (linked from the ICGA_Journal page).

---

## 8. Honorable mentions (found, lower priority / partially covered)

- **Outposts (knight + bishop)** — https://www.chessprogramming.org/Outposts; Myrddin v0.89 added bishop outposts, v0.83 used a PST for knight outposts (https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index). In your E4 survey §1.5; not yet tried.
- **Tempo bonus (side to move)** — https://www.chessprogramming.org/Tempo; damps depth-parity score oscillation, but **counterproductive in endgames (zugzwang)** — taper to 0. In E4 survey §1.10; not tried.
- **Mobility (safe variant)** — https://www.chessprogramming.org/Mobility; Slater's 350-game study correlates mobility with wins; knight mobility should omit squares controlled by enemy pawns; Fruit replaces queen mobility with king tropism (https://www.chessprogramming.org/Evaluation_of_Pieces). E4 survey §1.8 deprioritized it (Medium cost on mailbox; your move gen is 92% of search time) — if tried, use the cheap safe-mobility subset only.
- **Full king-safety attack-units suite (Toga/SF-style S-table)** — https://www.chessprogramming.org/King_Safety; your E2-b tried only the pawn-shield penalty (failed); the attack-units variant + E2-b's own documented follow-up ("condition the missing-shield penalty on an enemy rook/queen on that file") remain open. E4 survey §1.1 has the weights.
- **Full tapered eval for ALL terms** (not just king PST) — Fruit phase formula; Glaurung tapered eval; Myrddin v0.88. E4 doc §1.20 lists this as the prerequisite plumbing.
- **Corresponding squares on the fly (Moshammer)** — https://www.chessprogramming.org/Corresponding_Squares; retrograde, bitboard-based → **High** complexity on your board; stretch goal only. The page's key insight (the hard part is deciding whether to *enter* a pawn ending) is already captured in Idea 10.
- **Endgame classification keys** — "Chess Academy Endgame Classification (contains 176 different keys)" listed at https://computer-chess.org/doku.php?id=computer_chess:wiki:lists:egtbs_list — a framing idea: classify the endgame into a type and switch eval modes per type.
- **Pawn hash / eval hash / material hash, lazy eval** — speed-side (Myrddin v0.86/v0.93, v0.84/0.86); deprioritized per your finding that node savings don't convert to strength. Material hash is worth it only as an enabler for Idea 4's signature tables.
- **SecondChess** (https://computer-chess.org/doku.php?id=computer_chess:engines:secondchess:index) — didactical engine on the same 64-int array rep as morue with eval = material + PST only; useful as a minimal-reference implementation, not an idea source.
- **Winboard FAQ part C** (https://computer-chess.org/doku.php?id=winboard:faq:part_c) — EGTB usage FAQ incl. C.11 "why does the engine refuse to promote the pawn" (a known endgame-eval bug class worth a regression test).

---

## 9. Full source list

**computer-chess.org (ICCA site):**
- https://computer-chess.org/doku.php (main)
- https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index
- https://computer-chess.org/doku.php?id=computer_chess:engines:frank-walter:index
- https://computer-chess.org/doku.php?id=computer_chess:engines:secondchess:index
- https://computer-chess.org/doku.php?id=computer_chess:wiki:lists:egtbs_list
- https://computer-chess.org/doku.php?id=computer_chess:wiki:lists:chess_engine_list
- https://computer-chess.org/doku.php?id=computer_chess:wiki:lists:index
- https://computer-chess.org/doku.php?id=computer_chess:wiki:download:epd_contents
- https://computer-chess.org/doku.php?id=computer_chess:wiki:download:index
- https://computer-chess.org/doku.php?id=computer_chess:wiki:download:engine_download_list
- https://computer-chess.org/doku.php?id=computer_chess:wiki:links
- https://computer-chess.org/doku.php?id=computer_chess:tournaments:index (FACE editions 7/10/12/15 — crosstables only)
- https://computer-chess.org/doku.php?id=winboard:faq:index and `…:winboard:faq:part_c`, `…:part_d`

**Linked Chess Programming Wiki (chessprogramming.org) — all fetched this session:**
Evaluation · Endgame · KPK · Endgame_Bitbases · Endgame_Tablebases · Interior_Node_Recognizer · Mobility · King_Safety · Pawn_Structure · Trapped_Pieces · Tempo · Texel%27s_Tuning_Method · King_Pawn_Tropism · King_Centralization · Rule_of_the_Square · Unstoppable_Passer · Passed_Pawn · Outside_Passed_Pawn · Tarrasch_Rule · Bishops_of_Opposite_Colors · Wrong_Color_Bishop_and_Rook_Pawn · Queen_versus_Pawn · KBNK_Endgame · Mop-up_Evaluation · Pawn_Endgame · Corresponding_Squares · Fortress · Zugzwang · Blockage_Detection · Outposts · Bad_Bishop · Material · Evaluation_of_Pieces · Crafty · Fruit · Glaurung · Rybka · ICGA_Journal — each at `https://www.chessprogramming.org/<Page_Name>`.

**Local morue docs used for the novelty filter (read-only):** `EXPERIMENTS.md`, `METRICS.md`, `experiments/e4/e4-research-eval.md`, `experiments/e4/e4-research-search.md`, `experiments/e5/e5b-drawish-log.md`, `experiments/e5/e5c-mopup-log.md`.

---

*Scouting performed read-only; no repository files were modified. This report is the single output file: `experiments/icca-scout.md`.*
