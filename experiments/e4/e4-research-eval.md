# morue E4 — Survey of handcrafted evaluation terms beyond material + PST

**Context.** morue's static eval today: material + PST + tapered king PST + bishop pair (+40cp). Measured weakest category: **ENDGAMES (<10 pieces): MAE 158cp vs 107cp on equal positions**; overall static MAE vs lichess cloud eval ≈ **138cp**. This document surveys the classic handcrafted (non-neural) terms used by Crafty, Fruit, Glaurung, early Stockfish, Chess 4.x, TSCP/CPW-Engine and modern handcrafted engines (MadChess): mechanism, typical centipawn weights, sources, implementation complexity for morue's **offset-based 64-square array board (no bitboards)**, and known pitfalls. Research was read-only; no code was changed.

**Complexity legend (offset-based 64-square array, piece lists, no bitboards):**
- **Low** — pure square arithmetic and short loops: file/rank extraction from offsets, Chebyshev/Manhattan distances, per-file pawn counts, piece-list scans.
- **Medium** — needs attack ray-scans (reusing move-generation direction deltas) or per-pawn multi-file forward scans; fine at eval time without incremental tables.
- **High** — needs incrementally updated attack tables / bitboard fill algorithms; not recommended on a mailbox board.

---

## 1. Term-by-term survey

### 1.1 King safety (pawn shield, storm, exposed king, attack units) — middlegame term, taper to ~0 in endgame
- **Mechanism:** (a) *pawn shield*: penalty for each missing/advanced shield pawn in front of a castled king (f/g/h or a/b/c files), worse next to (semi-)open files; (b) *pawn storm*: penalty for advanced enemy pawns near the king — must stay **lower** than open-file penalties or storms backfire into blockades; (c) *exposed king / attack units*: count enemy attacks on the "king zone" (squares adjacent to the king + 2–3 squares in front), weighted per piece type, multiplied by an S-shaped table indexed by number of attackers; (d) *scaling* by attacker material, so the engine trades pieces when its own king is exposed; (e) *king tropism* (Crafty): distance-weighted bonus for enemy pieces near the king; (f) *virtual mobility*: temporarily treat the king as a queen to measure sliding-piece attacking chances.
- **Typical weights:** Toga-style: per attacked square in the king zone **N=20, B=20, R=40, Q=80 cp**; attackWeight[#attackers] = {1:0, 2:50, 3:75, 4:88, 5:94, 6:97, 7:99}%, score = valueOfAttacks × weight / 100. Stockfish-classic: attack units **minor=2, rook=3, queen=5** (+6 for a safe queen contact check) fed into an S-shaped SafetyTable up to **~500cp** (Glaurung 1.2's table goes to 650). Fruit: `KingAttackOpening=20`, units N1/B1/R2/Q4, `KingAttackWeight[16]` table, penalty = attack_tot × 20 × weight / 256; shelter weight 100% (`ShelterOpening=256`), storm `StormOpening=10`. Missing shield pawn typically **−10..−30cp each**, scaled by enemy material.
- **Sources:** https://chessprogramming.org/King_Safety · Fruit `eval.cpp`: https://github.com/Warpten/Fruit-2.1/blob/master/src/eval.cpp · Glaurung: https://github.com/phenri/glaurung · SF classic: https://github.com/official-stockfish/Stockfish/blob/sf_2.3.1/src/evaluate.cpp
- **Complexity:** **Medium** — king zone is 8–11 squares; attack detection via ray scans from the king square outward (reuse move-gen deltas) or from each attacker; no bitboards needed.
- **Pitfalls:** don't score king attack with only 1–2 attackers (table gives 0 for one attacker; wiki advises skipping at two); always scale by attacking material or the term dominates; storm penalties must stay below open-file penalties; taper to zero in endgames; tactical patterns (e.g. Bg5 sacrifices) are search territory.

### 1.2 Passed pawns (with king-distance interaction)
- **Mechanism:** bonus growing with rank (often a dedicated PST), modified by blockade/control of the **stop and telestop** squares, protected passer, connected passers, outside passer (decoy value), candidate passer, and **king distance** — own king close supports, enemy king close catches (king-pawn tropism); an *unstoppable* passer (rule of the square) gets a huge bonus.
- **Typical weights:** Fruit: **mg +10..+70, eg +20..+140** by rank; free passer +60 (`FreePasser=60`); unstoppable +800 (`UnstoppablePasser=800`); attacker-distance weight 5. MadChess (modern handcrafted): eg by rank **4/18/42/75/118/170**; free passer 8/34/77/138/216/311; unstoppable up to **775**. Overall classic range: mg +5..+70, eg +15..+170 by rank; unstoppable +700..+800.
- **Sources:** https://chessprogramming.org/Passed_Pawn · https://chessprogramming.org/Unstoppable_Passer · https://chessprogramming.org/Rule_of_the_Square · Fruit `eval.cpp` · https://www.madchess.net/tag/passed-pawn/
- **Complexity:** **Low–Medium** — per pawn, scan same + adjacent files forward (≤3×7 squares) for enemy pawns; Chebyshev distances to both kings are trivial arithmetic.
- **Pitfalls:** never score the **back twin of doubled pawns** as passed; check stop/telestop control (blockade) before granting the full bonus; race math must include side-to-move tempo and the double push: `min(5, dist(pawn,promo)) < dist(king,promo) − kingToMove`; "unstoppable" only when the defender has no pieces, or your own king controls the whole front span (Fruit's `king_passer`); with one enemy minor left a passer can still be blockaded — leave to search; outside-passer value is mostly decoy (drags the enemy king away).

### 1.3 Pawn structure: doubled / isolated / backward / chains & majorities
- **Mechanism:** *doubled* = more than one own pawn per file (penalty; Berliner: b-file doubling best, h-file worst; "crippled majority" devalues a majority); *isolated* = no own pawns on adjacent files (penalty bigger than backward, worse on a half-open file and in the center); *backward* = pawn no longer defensible by own pawns whose stop square is enemy-controlled (worse on half-open file; telestop weakness); *chains/majorities* = bonus for connected pawns and healthy pawn majorities, candidate passers.
- **Typical weights:** early programs penalized doubled pawns **−50cp** (half a pawn); modern typical: **doubled −10..−20, isolated −10..−15** (up to −20 in eg / on half-open file), **backward −8..−12** plus stop-square penalty; usually tapered, larger in the endgame.
- **Sources:** https://chessprogramming.org/Doubled_Pawn · https://chessprogramming.org/Isolated_Pawn · https://chessprogramming.org/Backward_Pawn · https://chessprogramming.org/Pawn_Structure
- **Complexity:** **Low–Medium** — per-pawn neighbor-file scans; per-color file pawn counts (8×2 ints) make open/half-open tests O(1).
- **Pitfalls:** IQP positions trade the weakness for mobility/space in the middlegame — taper the penalty or add compensation or the eval fights its own search; center isolani worse than wing isolani; doubled pawns can be acceptable when they open a file for rooks; backward-pawn definitions are subtle (mutually backward pairs, telestops); don't double-count with the passed-pawn term (a passer is not backward).

### 1.4 Rook on open / semi-open file (+ rook on 7th)
- **Mechanism:** bonus for a rook on a file with no pawns (open) or only enemy pawns (semi-open, typically **half** the open bonus); extra if the file bears on the enemy king; Rebel-style bonus for doubled rooks on an open file; separate rook-on-7th-rank bonus.
- **Typical weights:** open file **+8..+20cp** (early CHESS 4.x: open +8 / semi +3; Toga: +20 net of a closed-file penalty; **Fruit: open +20 / semi +10** both phases, +10/+20 extra on the (semi-)king file); rook on 7th: **Fruit +20 mg / +40 eg** (queen on 7th +10/+20).
- **Sources:** https://chessprogramming.org/Rook_on_Open_File · https://chessprogramming.org/Open_File · https://chessprogramming.org/Half-open_File · Fruit `eval.cpp`
- **Complexity:** **Low** — per-file pawn counts per color.
- **Pitfalls:** semi-open ≈ half of open; don't stack open-file + Tarrasch + 7th-rank bonuses on the same rook without tapering; a rook *in front of* an enemy passer can be correct (blockade) — see §1.12.

### 1.5 Knight outposts (and bishop outposts)
- **Mechanism:** bonus for a minor piece on a square in the opponent's half/center that is **defended by an own pawn and no longer attackable by enemy pawns** (Nimzowitsch: provokes pawn weaknesses on half-open files).
- **Typical weights:** Toga log manual: **+10cp** central knight outpost, up to **+16**; more if defended by two pawns or the opponent lacks minors to challenge it. SF-classic `OutpostBonus[64]` table: knights up to **+35** (d5/e5 area), bishops up to **+21**.
- **Sources:** https://chessprogramming.org/Outposts · SF classic `evaluate.cpp` (`OutpostBonus`)
- **Complexity:** **Low** — a handful of square checks per minor piece (own pawn behind it; enemy pawn attacks on the square).
- **Pitfalls:** the square must be genuinely pawn-proof (check enemy *pawn attacks*, not just absence of pawns); value drops if the opponent can challenge with a minor; avoid double-counting with center PSTs/mobility.

### 1.6 Bad bishop
- **Mechanism:** penalty when own pawns fixed on the bishop's color restrict its mobility (semi-permanent weakness). Crafty scores a bishop bad only if its **forward** mobility is impaired — a bishop outside the pawn chain (e.g. Bf5 in the Slav) is not bad.
- **Typical weights:** typical **−10..−20cp** scaled by the number of fixed own pawns on the bishop's color; Fruit: blocked bishop **−50** (`BlockedBishop=50`), trapped bishop **−100** (`TrappedBishop=100`).
- **Sources:** https://chessprogramming.org/Bad_Bishop (incl. Tord Romstad's 2006 forum post "Evaluating bad bishops") · Fruit `eval.cpp`
- **Complexity:** **Low** — count own pawns on the bishop's color; optional forward ray-scan.
- **Pitfalls:** don't penalize bishops outside their pawn chain; interacts with opposite-colored-bishop drawish scaling (§1.14) and mobility (avoid double counting); in blocked positions the N-vs-B term (§1.13) may already capture part of this.

### 1.7 Bishop pair (already present in morue at +40)
- **Mechanism:** flat bonus for having both bishops (disjoint square-color coverage; losing one introduces a color weakness).
- **Typical weights:** **Larry Kaufman: half a pawn = +50cp**, as part of a broader material system in which knights gain value with many pawns on the board; classic engines use **+30..+60**, often tapered. morue's flat +40 is inside the classic range.
- **Sources:** https://chessprogramming.org/Bishop_Pair (Kaufman 1999; Sturman "Beware the Bishop Pair") · Crafty `evaluate.c` (`TotalPieces(side,bishop) > 1`)
- **Complexity:** **Low**.
- **Pitfalls:** overvaluing in closed/blocked positions (Sturman's data mining shows the advantage shrinks in some material configurations); consider tapering mg/eg and interacting with the N-vs-B endgame term (§1.13) instead of a flat bonus.

### 1.8 Mobility
- **Mechanism:** per-piece bonus per (pseudo-legal, optionally "safe") move; weights differ per piece type and phase; table-based variants index by the number of attacked squares.
- **Typical weights:** Fruit per move (mg/eg): **N 4/4, B 5/5, R 2/4, Q 1/2, K 0/0**. Glaurung tables by attacked-square count: N −30..+30; B −30..+83; R mg −18..+33 / eg −30..+83; Q mg −10..+16 / eg −20..+30. SF-classic `MobilityBonus` (mg,eg): N −38..+38, B −25..+81, R −20..+32 mg / **−36..+118 eg**, Q −10..+20 mg / −18..+35 eg, internal weight S(252,344)/256. Crafty subtracts 8 for squares attacked by enemy pawns (safe mobility).
- **Sources:** https://chessprogramming.org/Mobility · Fruit `eval.cpp` · Glaurung `evaluate.cpp` · SF classic `evaluate.cpp` · Crafty `evaluate.c`
- **Complexity:** **Medium** — counting pseudo-legal moves per piece means running move-generation ray/offset loops at eval time (no incremental attack tables on a mailbox board); the most expensive term in this survey.
- **Pitfalls:** mobility can conflict with king safety (pieces drift away from defense); safe mobility needs enemy pawn-attack info; double counting with space/outposts/PST; keep weights small — mobility is a weak but broad signal (Slater 1950 correlation with winning).

### 1.9 Space
- **Mechanism:** bonus for controlling squares in the opponent's half/center. SF-classic: count **safe squares for minor pieces on the central four files (ranks 2–4 from own perspective), double-counted on the rear span of own pawns**, multiplied by a weight based on (own pieces − open files); **mg only**. Toga II 3.0: non-linear bonus for pieces on the opponent half.
- **Typical weights:** SF internal space weight **S(46,0)/256** (mg only) applied to the square count — effectively a few cp per controlled square; Glaurung internal space weight 0x30 (~19%).
- **Sources:** https://chessprogramming.org/Space · SF classic `evaluate.cpp` · Glaurung `evaluate.cpp`
- **Complexity:** **Medium** — needs attacked-square information (ray scans) restricted to a 16–24 square area.
- **Pitfalls:** mg-only (taper to 0); double counting with mobility and center PSTs; weight must shrink as pieces come off.

### 1.10 Tempo
- **Mechanism:** small bonus for the side to move, to damp odd/even (depth-parity) score oscillation; SF-classic adds `Tempo` to the PSQ score of the side to move.
- **Typical weights:** **+10..+20cp, mg only**.
- **Sources:** https://chessprogramming.org/Tempo · SF classic `evaluate.cpp`
- **Complexity:** **Low**.
- **Pitfalls:** counterproductive in endgames (zugzwang) — taper to 0; too large a tempo distorts quiescence stand-pat decisions.

### 1.11 King tropism / attackers
- **Mechanism:** (mg) Crafty-style: accumulate a distance-weighted bonus for each enemy piece near your king (queen weighted double, bishops/rooks halved), **clamped** (Crafty clamps the accumulated tropism to 0..15) — a probabilistic attack-building signal. (eg) king-piece tropism for mop-up (see §1.18).
- **Typical weights:** a few cp per square of closeness per attacker, scaled by piece value; Crafty clamps tropism to [0,15] before use.
- **Sources:** https://chessprogramming.org/King_Safety (King Tropism section) · Crafty `evaluate.c` (tropism accumulators, clamp 0..15, `Distance(square, KingSQ(enemy))`)
- **Complexity:** **Low** — piece-list scan with Chebyshev distances.
- **Pitfalls:** purely probabilistic — can drag pieces toward the king pointlessly; always scale by remaining attacking material; taper out in the endgame except as mop-up.

### 1.12 Endgame: rook behind passed pawn (Tarrasch rule)
- **Mechanism:** bonus for a rook on the **rear span** of a passed pawn — own passer (supports the advance, indirectly controls the stop square with growing vertical mobility) or enemy passer (restrains it); applies in endgames and late middlegames.
- **Typical weights:** **+10..+25cp** per correctly placed rook.
- **Sources:** https://chessprogramming.org/Tarrasch_Rule · https://en.wikipedia.org/wiki/Tarrasch_rule · engine endgame-eval TODO list incl. this term: https://github.com/nczempin/zathras/issues/185
- **Complexity:** **Low** — for each rook, walk its file checking for passers behind/in front.
- **Pitfalls:** the rear span may be occupied by (file-immobile) pawns; a rook in front of an enemy passer is sometimes right (blockade with king support); don't double-count with the open-file bonus; Lucena/Philidor pattern knowledge is search/TT/tablebase territory (https://chessprogramming.org/Rook_Endgame).

### 1.13 Endgame: knight vs bishop preferences
- **Mechanism:** in minor-piece endgames adjust relative minor values: **bishop stronger with pawns on both wings** (open play on both flanks); **knight stronger with pawns on one wing, blocked positions, or a compact pawn mass placed on the enemy bishop's colors** (blockade on squares the bishop cannot reach).
- **Typical weights:** **±10..+30cp** adjustment to the minor-piece value in the endgame (engine-specific; underpinned by Mark Sturman's 350k-game winning-percentage statistics).
- **Sources:** https://chessprogramming.org/Bishop_versus_Knight · https://chessprogramming.org/Endgame
- **Complexity:** **Low** — count pawns per wing per side; check for blocked structure.
- **Pitfalls:** apply only in simplified (minor-piece) endgames; interacts with bad bishop (§1.6) and OCB scaling (§1.14) — avoid triple counting; "pawns on both wings" refers to the relevant pawn mass, not just any pawns.

### 1.14 Endgame: drawish-position scale factors (multiplicative draw knowledge)
- **Mechanism:** detect material signatures that are theoretically drawish and **scale the winning side's score down**: opposite-colored bishops (SF-classic: scale factor **8/128** with one pawn each, **32/128**, **50/128** with more material; Crafty detects single-bishop-both-sides with few pawns); **wrong-color bishop + rook pawn** with the defending king on/in front of the promotion square → draw (SF `KBPsK` → `SCALE_FACTOR_DRAW`; Uri's rule below); **rook endgames are drawish** ("all rook endgames are drawn") → scale the material balance by <1; **KR vs KB/KN** → drawish scores (slightly better when the defending king is near the edge); **KNN vs K** → draw; **KPK** → bitbase (12KB/side) or heuristic recognizers.
- **Typical weights:** scale factors 0 (draw) .. 128 (normal); OCB typically 8..50 of 128 (≈6%..40% of the score); wrong-bishop + rook pawn = 0. Uri's rule (Chebyshev distances + tempo):
  ```
  dl = dist(loneKing, promoSq) + (sideToMove != loneSide);
  dw = dist(strongKing, promoSq);
  dp = min(dist(mostAdvancedPawn, promoSq), 5) + (file(loneKing) == file(pawn));
  if (dl < dw && dl < dp) draw = true;
  ```
- **Sources:** https://chessprogramming.org/Endgame · https://chessprogramming.org/Wrong_Color_Bishop_and_Rook_Pawn · https://chessprogramming.org/Rook_Endgame · https://chessprogramming.org/KPK · SF classic `endgame.cpp`: https://github.com/official-stockfish/Stockfish/blob/sf_2.3.1/src/endgame.cpp · Crafty `evaluate.c` (OCB detection)
- **Complexity:** **Low–Medium** — material-signature counting plus small pattern checks (king/pawn/bishop square relations); a KPK bitbase is 2×12KB precomputed.
- **Pitfalls:** scale **only the nominally winning side**; don't scale when the defender has active counterplay or the stronger side's king is cut off; avoid double-scaling with search-based draw detection; these terms are exactly what reduces the equal-position MAE in endgames.

### 1.15 Endgame: king activity (centralization + king-pawn tropism)
- **Mechanism:** (a) endgame king PST encouraging central squares (tapered against the mg safety PST); (b) **king-pawn tropism**: average Manhattan distance from the king to pawns, **weighted 6:3:2 (passers : backward : remaining)** — closer is better for supporting own pawns and attacking/blockading enemy ones (Bobby / Demoschach, *Das große Computerschachbuch* 1985); average distance ranges 1..14 and is interpreted as a penalty; (c) interacts with mop-up (§1.18).
- **Typical weights:** centralization via eg PST (typically **+5..+15cp** toward center squares); tropism penalty of **a few cp per unit** of weighted average distance.
- **Sources:** https://chessprogramming.org/King_Centralization · https://chessprogramming.org/King_Pawn_Tropism · https://chessprogramming.org/Tapered_Eval
- **Complexity:** **Low** — distance loops over the pawn list.
- **Pitfalls:** gate strictly by game phase (tapered eval); don't activate the king while the opponent still has mating material; opposition/zugzwang/triangulation are not captured statically (search + TT territory, see §1.17); morue already has a tapered king PST — verify the eg table actually rewards centralization before adding tropism.

### 1.16 Endgame: passed-pawn racing (rule of the square / unstoppable passer)
- **Mechanism:** compare the passer's steps to promotion (capped at 5 for the double push) against the enemy king's Chebyshev distance to the promotion square, adjusted for side to move (wiki implementation):
  ```
  if (min(5, dist(pawnSq, promoSq)) < dist(kingSq, promoSq) - kingToMove)
      pawn can safely promote;
  ```
  Your own king controlling the complete front span also makes a passer unstoppable (Fruit's `king_passer`).
- **Typical weights:** unstoppable passer **+700..+800cp** (Fruit 800, MadChess 775), possibly tempo-dependent; advanced "unstoppable" candidates / hidden passers need care (Réti-style multiple threats).
- **Sources:** https://chessprogramming.org/Rule_of_the_Square · https://chessprogramming.org/Unstoppable_Passer · Fruit `eval.cpp` · https://www.madchess.net/tag/passed-pawn/
- **Complexity:** **Low** — Chebyshev arithmetic per passer.
- **Pitfalls:** tempo (side to move) and the double push must be in the formula; apply only when the defender has no pieces (or your king controls the front span); with one enemy knight/bishop left the trajectory can still be blocked — let search decide; don't award the full bonus to a merely advanced passer.

### 1.17 Endgame: opposition / corresponding squares
- **Mechanism:** direct opposition = kings at **Manhattan distance 2** facing each other; distant/diagonal opposition = distance 4; decisive in blocked pawn endings via zugzwang; generalizes to corresponding squares and triangulation.
- **Typical weights:** rarely a static eval term; if used at all, a small (±5..10cp) bonus in KPK-like endings only. KPK is better handled by a **bitbase** (64×64×4×6 = 98304 configurations per wing, 12KB/side) or interior-node recognizers (drawn cases: defending king directly in front of the pawn, vertical opposition with the pawn beside the stronger king, etc.).
- **Sources:** https://chessprogramming.org/Opposition · https://chessprogramming.org/Pawn_Endgame · https://chessprogramming.org/KPK
- **Complexity:** **Low** (arithmetic) but **low value** as a static term.
- **Pitfalls:** static opposition bonuses cause king-shuffling artifacts and miss triangulation/corresponding squares; prefer search + TT + KPK bitbase; in pawn endings null-move pruning must be switched off (search-side concern); TT is essential in pawn endings (Lasker-Reichhelm, Réti positions).

### 1.18 Endgame: mop-up evaluation
- **Mechanism:** when one side is winning big and the defender has no pawns (typically down a rook/queen), reward **driving the losing king to the edge/corner** and keeping your own king close. Chess 4.x used `PosEval = 4.7·CMD + 1.6·(14 − MD)` (CMD = center Manhattan distance of the losing king, MD = Manhattan distance between the kings); SF-classic uses a push-to-edge table plus a `KBNKMateTable[64]` driving toward the corner of the bishop's color.
- **Typical weights:** per-square coefficients like 4.7 / 1.6 (Chess 4.x scoring units) or table-driven bonuses up to a few hundred cp near the corner.
- **Sources:** https://chessprogramming.org/Mop-up_Evaluation · SF classic `endgame.cpp` (push-to-edge table, `KBNKMateTable`) · https://chessprogramming.org/King_Centralization
- **Complexity:** **Low** — distance arithmetic + small tables.
- **Pitfalls:** only when the material decision is clear (defender has no pawns and is down major material); avoid stalemate tricks; don't let mop-up drag the king away from escorting your own passer (combine with king-passer proximity); interior-node recognizers/tablebases supersede it when available.

### 1.19 Blockage detection (bonus endgame term)
- **Mechanism:** detect rammed/blocked pawn structures (especially in pawn endings) and scale down or heavily taper positional terms; blocked positions favor the defender.
- **Typical weights:** implemented as a scale factor or as large penalties on blocked passers; no universal cp value.
- **Sources:** https://chessprogramming.org/Pawn_Endgame · https://chessprogramming.org/Endgame
- **Complexity:** **Low–Medium** — per-pawn front-square occupancy checks.
- **Pitfalls:** blocked ≠ always drawn (pawn breakthroughs exist); interact carefully with passed-pawn bonuses.

### 1.20 Other classic terms worth knowing (not in the minimum list)
- **Threatened-by-pawn penalty** (SF-classic `ThreatenedByPawnPenalty`): N/B S(56,70), R S(76,99), Q S(86,118) — hanging-piece awareness; **ThreatBonus[attacker][victim]** table (e.g. knight attacks queen S(41,100)).
- **Trapped pieces** (Fruit `TrappedBishop=100`): no safe retreat squares.
- **Rook/queen on the 7th rank** (Fruit +20/+40, +10/+20) — see §1.4.
- **Candidate / connected / protected / outside passed pawns** — refinements of §1.2 (wiki Passed Pawn "Considerations").
- **Tapered eval plumbing itself** (Fruit formula): `eval = (opening·(256−phase) + endgame·phase)/256`, phase from non-pawn material with weights N1/B1/R2/Q4 (TotalPhase=24) — https://chessprogramming.org/Tapered_Eval. morue already tapers the king PST; generalizing this to all terms is the prerequisite for most items below.

---

## 2. Weights cheat-sheet (typical classic ranges)

| Term | Typical weight (cp) | Engine examples |
|---|---|---|
| Bishop pair | +30..+60 (Kaufman +50) | morue +40 flat; Crafty/SF-classic ~+50 |
| Rook open file | +8..+20 (semi ≈ half) | Fruit +20/+10; CHESS 4.x +8/+3; Toga +20 net |
| Rook on 7th | +20 mg / +40 eg | Fruit (queen 7th +10/+20) |
| Passed pawn by rank | mg +10..+70; eg +20..+140 | Fruit; MadChess eg 4..170 |
| Free/protected passer | +60 (Fruit) | MadChess free passer 8..311 by rank |
| Unstoppable passer | +700..+800 | Fruit 800; MadChess 775 |
| Doubled pawn | −10..−20 (early programs −50) | wiki Doubled_Pawn (Berliner: h-file worst) |
| Isolated pawn | −10..−15 (eg/half-open up to −20) | wiki Isolated_Pawn (center worse than wing) |
| Backward pawn | −8..−12 + stop-square penalty | wiki Backward_Pawn (telestop) |
| Knight outpost | +10..+16 (SF table up to +35) | Toga manual; SF `OutpostBonus` |
| Bad/blocked bishop | −10..−20 per fixed pawn; Fruit −50 (trapped −100) | Fruit `eval.cpp` |
| Mobility per move | N+4, B+5, R+2..4, Q+1..2 | Fruit; Glaurung/SF tables −38..+118 by count |
| Space | a few cp per controlled square, mg only | SF S(46,0)/256; Glaurung 0x30 |
| Tempo | +10..+20, mg only | SF-classic `Tempo`; wiki Tempo |
| King attack (Toga-style) | N20/B20/R40/Q80 per attacked square × {0,50,75,88,94,97,99}% by #attackers | wiki King_Safety |
| King attack (SF-style units) | minor 2 / rook 3 / queen 5 units → S-table up to ~500cp (Glaurung 1.2: 650) | wiki King_Safety; SF `evaluate.cpp` |
| Pawn shield / storm | shield −10..−30 per missing pawn (scaled by enemy material); storm +10 | Fruit `ShelterOpening=256`, `StormOpening=10` |
| King-pawn tropism (eg) | a few cp per unit of weighted avg Manhattan distance, weights 6:3:2 | wiki King_Pawn_Tropism (Bobby/Demoschach) |
| Tarrasch rook behind passer | +10..+25 | wiki Tarrasch_Rule; zathras#185 |
| N vs B endgame | ±10..+30 minor-value adjustment | wiki Bishop_versus_Knight (Sturman stats) |
| Mop-up | 4.7·CMD + 1.6·(14−MD) (Chess 4.x) | wiki Mop-up_Evaluation; SF push-to-edge table |
| Drawish scale factors | 0..128 (OCB 8/32/50; wrong-bishop+RP = 0) | SF `endgame.cpp`/`evaluate.cpp`; Crafty `evaluate.c` |

---

## 3. Prioritized top-8 for morue (endgame-emphasis)

Rationale: ENDGAMES is the weakest category (MAE 158cp vs 107cp on equal positions) and morue currently has **no** passed-pawn, pawn-structure, king-activity, rook-placement or draw-knowledge terms at all — exactly the terms that dominate <10-piece positions. Items 1–7 are endgame terms; item 8 is the main middlegame gap behind the overall 138cp static MAE.

| # | Term | Why (linked to measurements) | Starting weights (mg/eg) | Complexity | Key sources |
|---|---|---|---|---|---|
| 1 | **Passed pawns, tapered, with king-distance interaction + unstoppable / rule-of-the-square** | #1 endgame scoring term; morue has none; passers decide <10-piece positions | rank bonus mg +10..+70 / eg +20..+140, scaled by enemy-king distance and own-king support; unstoppable +800 (eg) | Low–Med | Passed_Pawn, Rule_of_the_Square, Unstoppable_Passer, Fruit `eval.cpp`, MadChess |
| 2 | **King activity in eg: centralization PST check + king-pawn tropism (6:3:2)** | endgame king play drives MAE in K+P and minor-piece endgames; morue's tapered king PST may not reward centralization | eg PST +5..+15 toward center; tropism a few cp per avg-distance unit, weights 6:3:2 | Low | King_Centralization, King_Pawn_Tropism, Tapered_Eval |
| 3 | **Drawish scale factors (OCB, wrong-color bishop + rook pawn, rook endings, KRKB/KRKN, KNNvK, KPK bitbase/heuristics)** | directly attacks the 158-vs-107 equal-position gap: overestimated winning chances in drawn endgames | scale winning side to 8..50/128 (OCB), 0 for wrong-bishop+RP, <1 for rook endings | Low–Med | Endgame, Wrong_Color_Bishop_and_Rook_Pawn, Rook_Endgame, KPK, SF `endgame.cpp`, Crafty `evaluate.c` |
| 4 | **Tapered pawn structure: doubled / isolated / backward (+ stop square), eg-heavier** | morue has none; weak pawns are prime targets in endgames | doubled −10..−20; isolated −10..−15 (eg −15..−20); backward −8..−12; all larger in eg | Low–Med | Doubled_Pawn, Isolated_Pawn, Backward_Pawn, Pawn_Structure |
| 5 | **Rook endgame terms: Tarrasch (rook behind passer) + rook on 7th + open/semi-open file** | rook endgames ≈10% of all games and famously drawish; placement terms matter | Tarrasch +10..+25; 7th rank +20 mg/+40 eg; open file +20/+10 (semi = half) | Low | Tarrasch_Rule, Rook_on_Open_File, Rook_Endgame, Fruit `eval.cpp` |
| 6 | **Bad bishop + bishop-pair taper + N-vs-B eg preference** | refines the existing flat +40; bad bishops and wrong minor-piece choice are common endgame errors | bad bishop −10..−20 per fixed pawn (Fruit −50); bishop pair mg +40 / eg +50..60; N-vs-B ±10..+30 (eg) | Low | Bad_Bishop, Bishop_Pair, Bishop_versus_Knight, Fruit `eval.cpp` |
| 7 | **Mop-up evaluation (push the losing king to edge/corner when winning big)** | converts won endgames instead of letting them drift; very cheap | Chess 4.x style: 4.7·CMD + 1.6·(14−MD), or a small push-to-edge table | Low | Mop-up_Evaluation, SF `endgame.cpp`, King_Centralization |
| 8 | **King safety (shield / storm / attack units) + tempo — mg only, tapered out** | the main middlegame contributor to the 138cp overall static MAE | Toga-style N20/B20/R40/Q80 per attacked square × attacker-count %, or SF units 2/3/5 → S-table ≤500cp; shield −10..−30; storm +10; tempo +10..+20 (mg) | Med | King_Safety, Tempo, Fruit `eval.cpp`, SF `evaluate.cpp` |

**Not in the top-8 (lower priority / costly on a mailbox board):** mobility (Medium cost, weak broad signal — add only with small Fruit-style weights), space (mg-only, needs attack maps), outposts (cheap Low-cost mg term — reasonable to add alongside #8), virtual-mobility king safety (Medium).

**Suggested implementation order:** (0) generalize tapered-eval plumbing to all terms (Fruit formula `eval = (opening·(256−phase) + endgame·phase)/256`, phase weights N1/B1/R2/Q4 — morue already tapers the king PST, so extend the mechanism); then (1) → (2) → (3) → (4) → (5) → (6) → (7) → (8), measuring the ENDGAMES MAE and the equal-position MAE after each step.

---

## 4. Sources

- **Chess Programming Wiki** (read-only recovery mirror) — pages: King Safety, Passed Pawn, Unstoppable Passer, Rule of the Square, King Pawn Tropism, King Centralization, Mop-up Evaluation, Opposition, Pawn Endgame, KPK, Endgame, Rook Endgame, Tarrasch Rule, Wrong Color Bishop and Rook Pawn, Bishop versus Knight, Bishop Pair, Bad Bishop, Outposts, Doubled Pawn, Isolated Pawn, Backward Pawn, Pawn Structure, Rook on Open File, Open File, Half-open File, Mobility, Space, Tempo, Tapered Eval, Evaluation, Crafty, CPW-Engine eval init — all under `https://chessprogramming.org/<Page_Name>`
- **Fruit 2.1** (Fabien Letouzey) source: https://github.com/Warpten/Fruit-2.1/blob/master/src/eval.cpp
- **Glaurung** (Tord Romstad) source: https://github.com/phenri/glaurung (`src/evaluate.cpp`)
- **Stockfish classic** (tag sf_2.3.1, Glaurung-derived): https://github.com/official-stockfish/Stockfish/blob/sf_2.3.1/src/evaluate.cpp and `.../src/endgame.cpp`
- **Crafty** (Robert Hyatt) source mirror: https://github.com/lazydroid/crafty-chess (`evaluate.c`); wiki page https://chessprogramming.org/Crafty
- **MadChess** handcrafted eval articles (Erik Madsen): https://www.madchess.net/tag/passed-pawn/ · https://www.madchess.net/2020/08/16/madchess-3-0-beta-6794c89-king-safety/ · https://www.madchess.net/2020/02/01/madchess-3-0-beta-5c5d4fc-piece-mobility/
- **Tarrasch rule**: https://en.wikipedia.org/wiki/Tarrasch_rule · engine endgame-eval TODO list: https://github.com/nczempin/zathras/issues/185
- **Stockfish Evaluation Guide** (classic weights explorer): https://hxim.github.io/Stockfish-Evaluation-Guide/

*Research performed read-only on the local machine (no ssh, no code changes). All weights are starting points taken from classic engines — tune them against morue's own eval-MAE harness (ENDGAMES category, equal-position subset, lichess cloud comparison).*
