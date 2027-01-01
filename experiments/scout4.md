# SCOUT REPORT round 4 — computer-chess.org revisited

**Mission:** re-scout `https://computer-chess.org/doku.php` and linked primary sources for novel, practical ideas not already covered by local scout documents (icca-scout.md, scout2.md, scout3.md, scout3-cards.md, e4-research-eval.md, e4-research-search.md).
**Focus:** endgame evaluation, heuristic learning, cheap search improvements for a zero-dep offset-board Rust engine (morue).
**Constraints:** ideas only, never copy AGPL or no-license code; no engine edits; no CPU experiments. Short attributed prose quotes and math paraphrase with attribution and license status only; no code reproduced.
**Method:** read-only web fetches. This file is the only write.
**Date:** 2027-01-01. All URLs verified fetchable during this session unless marked otherwise.

---

## 0. Site assessment

`computer-chess.org` is a thin DokuWiki. Round 1 (`icca-scout.md`) already extracted the substantive content: the Myrddin engine changelog, the EGTB/bitbase list, the EPD test-suite catalog, the Frank-Walter and SecondChess engine pages, and the Winboard FAQ. This round re-verified those pages and mined the Myrddin changelog more deeply for specific eval-term interactions not captured in round 1.

**computer-chess.org site content license: UNVERIFIED** — no explicit license statement was found on the site during this session. Short attributed prose quotes from the changelog are used below for identification/research purposes only; no code is reproduced.

**Page inventory (re-verified this session):**

| Page | Content | Verification status | Round-1 coverage |
|---|---|---|---|
| `computer_chess:engines:myrddin:index` | Full version changelog 0.80–0.93 + release notes | Fetched and read this session | Partial — see §1 for newly-mined items |
| `computer_chess:engines:frank-walter:index` | "Mostly Piece-Square value based evaluation (tuned using texels tuning method)"; Syzygy via Fathom | Fetched and read this session | Covered (icca-scout Idea 6) |
| `computer_chess:engines:secondchess:index` | Didactical C engine, 64-int array board, material+PST only | Fetched and read this session | Covered (icca-scout §8) |
| `computer_chess:engines:sorgenkind:index` | Download stub only | Fetched this session | Nothing of value |
| `computer_chess:wiki:lists:egtbs_list` | Bitbase/EGTB ecosystem | Not re-fetched this session; round-1 content relied upon | Covered (icca-scout Idea 1) |
| `computer_chess:wiki:download:epd_contents` | EPD test-suite catalog | Not re-fetched this session; round-1 content relied upon | Covered (icca-scout §5) |
| `computer_chess:wiki:lists:chess_engine_list` | Pure download directory, no eval comments | Fetched this session | Nothing of value |
| `winboard:faq:part_c` | Transposition table sizing formulas | Fetched this session; content confirmed as TT-sizing discussion, not eval. **CAUTION:** Winboard FAQ part_C content is inconsistent across sources (different FAQ versions/mirrors disagree on TT sizing recommendations); not relied on for any proposal in this report | Nothing eval-related |
| `winboard:faq:part_d` | Engine-specific GUI problems | Fetched this session; content confirmed as GUI/troubleshooting | Nothing eval-related |
| `links` | DokuWiki advocacy page | Fetched this session | Nothing of value |

**Linked primary sources checked:**
- Myrddin GitHub (`github.com/JVMerlino/Myrddin`) — current eval is NNUE (Cerebrum by David Carteau); `BBEval.cpp` contains only material-draw recognizers + NNUE call. `Eval.h` is a stub. `Myrddin.ini` exposes no eval parameters. Repo LICENSE file present (GPLv3).
- FrankWalter GitHub (`github.com/ljgw/frankwalter`) — Java, PST-based eval tuned via Texel. Already covered by icca-scout Idea 6.
- Bruce Moreland's site (brucemo.com) — domain sold, now a spam/SEO farm (verified this session). The Gerbil chess-programming tutorials are gone from the live web. **UNCERTAIN:** whether archived copies exist on the Wayback Machine was not verified this session (rate-limited).

---

## 1. Novel findings (not in any local scout doc)

### 1.1 Blocked-doubled pawn interaction penalty — **UNAPPROVED, requires fresh pre-registration**

**Source:** Myrddin changelog (computer-chess.org), short attributed prose quote: *"for doubled/tripled pawns, added further penalty if they are blocked"*
**URL:** https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index
**License status:** computer-chess.org site content license UNVERIFIED (see §0). Short attributed prose quote for identification only; no code reproduced.

**Mechanism:** An interaction term — a doubled (or tripled) pawn that is **also blocked** (stop square occupied) receives an additional penalty beyond the flat doubled-pawn penalty. The e4 survey (§1.3) covers doubled/isolated/backward as independent flat terms; no scout doc covers the conditional extra penalty when doubled × blocked co-occur. The rationale: a blocked doubled pawn is strictly worse than either condition alone — it cannot advance, cannot be defended by its twin, and obstructs the file for own pieces.

**Prior art (related but distinct):**
- scout2 Idea 3: blocked/blockaded **passed-pawn** penalty (Voraxis/rusty-rival) — different pawn class (passers, not doubled pawns)
- e4 §1.19: blockage detection (ram-fence structures) — structure-level, not per-pawn interaction
- scout3 Card 7: permanently blocked position recognition (flood-fill) — position-level, not per-pawn interaction

None of these cover the specific **doubled × blocked** per-pawn interaction term.

**Complexity on 64-array:** **Low.** For each pawn already flagged as doubled: one array read of the stop square. Fold into the existing pawn loop.

**Status:** **UNAPPROVED — requires fresh pre-registration.** Do not implement without a new pre-registered experiment (BASELINE_E7-style). The pre-registration must acknowledge the prior art above, isolate the interaction term from flat doubled-pawn penalties, and pre-register a single weight pin with a small bar (E1/E2 lesson: single terms move metrics 0.1–0.7%).

**Measurement (if pre-registered):** `static_mae_dev` on a "doubled+blocked" sub-bucket extracted from dev sample by FEN analysis.

### 1.2 Bishop long-diagonal PST shaping

**Source:** Myrddin changelog (computer-chess.org), short attributed prose quote: *"adjusted bishop piece tables to encourage occupation of long(er) diagonals"*
**URL:** https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index
**License status:** computer-chess.org site content license UNVERIFIED (see §0). Short attributed prose quote for identification only; no code reproduced.

**Mechanism:** A PST **design principle**: bias bishop piece-square table values toward squares on the long diagonals (a1–h8, h1–a8). The rationale is that bishops on long diagonals control more squares and have greater mobility range. This is distinct from the bad-bishop term (e4 §1.6, which penalizes bishops blocked by own pawns) — it is a proactive PST shaping, not a reactive penalty.

**Complexity on 64-array:** **Low.** PST value adjustments only — no new computation at eval time.

**Status:** **Needs pre-registered rationale before any experiment.** The hypothesis (long-diagonal occupation correlates with better outcomes) must be stated and pre-registered before touching PST values. Risk: PST changes interact with every other term and can shift MAE in unpredictable directions (E6-b PST_SCALE shrink-toward-zero lesson, BASELINE_E6.md Amendment A6). Any PST shaping must come with a winrate gate, not just static MAE.

### 1.3 Insufficient-material signature set (KNNvKP / KBvKP / KBvKN) — **HIGH-RISK, see §3**

**Source:** Myrddin changelog (computer-chess.org), short attributed prose quote: *"Added code to recognize insufficient mating material for materially winning side (e.g. KNNvKP or KBvKP)"*
**URL:** https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index
**Also:** Myrddin `BBEval.cpp` (GitHub) — 4-piece material-draw recognizers
**URL:** https://github.com/JVMerlino/Myrddin/blob/master/BBEval.cpp
**License status:** Myrddin repo is GPLv3 (LICENSE file present; `BBEval.cpp` header confirms GPLv3). computer-chess.org changelog quote license: UNVERIFIED (see §0). **Ideas only — no code reproduced.** Short attributed prose quotes only; recognizer conditions described in own words.

**Mechanism:** These signatures fire when the side **ahead** on material may lack sufficient mating material to force conversion:
- **KNNvKP:** the KNN side is nominally ahead (two minors vs one pawn) but KNN cannot mate a lone king — if the pawn is destined to be captured, the game is drawn. However, KNNvKP is a genuine win in many configurations (the defender's pawn prevents stalemate).
- **KBvKP:** the KB side is nominally ahead but KB cannot mate a lone king — same logic, with wrong-colored-bishop sub-cases.
- **KBvKN / KNvKB** (4 pieces total, one minor each): Myrddin scores this as a hard draw (0).

This is a **novel signature set** not covered by E5-b's drawish scales. E5-b scales down specific *drawn* signatures (OCB, wrong-bishop, KNNvK, KRvMinor); the KNNvKP/KBvKP/KBvKN set is different — the nominally ahead side may be unable to convert, but the positions are not unconditionally drawn.

**Complexity on 64-array:** **Low.** Material census (already built for E5-b) + piece-count checks.

**Status:** **HIGH-RISK — see §3 for mandatory guards.**

---

## 2. Overlap table — findings that ARE already covered (do not redo)

| Finding | Source | Already covered in |
|---|---|---|
| KR vs minor as draw | Myrddin `BBEval.cpp` | E5-b (scale 64/128) — Myrddin uses hard 0, different mechanism, same concept |
| KNNvK = draw | Myrddin changelog v0.82 | E5-b drawish scales; e4 §1.14 |
| Wrong-colored bishop + rook pawn | Myrddin changelog v0.82 | E5-b; e4 §1.14; icca-scout Idea 2 |
| Rooks behind passers / open files | Myrddin changelog v0.81 | e4 §1.4, §1.12; scout3 Card 3 |
| Knight/bishop outposts | Myrddin changelog v0.83/v0.89 | e4 §1.5; icca-scout §8 |
| No-pawns penalty | Myrddin changelog v0.83 | icca-scout Idea 8 |
| 7th-rank pawn bonus (general) | Myrddin changelog v0.89 per icca-scout | icca-scout Idea 8 |
| Passed pawn on 7th — larger bonus | Myrddin changelog v0.93 | icca-scout Idea 8; E5-a |
| Mop-up / lone king edge penalty | Myrddin changelog v0.81/v0.93 | E5-c; e4 §1.18 |
| Texel tuning (Frank-Walter, Myrddin v0.88) | computer-chess.org engine pages | icca-scout Idea 6; E6-b |
| KPK bitbase / KPvK handling | Myrddin changelog v0.82 | E6-a; icca-scout Idea 1 |
| Pawn hash ("dirty pawn structure") | Myrddin changelog v0.81 | scout2 honorable mention #12 |
| Dynamic material values (Q 900→950, minor 310→320, bishop pair 20→30) | Myrddin changelog v0.84 | icca-scout Idea 4 |
| Doubled/tripled pawn flat penalty | Myrddin changelog v0.93 | e4 §1.3; E2-c |
| Blocked/blockaded passed-pawn penalty | — (prior art for §1.1) | scout2 Idea 3 (Voraxis/rusty-rival); e4 §1.19 (blockage detection); scout3 Card 7 (permanently blocked recognition) |
| King safety (generic) | Myrddin changelog v0.81 | e4 §1.1; scout2 Idea 2; scout3 Cards 1–2 |
| SecondChess as 64-array reference | computer-chess.org | icca-scout §8 |
| EPD test-suite catalog | computer-chess.org | icca-scout §5 |
| EGTB/bitbase ecosystem | computer-chess.org | icca-scout Idea 1 |
| Material + 50-move draw detection | Myrddin changelog v0.81 | scout2 honorable mention #1 (50-move clock eval scaling); e4-research-search.md |
| LMR / null-move / killer / history | Myrddin changelog v0.81 | e4-research-search.md; E3/E4 |
| Very Lazy SMP | Myrddin general notes | Out of scope (SMP, not eval) |
| Cerebrum NNUE eval | Myrddin general notes | Out of scope (NNUE, morue is HCE) |

---

## 3. HIGH-RISK FLAG: insufficient-material signature set (KBvKN / KBvKP / KNNvKP)

**WARNING: Do NOT implement any hard-zero (score = 0) insufficient-material recognizer without the guards below.**

### Why this is high-risk

1. **E6-c was CLOSED_REJECTED** (CORRECTIONS.md O-10; PRs #6/#14): fortress win-flip counterexamples + target miss. The fortress recognizer zeroed genuine wins — counterexample FENs documented in CORRECTIONS.md §5 include `k7/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w` (fires, maps +265 to 0 though 1.e7 is unstoppable and 2.e8=Q wins).

2. **E5-b OCB scale had MAJOR-1 hole** (e5b-drawish-review.md): the OCB gate flattened imminent-promotion wins. Specific counterexample: +153 → +38 (FEN `3b3k/P7/8/8/8/8/8/1B4K1 w`). Broader sample: 3000/3000 sampled OCB positions with an immediate unstoppable promotion had the scale fire, with raw scores in ±[105, 196] flattened to ±[26, 49]. The win guard was a raw-score proxy (|raw| ≤ 300) that missed the fact that clear wins can sit far below the threshold because the base eval undervalues about-to-promote pawns.

3. **The same failure pattern applies here:** KNNvKP is **not always a draw**. KNN vs KP is a genuine win for the KNN side in many configurations (the defender's pawn prevents stalemate, giving the KNN side the tempo to maneuver). Only specific sub-positions are drawn. A hard-zero recognizer that fires on the material signature alone will zero genuine wins.

4. **KBvKP is similarly nuanced:** KB vs KP is a win for the KB side in some configurations (e.g., the pawn is blockaded and the bishop controls the promotion square) and a draw in others (wrong-colored bishop + rook pawn). Material signature alone is insufficient.

### Mandatory guards (pre-registered before any implementation)

1. **Genuine-win counterexample probes:** before any hard-zero, enumerate the win area for each signature using an independent oracle (python-chess + Syzygy tablebase lookups, or exhaustive retrograde analysis for the specific material configuration). Every position in the proposed zero-set must be verified as a theoretical draw.

2. **Win-area condition required:** every recognizer must have an explicit, published win-area condition (cf. the KQKP win-area guards pre-registered in icca-scout Idea 3 and BASELINE_E6 §E6-c: Chebyshev ≥ 4 to promotion square AND Manhattan < 8 for the rook-pawn case). If no published win area exists for the signature, do not implement a hard-zero — use a scale factor instead (cf. E5-b's KRvMinor 64/128 approach).

3. **Fresh pre-registration:** a new BASELINE_E7-style pre-registration document must be written before any code is touched, including:
   - The exact material signatures covered
   - The win-area conditions with source citations
   - The counterexample probe methodology
   - The pre-registered MAE target and bands
   - The win-flip audit protocol (mandatory, non-circular — see E5-b MAJOR-3 lesson: the win-guard test must not share the gate's threshold assumption)

4. **Scale-first, not zero-first:** start with a scale factor (e.g., 32/128 or 64/128) rather than hard zero. The E5-b lesson is that scales are safer than zeros because they degrade gracefully.

5. **Search-invisibility decomposition:** as with E5-b MINOR-1, decompose any equal-bucket MAE improvement by signature — rule-based-draw positions (search-invisible, metric-only) vs search-visible signatures. If the target is met mostly via the former, the term adds no playing strength.

6. **Search-level interaction check:** verify no adverse interaction with existing search-level draw detection. morue's search already calls `is_draw(board, path)` (src/search.rs:471) which checks `board.has_insufficient_material()` (minors ≤ 1, no pawns/rooks/queens). Layer ownership must be explicit: search-level `is_draw`/`has_insufficient_material` owns the signatures it already covers (lone minor vs bare king, etc.); any new eval-level recognizer owns only signatures not already handled at search level. No conflict in either direction: (a) eval-level zeroing must not cause search to miss wins that `has_insufficient_material` correctly identifies as drawn — verify the eval recognizer's zero-set is a subset of positions the search already scores as drawn; (b) search-level draw detection must not override eval-level scores in positions where the eval recognizer correctly identifies a win — verify the two layers agree on every signature in the overlap set. Document which layer owns each signature and probe both directions with counterexample FENs.

---

## 4. Summary

| # | Finding | Novelty | Complexity | Risk | Status |
|---|---|---|---|---|---|
| 1 | Blocked-doubled interaction penalty | **Novel** (but see prior art) | Low | Low | **UNAPPROVED — requires fresh pre-registration** |
| 2 | Bishop long-diagonal PST shaping | **Novel** | Low | Medium (PST interaction risk) | Needs pre-registered rationale |
| 3 | Insufficient-material signature set (KNNvKP/KBvKP/KBvKN) | **Novel signature set** | Low | **HIGH** (win-flip risk) | **Do not implement without §3 guards** |

The computer-chess.org well is largely dry — round 1 extracted the substantive content. This round yielded two low-risk novel ideas (blocked-doubled interaction — UNAPPROVED pending fresh pre-registration; bishop PST shaping — needs pre-registered rationale) and one high-risk novel signature set (insufficient-material recognizers) that requires extensive guards given the E6-c fortress rejection (CORRECTIONS O-10, PRs #6/#14) and E5-b OCB win-flattening lessons.

---

## 5. Full source list

**computer-chess.org (fetched this session unless noted):**
- https://computer-chess.org/doku.php?id=computer_chess:engines:myrddin:index
- https://computer-chess.org/doku.php?id=computer_chess:engines:frank-walter:index
- https://computer-chess.org/doku.php?id=computer_chess:engines:secondchess:index
- https://computer-chess.org/doku.php?id=computer_chess:engines:sorgenkind:index
- https://computer-chess.org/doku.php?id=computer_chess:wiki:lists:chess_engine_list
- https://computer-chess.org/doku.php?id=computer_chess:wiki:lists:egtbs_list (not re-fetched; round-1 content relied upon)
- https://computer-chess.org/doku.php?id=computer_chess:wiki:download:epd_contents (not re-fetched; round-1 content relied upon)
- https://computer-chess.org/doku.php?id=winboard:faq:part_c
- https://computer-chess.org/doku.php?id=winboard:faq:part_d
- https://computer-chess.org/doku.php?id=links

**GitHub (linked primary sources):**
- https://github.com/JVMerlino/Myrddin (GPLv3) — `BBEval.cpp`, `Eval.h`, `Myrddin.ini`
- https://github.com/ljgw/frankwalter — Java, PST+Texel eval (already covered)

**Local morue docs used for the novelty filter (read-only):**
- `experiments/icca-scout.md` (round 1)
- `experiments/scout2.md` (round 2)
- `experiments/scout3.md` + `experiments/scout3-cards.md` (round 3)
- `experiments/e4/e4-research-eval.md` + `e4-research-search.md`
- `experiments/e5/e5b-drawish-review.md` + `e5b-drawish-log.md`
- `BASELINE_E6.md`
- `EXPERIMENTS.md` + `CORRECTIONS.md` (E6-c CLOSED_REJECTED record, O-10, PRs #6/#14)
- `src/search.rs` (`is_draw`, `has_insufficient_material` — for guard #6)

---

*Scouting performed read-only; no repository files were modified except this report. This file is the single output: `experiments/scout4.md`. All external source is paraphrased with attribution; short prose quotes are attributed and used for identification only. computer-chess.org site content license: UNVERIFIED. Myrddin repo: GPLv3. No code is reproduced verbatim. All numeric parameters from external engines are foreign-scale / self-reported — re-derive or re-tune against morue's own panel before any use.*
