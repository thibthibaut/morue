# E4 research — survey of classic alpha-beta search improvements

Date: 2026-12-31. Read-only research (web sources + local read of `src/search.rs`, `src/tt.rs`). No code changed.
Scope: techniques a small classical engine typically adds after negamax + TT + killers + null-move + quiescence, ranked by typical Elo gain per implementation effort.

## 0. morue baseline (what this survey assumes)

From `src/search.rs` (553 lines) and `src/tt.rs` (111 lines), main worktree:

- Negamax, depth-limited, full-window at every node (no PVS yet — siblings are adding it in E4-a).
- TT probe with cutoff (Exact/Lower/Upper), TT move tried first; depth-preferred replacement; 64K entries (~2 MB); table lives for one `go` command only, cleared on `ucinewgame`; mate scores normalized node-relative on store/probe (`store_score`/`probe_score`).
- Two killers per ply, updated on quiet beta cutoffs; ordering = TT move → captures (MVV-LVA via `piece_rank`) → killers (500) → promotions → quiets.
- Null-move pruning with guards already present: min depth, not in check, `has_non_pawn_material` (zugzwang guard), no consecutive null moves, null-window search at `depth-1-R`.
- Quiescence: stand-pat + captures only when not in check; **all legal evasions searched when in check** (no stand-pat in check); stalemate-exact paths; MAX_PLY cap.
- Draw knowledge: path repetition + 50-move rule.
- No history, no LMR, no futility/LMP/razoring, noSEE, no countermove, no IID, no mate-distance pruning, no check extensions.

Caveat on all Elo numbers below: small-engine GitHub SPRTs have wide error bars and are sometimes bundled with other changes; CPW/author figures often come from stronger engines. Treat ranges as indicative, not guarantees. morue's own acceptance rule (pre-registered target + pookie gate, per BASELINE_E4.md) is the final arbiter.

---

## 1. Late move reductions (LMR), base + "enhanced" reductions

**Mechanism.** After the first few moves at a node have been searched full-depth, later quiet moves are searched at reduced depth (`depth - 1 - r`, r ≥ 1); if the reduced search fails high, the move is re-searched at full depth. The bet: with decent ordering, late moves are rarely better than the current best, so most reductions never need re-search. Base formula is typically `r = f(depth) * g(move_number)` (log/log tables, à la Stockfish/Glaurung). "Enhanced" reductions modulate `r` with node/move context: good history → reduce less (±1–2 plies per ~1024 history points), cut-nodes → reduce more (+1–2), "improving" nodes (static eval better than 2 plies ago) → reduce less, cutoff-count (many sibling cutoffs already) → reduce more.

**Elo.** Base LMR is the single biggest gain in this survey for a small engine: SPRT-accepted additions measured **+65.5 ± 27.1** (maiolica#16), **+101 ± 30** (better-chess-engine#39), **+124.5 ± 26.3** (Matrex#33), **+145.2 ± 26.8** (pannonia-mickey#8), **+197.3 ± 45.2** (rusty-chess-v2#48) — early-engine numbers, expect less once PVS/history/SEE land. CPW/Glaurung cite "up to ~100 Elo or more" for mature engines. Enhanced (history/cut-node/improving-based) reductions add **+7 to +32** on top: lemonate#341 (+31.7 ± 11.9), Simple#58 (+16.6 ± 12.2), Chess_Engine#19 (+23 ± 15), veloce#79 (+7.4 ± 5.8).
Sources: https://chessprogramming.org/Late_Move_Reductions · https://web.archive.org/web/20150212051846/http:/www.glaurungchess.com/lmr.html · https://github.com/Timdpr/maiolica/pull/16 · https://github.com/newlysama/better-chess-engine/pull/39 · https://github.com/patelvrajn/Matrex/pull/33 · https://github.com/pannonia-mickey/ChessEngine/pull/8 · https://github.com/jwallace145/rusty-chess-v2/pull/48 · https://github.com/Toby-Faucher/lemonate/pull/341 · https://github.com/Toby-Faucher/lemonate/pull/258 · https://github.com/Toby-Faucher/lemonate/pull/263 · https://github.com/nook0110/Simple/pull/58 · https://github.com/kjhickman/veloce/pull/79 · https://github.com/official-stockfish/Stockfish/pull/5727

**Complexity.** Base: ~30–50 lines (reduction table, eligibility conditions, reduced search + full re-search on fail-high — the re-search wants PVS-style window handling, so it pairs with siblings' E4-a). Enhancements: +10–20 lines each. Risk: medium-high (tactical blindness if over-reduced; tuning-sensitive).

**Failure modes / guards.** Never reduce: PV-node first move, TT move, killers, promotions, checks, captures with good SEE, moves when in check, depth < 3. Always re-search full-depth on fail-high of a reduced search (a reduced fail-high is only a bound). Don't stack LMR reduction on top of a null-move-reduced subtree without care (see §14). Cap total reduction so `depth - r >= 1`. History-based reduction needs the history table to exist first (siblings' E4-b) and needs scale normalization (lemonate#341 exists precisely because raw history scores were off-scale).

---

## 2. Futility pruning (incl. extended + reverse futility)

**Mechanism.** At frontier nodes (depth 1–2, sometimes 3), before searching a quiet move, compare `static_eval + margin[depth]` against alpha: if even the most optimistic swing cannot raise alpha, skip the move (extended futility extends this to pre-frontier nodes with bigger margins). Reverse futility (static null-move / eval pruning) is the mirror image before the move loop: if `static_eval - margin[depth] >= beta`, return beta immediately without searching anything.

**Elo.** Small-engine SPRTs: **+42.5** [+38, +47] (wompbreaker#99), **+39.1 ± 20.6** and **+84.6 ± 31.7** for reverse+futility (maiolica#18), **+23 / +34 / +47** for futility / LMP / SEE respectively (SoberChess#27), **+80 ± 26** reverse+futility (better-chess-engine#39), **+11.9 ± 7.8** for futility on the LMR-reduced depth (lemonate#179). Realistic isolated range **+12 to +45**. CPW notes futility+razoring together historically worth ~75 Elo (frayn.net theory page).
Sources: https://chessprogramming.org/Futility_Pruning · http://frayn.net/beowulf/theory.html · https://github.com/wompbreaker/chess-engine/pull/99 · https://github.com/Timdpr/maiolica/pull/18 · https://github.com/anirban6996/SoberChess/pull/27 · https://github.com/newlysama/better-chess-engine/pull/39 · https://github.com/Toby-Faucher/lemonate/pull/179

**Complexity.** ~15–30 lines (margin table indexed by depth, static eval call at the node, skip condition inside the move loop; reverse futility ~5 lines before the loop). Risk: low-medium — the danger is margin tuning, not code.

**Failure modes / guards.** Never futility-prune when in check (eval is meaningless), at PV nodes, for the TT move / killers, for promotions, or for captures (unless SEE-gated — siblings' E4-c). Margin must grow with depth; too-large margins cause tactical blindness (missed quiet wins), too-small margins make it a no-op. Requires a cheap, stable static eval — morue's handcrafted `eval.rs` qualifies. Interacts with LMP (§14): both prune late quiets at the same depths, tune them together or one subsumes the other.

---

## 3. Late move pruning (LMP / move-count-based pruning)

**Mechanism.** Inside the move loop at shallow depths (frontier depth 1, often depth 2–3 with larger limits), once more than `N(depth)` quiet moves have been searched without raising alpha, skip the remaining quiets entirely — ordered-late moves are assumed not to matter. Variants scale the move count by depth and by the "improving" flag (non-improving nodes prune earlier, e.g. 2–3 quiets vs 4–5).

**Elo.** Small-engine SPRTs: **+21.8** [+17, +26] over 15k games (wompbreaker#102), **+30.7** [+17.2, +44.3] (coeusyk#372), **+68.6 ± 29.1** (maiolica#24). Range **+20 to +70**, typically the cheapest Elo in this survey.
Sources: https://chessprogramming.org/Futility_Pruning#Move_Count_Based_Pruning · https://github.com/wompbreaker/chess-engine/pull/102 · https://github.com/coeusyk/chess-engine/pull/372 · https://github.com/Timdpr/maiolica/pull/24 · https://github.com/benthevining/BenBot/pull/721 (improving-based LMP)

**Complexity.** ~10–20 lines: a move counter in the loop + a small threshold table + eligibility conditions. Risk: low.

**Failure modes / guards.** Never prune checks, check evasions, promotions, captures, the TT move, killers, or the first N moves; never at PV nodes; never when in check. rusty-chess-v2#64 explicitly fixed "LMP never skipping a checking move" (+24.5 ± 14.0 bundled with mate-distance work) — quiet checks are the classic LMP blind spot. Count only quiets toward the threshold. Pairs naturally with futility (same depths) — see §14.

---

## 4. Razoring

**Mechanism.** At pre-frontier nodes (depth ≤ 2–3), if `static_eval + razor_margin[depth] < alpha`, don't search the node at all — drop straight into quiescence search with the current window. It is futility taken one ply earlier and more aggressively: instead of skipping individual moves, the whole node is replaced by a qsearch. "Deep razoring" pushes to depth 3–4 with a verification qsearch.

**Elo.** Rarely measured in isolation; usually bundled. frayn.net's theory page attributes ~75 Elo to futility+razoring combined; ferrook's search-stack PR (which includes razoring among PVS/pruning/ordering) measured **+80.8 ± 15.8** (ferrook#6). Expect **+10 to +30** isolated in a small engine, with high variance.
Sources: https://chessprogramming.org/Razoring · http://frayn.net/beowulf/theory.html · https://github.com/ferrook/ferrook/pull/6 · https://github.com/theEscape2207/StratChess/pull/1128

**Complexity.** ~15–25 lines (condition before the move loop + qsearch call). Risk: medium-high — it is the most tactically blind technique here.

**Failure modes / guards.** Never when in check, never at PV nodes, never at depth 1 (that's plain futility territory). The known killer: razoring drops into a captures-only qsearch, so quiet-check tactics behind the horizon are invisible — StratChess needed a dedicated fix, "search safe quiet checks before a razor cut" (#1189), after razoring enabled by default (#1128) started missing quiet follow-ups to sacrifices. If siblings' SEE lands, gating razoring on SEE of the best capture helps. Keep margins small at depth 3.

---

## 5. Null-move verification search (verified null-move pruning)

**Mechanism.** Standard null-move pruning cuts when a reduced-depth null search fails high; its weakness is zugzwang (positions where passing would be bad but every real move is also bad, so the null search lies). Verified null-move (David-Tabibi & Netanyahu): when the shallow null search fails high, don't cut immediately — run a *verification* search at reduced depth with the null move disabled; only if that also fails high do you cut. Most zugzwangs are caught by the verification search.

**Elo.** The paper reports **~+32 ± 24 Elo** for verified vs adaptive null-move in Falcon, with smaller trees and better tactical strength, especially in K+P endgames. For reference, base null-move itself was worth **+117 ± 36 (STC) / +170 ± 41 (LTC)** when added to stone-chess-go (#121) — morue already has it.
Sources: https://arxiv.org/abs/0808.1125 (ICGA Journal 25(3):153–161) · https://chessprogramming.org/Null_Move_Pruning · https://chessprogramming.org/Depth_Reduction_R · https://github.com/SuzerainY/stone-chess-go/pull/121

**Complexity.** ~15–25 lines on top of morue's existing NMP block (verification search = one more recursive call with `allow_null = false` at reduced depth, gated on the first null search failing high). Risk: medium — mostly added cost, not incorrectness.

**Failure modes / guards.** morue already has the standard guards (not in check, non-pawn material, no consecutive nulls, min depth). Verification search costs nodes at exactly the nodes where NMP fires most, so it can be a net loss at fast time controls; the paper's gain is endgame-zugzwang insurance. Adaptive R (R=3 at high depth, R=2 otherwise, per Heinz) is the cheaper alternative first step. Never allow null move inside a verification search, and keep the `NULL_PATH_MARKER` path hygiene for repetition detection.

---

## 6. Singular extensions (SE)

**Mechanism.** At a node with a TT move whose entry is deep enough, test whether the TT move is *singular* (clearly best): search all other moves at reduced depth with a raised beta (`singular_beta = tt_score - margin*depth`, TT move excluded). If no other move beats `singular_beta`, the TT move is one ply better than it looks — extend its search by one ply. If instead ≥2 moves beat a lower threshold, the node is multi-cut (see §7).

**Elo.** Author claims: ~+34 Elo in Juggernaut 1.41 (chessprogramming.net), ~+20–34 in TalkChess threads. Small-engine SPRTs: **+42.2 ± 13.1** (meltdown#237), **+21.4 ± 12.5** (veloce#69), **~+27 ± 11** (aurora#8), **+19.6 ± 8.7 at LTC but −13.3 ± 9.8 at STC** (BenBot#822 vs #757) — the STC negative is the important data point. Realistic **+20 to +40 at LTC, possibly ~0 or negative at STC**.
Sources: https://chessprogramming.org/Singular_Extensions · https://www.chessprogramming.net/juggernaut-2-0-released/ · https://talkchess.com/viewtopic.php?t=83513 · https://github.com/hansbinderup/meltdown-chess-engine/pull/237 · https://github.com/kjhickman/veloce/pull/69 · https://github.com/kaushik2107-bit/aurora-chess/pull/8 · https://github.com/benthevining/BenBot/pull/757 · https://github.com/benthevining/BenBot/pull/822

**Complexity.** ~40–70 lines (TT-entry preconditions, excluded-move search loop, singular-beta window math, extension bookkeeping). Risk: high — recursive, TT-entangled, cost-heavy.

**Failure modes / guards.** Requires a TT entry with sufficient depth and a usable bound; with morue's small 64K depth-preferred table, entries get evicted, so SE either rarely triggers or triggers on stale data — expect weak results until the TT story improves (§13). Never extend when in check or at the root; cap extensions per path (morue's MAX_PLY cap helps); don't extend a move that was itself extended (no extension stacking); the excluded-move search must not update killers/history for the excluded move. SE and IID both fire at "PV node without a good TT move" — don't run both at the same node (§14).

---

## 7. Multi-cut pruning

**Mechanism.** Speculative cousin of SE: at a node (typically non-PV, depth ≥ some threshold), search the first few moves at reduced depth with a null window; if **two or more** of them fail high, conclude the node will fail high anyway and cut immediately without searching the rest. Cheapest when bolted onto the singular-extension search (the SE reduced search already produces the fail-high count).

**Elo.** Usually bundled with SE; standalone/on-top gains are small: **+4.1 ± 2.6** on top of SE (StockDory#149). Author claims put SE+multi-cut together at ~+20–34. Treat multi-cut alone as **0 to +5**.
Sources: https://www.chessprogramming.org/Multi-Cut · https://github.com/TheBlackPlague/StockDory/pull/149 · https://github.com/benthevining/BenBot/pull/757 · https://github.com/kjhickman/veloce/pull/69

**Complexity.** ~20–30 lines standalone, ~10 on top of SE infrastructure. Risk: medium-high — it is pure speculation (can cut nodes that would actually fail low).

**Failure modes / guards.** Only at non-PV nodes, never in check, never at shallow depth, and only when the reduced search is cheap. Requires good move ordering to be net-positive (with morue's current killers-only quiet ordering, the first few moves are often bad, so multi-cut will misfire — another reason to sequence it after history lands). Don't combine with SE's extension at the same node (they pull in opposite directions: SE extends, multi-cut cuts).

---

## 8. Internal iterative deepening (IID) / internal iterative reduction (IIR)

**Mechanism.** When a node (typically PV) has no TT move to try first, run a shallow search of the same position (depth − 2, or depth/2) purely to obtain a move, store it in the TT, then search the real depth with that move first. IIR is the non-PV variant: instead of a shallow re-search, just reduce the depth of the current node when no hash move exists.

**Elo.** **+22.3 ± 9.3** (wakwak#85, IID). Generally cited as **+5 to +25**, biggest when the TT hit rate is low or ordering is weak; close to zero once the TT reliably supplies PV moves.
Sources: https://chessprogramming.org/Internal_Iterative_Deepening · https://github.com/Silverrzz/wakwak/pull/85 · https://github.com/theEscape2207/StratChess/pull/885 (IIR) · https://chessprogramming.org/Move_Ordering

**Complexity.** ~20–35 lines (guard conditions + one extra recursive search + TT store/re-probe). Risk: low-medium.

**Failure modes / guards.** Gate on: PV node (or all nodes for IIR), no TT move, depth ≥ 4–6 (below that the shallow search costs more than it saves). The IID search itself must not do IID (recursion guard) and should skip most pruning. With morue's per-`go` TT, iterative deepening already repopulates the TT each iteration, so IID mainly helps the first iteration and collision-heavy nodes — expect a modest gain. Interacts with SE (§14): both want to manufacture a move when the TT is empty.

---

## 9. Countermove heuristic

**Mechanism.** A small table indexed by the opponent's previous move (typically `[piece][to_square]` of the last move) storing the quiet move that most recently caused a beta cutoff in reply to it; that "countermove" is tried right after the killers. One entry per previous move — a refutation table, not a statistic.

**Elo.** Small and inconsistent: **+2.25 ± 3.3** over 24,584 games (BenBot#798), **−0.4 ± 10.3** (lemonate#154, neutral), large gains only in bundled PRs (Tacktixs#35). Realistic **0 to +5** standalone.
Sources: https://chessprogramming.org/Countermove_Heuristic · https://github.com/benthevining/BenBot/pull/798 · https://github.com/Toby-Faucher/lemonate/pull/154 · https://github.com/coeusyk/chess-engine/pull/476

**Complexity.** ~15–25 lines (table + update on quiet cutoff + one more priority slot in ordering). Risk: low.

**Failure modes / guards.** Table must be cleared on `ucinewgame` (state hygiene, like morue's killers); per-worker tables if SMP ever lands; only store/try quiet moves; don't let it displace the TT move or killers. The near-zero measured gain means it is only worth doing as a stepping stone to §10.

---

## 10. Countermove-based history (countermove/continuation history tables)

**Mechanism.** Generalizes §9 from "one refutation move" to a full statistic: a history table indexed by (previous move → candidate move), or Stockfish-style continuation histories indexed by (previous piece/to → candidate piece/to), updated with a bonus when the move causes a cutoff *and* a malus when a searched quiet fails to raise alpha (the malus is what makes it work). One-ply and two-ply continuation tables stack. This is "countermove-based history" proper, and it also feeds history-based LMR (§1) and history-based pruning margins.

**Elo.** **+18.1 ± 11.8** for 1-ply + 2-ply continuation history ordering (rusty-chess-v2#79); **+16.2 ± 8.1** for countermove + continuation + capture history bundled (pannonia-mickey#23). Realistic **+15 to +20** for the ordering alone, more via its LMR/pruning synergies. Stockfish's countermove/continuation history stack (SF7+, commits like 2e96c51, 240a5b1) is the reference implementation.
Sources: https://chessprogramming.org/History_Heuristic · https://github.com/jwallace145/rusty-chess-v2/pull/79 · https://github.com/pannonia-mickey/ChessEngine/pull/23 · https://github.com/official-stockfish/Stockfish/commit/2e96c513ad6113abb6bc4fdd4962cc1f6eed3d4a · https://github.com/official-stockfish/Stockfish/commit/240a5b1c72af0c9fa7b2dd13d17cdef61415b4e6

**Complexity.** ~30–50 lines (table dimensions, gravity-style bonus/malus update on cutoff and on fail-low quiets, aging, ordering integration). Risk: low for ordering-only use (scores can shift slightly via TT interactions — morue's BASELINE_E4 already flags >50cp score deltas as a guard for exactly this).

**Failure modes / guards.** Update the malus too, not just the bonus (bonus-only tables saturate and stop discriminating). Apply gravity/aging (periodic division) and cap entries. Reset on `ucinewgame`. Keep killers above history in ordering (or test the swap — BenBot#721-style). History tables are per-search state: don't let them leak across `go` commands. Sequence after siblings' E4-b butterfly history lands — continuation history is most naturally built on top of it, and history-based LMR (§1) needs it to exist first.

---

## 11. Check extensions / quiescence checks

**Mechanism.** Two distinct things. (a) *Check extension*: when a move gives check, search it one ply deeper than normal in the main search. (b) *Quiescence checks*: include quiet checking moves (not just captures) in qsearch when not in check. morue already does the third variant — full evasion search when in check inside qsearch — which is the important correctness piece.

**Elo.** Frequently **negative** when done naively: unrestricted check extensions **lost −10.7 ± 9.5** (pannonia-mickey#20); removing quiet checks from qsearch **gained +9.7 ± 6.0** (Triumph/Triumviratus releases). Early-engine bundled claims are large (Styx-Chess attributes ~+80 to qsearch and ~+93 to check extensions, llyons05#24) but those are first-implementation numbers. Adding quiet checks to qsearch also causes node explosions. Realistic for morue: **−10 to +5** — likely a skip.
Sources: https://chessprogramming.org/Check_Extensions · https://github.com/pannonia-mickey/ChessEngine/pull/20 · https://github.com/Tors3/Triumviratus/releases · https://github.com/llyons05/Styx-Chess/pull/24 · https://github.com/kjhickman/veloce/pull/31 · https://github.com/bkim3164/ChessEngine/pull/28 (in-check evasions, +43 ± 34 — already present in morue)

**Complexity.** ~5–15 lines for extensions, ~10–20 for qsearch checks (needs check detection per move, ideally SEE-gated "safe checks" — pairs with siblings' E4-c). Risk: medium (explosion + tactical mis-evaluation).

**Failure modes / guards.** If extending checks: cap consecutive extensions per path, never extend inside qsearch, don't extend when it gives check *and* is a capture already searched deeper. If adding qsearch checks: only SEE-safe checks, only at low qsearch ply, and measure — the published trend is that quiet checks in qsearch hurt more often than they help. Never stand-pat while in check (morue already complies).

---

## 12. Mate distance pruning (MDP)

**Mechanism.** At node entry, clamp the window to the mate scores still reachable: `alpha = max(alpha, −MATE + ply)` (we can't be mated slower than this and still care) and `beta = min(beta, MATE − ply − 1)` (we already have a faster mate). If the clamped window inverts, return the bound immediately. Same clamp inside qsearch. Pure window hygiene — it never changes any non-mate score.

**Elo.** Small but real, and mostly a speed/correctness win in mate-heavy lines: **−0.5 ± 1.7** (Eleanor#197, accepted as neutral), **+2.0** [−4.2, +8.1] (coeusyk#612), **+24.5 ± 14.0** bundled with check extensions (rusty-chess-v2#57/#64). Realistic **0 to +5** standalone.
Sources: https://www.chessprogramming.org/Mate_Distance_Pruning · https://github.com/rektdie/Eleanor/pull/197 · https://github.com/coeusyk/chess-engine/pull/612 · https://github.com/jwallace145/rusty-chess-v2/pull/64

**Complexity.** ~8–15 lines at negamax + qsearch entry. Risk: near-zero *if* mate-score ply normalization is consistent.

**Failure modes / guards.** morue normalizes mate scores node-relative in the TT (`store_score`/`probe_score`); MDP must use the same ply-adjusted convention at every entry point or it will prune against wrong bounds and corrupt mate scores. Apply after the draw check, before the TT probe cutoff logic (or carefully integrated with it). Use `MATE_SCORE/2`-style thresholds consistent with the existing `mated_score(ply)` encoding.

---

## 13. TT replacement schemes

**Mechanism.** morue already uses depth-preferred replacement (a shallower store never evicts a deeper entry). The alternatives: *always-replace* (newest entry wins — better freshness, worse depth retention), *two-tier/two-level* (each slot holds one depth-preferred and one always-replace entry — the usual recommendation), and *aging* (entries carry a search-generation counter; stale generations are evicted first — only meaningful once the TT persists across `go` commands, which morue's does not yet: the table is rebuilt per `go` and cleared on `ucinewgame`).

**Elo.** Scheme tweaks on an already depth-preferred table: **~0 to +10**, mostly noise. The bigger lever for morue is *persisting the TT across `go` commands + aging*, not the scheme itself. Breuker et al.'s replacement-schemes study (research, not Elo) found subtree-size-based replacement beats depth-based in theory; two-tier is the standard practical compromise.
Sources: https://chessprogramming.org/Transposition_Table · https://www.researchgate.net/publication/2737817_Replacement_Schemes_for_Transposition_Tables · https://www.talkchess.com/forum3/viewtopic.php?f=7&t=60056&p=670440 · https://web.archive.org/web/20071031100051/http:/www.brucemo.com/compchess/programming/hashing.htm

**Complexity.** Two-tier: ~20–30 lines in `tt.rs` (second entry per slot or a second table + probe/store changes). Aging + persistence: ~20–40 lines touching `tt.rs` and `uci.rs` (table ownership across commands, age counter increment per `go`). Risk: low, but probe/store touch every search path — re-run the oracle suite.

**Failure modes / guards.** Always-replace alone tends to lose the deep PV entries that IID (§8) and SE (§6) depend on — another interaction. Aging without persistence is a no-op. Whatever scheme: keep the depth-0-is-empty marker convention and the mate-score normalization intact, and re-verify TT-cutoff exactness against the oracle suite (morue's guards already require this).

---

## 14. Techniques that interact badly

- **PVS (siblings' E4-a) × all forward pruning.** Futility, LMP, razoring, NMP, multi-cut must be disabled or tightened at PV nodes; a scout (null-window) node may prune, a PV node may not. Land PVS first, then gate every pruning technique on node type — retrofitting node-type gates later is error-prone.
- **LMR × null move.** Both reduce depth; a null search inside an LMR-reduced subtree (or vice versa) stacks reductions into tactical blindness. Standard guards: no null move when the parent move was reduced; keep morue's no-consecutive-nulls rule; cap total reduction.
- **LMP × futility.** Both prune late quiets at depth 1–3. Independent margins double-prune; either tune them as one system (futility margin per depth + LMP move count per depth, measured together) or expect one to subsume the other.
- **Razoring × quiescence checks.** Razoring drops into qsearch; with morue's captures-only qsearch, razor cuts are blind to quiet-check tactics (StratChess#1189 was exactly this bug). Either add SEE-gated safe checks to qsearch first or keep razor margins tiny.
- **Singular extensions × TT size/replacement.** SE needs deep, trustworthy TT entries; morue's 64K depth-preferred per-`go` table evicts them. Always-replace schemes make it worse. Fix the TT story (persistence + two-tier) before expecting SE gains.
- **SE × multi-cut.** They share the reduced search but pull opposite directions (extend vs cut); running both at one node wastes the shared work. Pick one per node type (SE at PV, multi-cut at non-PV cut nodes).
- **SE × IID.** Both fire at "PV node, no usable TT move"; running both doubles the cost of exactly those nodes. Prefer IID (cheaper) unless SE is measured clearly positive.
- **History/continuation history × LMR.** History-based reductions (§1 enhanced) are meaningless until a history table exists — sequence: siblings' E4-b history → §10 continuation history → history-based LMR tuning.
- **Check extensions × LMR/pruning.** Extending checks while reducing late moves causes search explosions and erratic scores; cap extensions per path (MAX_PLY helps) and never extend inside qsearch.
- **MDP × TT mate normalization.** MDP bounds must use the same ply-relative mate encoding as `store_score`/`probe_score`, or mate scores get corrupted silently.
- **Countermove/history tables × `ucinewgame`.** All heuristic tables (killers today, history/countermove tomorrow) must be reset on `ucinewgame`; morue's BASELINE_E4 already lists this as a state-hygiene guard.

---

## 15. Prioritized top-8 for morue (Elo gain per implementation effort)

Ranked for morue's actual starting point (negamax + TT + killers + guarded NMP + captures-only qsearch; siblings landing PVS/history/SEE concurrently). "Effort" = lines + risk in morue's codebase.

1. **Late move reductions, base** — biggest gain in the survey (+65 to +200 in small-engine SPRTs; even +30–60 post-PVS/history would be a win), ~30–50 lines. Pairs with siblings' PVS (re-search) and history (later tuning). Sources: CPW LMR, Glaurung article, maiolica#16, better-chess-engine#39, Matrex#33. *Then* enhanced reductions (history/cut-node/improving, +7 to +32: lemonate#341/#258/#263, Simple#58, veloce#79).
2. **Futility pruning + reverse futility** — +12 to +45 measured, ~15–30 lines, low risk, needs only the existing static eval. Sources: CPW Futility_Pruning, wompbreaker#99, maiolica#18, SoberChess#27, lemonate#179.
3. **Late move pruning** — +20 to +70 measured, ~10–20 lines, the cheapest Elo here; guard quiet checks (rusty-chess-v2#64 bug). Sources: CPW Futility_Pruning#Move_Count_Based_Pruning, wompbreaker#102, coeusyk#372, maiolica#24, BenBot#721.
4. **Countermove-based (continuation) history** — +15 to +20 for ordering, ~30–50 lines, low risk, and it unlocks history-based LMR and better pruning margins. Land after siblings' E4-b. Sources: CPW History_Heuristic, rusty-chess-v2#79, pannonia-mickey#23, Stockfish commits 2e96c51/240a5b1. (Plain countermove heuristic §9 is ~free but only 0–5 Elo — BenBot#798, lemonate#154 — do it only as a stepping stone.)
5. **Razoring** — +10 to +30 expected, ~15–25 lines, medium-high risk; only with the quiet-check guard (StratChess#1189) or SEE-gated qsearch. Sources: CPW Razoring, frayn.net, ferrook#6, StratChess#1128/#1189.
6. **Internal iterative deepening** — +5 to +22, ~20–35 lines, low risk; modest for morue because iterative deepening already refills the per-`go` TT, but cheap. Sources: CPW IID, wakwak#85, StratChess#885 (IIR variant).
7. **Mate distance pruning** — 0 to +5 Elo but ~8–15 lines and near-zero risk; mostly buys correctness/speed in mate lines and hardens the mate-score plumbing. Sources: CPW Mate_Distance_Pruning, Eleanor#197, coeusyk#612, rusty-chess-v2#64.
8. **Singular extensions (+ multi-cut at non-PV nodes)** — +20 to +40 at LTC but possibly negative at STC (BenBot#757 vs #822), ~40–70 lines, highest risk; only after the TT story improves (persistence/two-tier, §13) and history-based ordering exists. Sources: CPW Singular_Extensions/Multi-Cut, chessprogramming.net, meltdown#237, veloce#69, aurora#8, StockDory#149, talkchess t=83513.

**Surveyed but deliberately not in the top 8:**
- **Null-move verification (§5):** morue's NMP is already guarded (material, check, consecutive-null); verification is zugzwang insurance (~+32 ± 24 in the paper) that costs nodes everywhere NMP fires — revisit for endgame strength, not now. arxiv 0808.1125.
- **Check extensions / qsearch quiet checks (§11):** measured negative more often than positive (−10.7 pannonia-mickey#20; +9.7 for *removing* quiet checks, Triumph); morue already searches all evasions in check. Skip unless SEE-gated safe checks are specifically tested.
- **TT replacement scheme tweaks (§13):** morue is already depth-preferred; scheme swaps are 0–10 Elo noise. The real TT win is persisting the table across `go` commands + aging — treat as its own experiment, and a prerequisite for SE.
- **Multi-cut standalone (§7):** +4.1 ± 2.6 on top of SE (StockDory#149) — only worth it bundled with §8's SE work.

**Suggested sequencing given siblings in flight:** PVS (E4-a) → history (E4-b) → SEE (E4-c) land first; then LMR base (needs PVS re-search) → futility + LMP (tune together) → continuation history → history-based LMR enhancements → razoring (with check guard) → IID → MDP anytime (independent) → TT persistence + two-tier → SE/multi-cut last.

---

## 16. Source list

Chess Programming Wiki (primary reference for mechanisms):
- https://chessprogramming.org/Late_Move_Reductions
- https://chessprogramming.org/Futility_Pruning (incl. #Move_Count_Based_Pruning section for LMP)
- https://chessprogramming.org/Razoring
- https://chessprogramming.org/Null_Move_Pruning · https://chessprogramming.org/Depth_Reduction_R
- https://chessprogramming.org/Singular_Extensions · https://www.chessprogramming.org/Multi-Cut
- https://chessprogramming.org/Internal_Iterative_Deepening · https://chessprogramming.org/Move_Ordering
- https://chessprogramming.org/Countermove_Heuristic · https://chessprogramming.org/History_Heuristic
- https://chessprogramming.org/Check_Extensions · https://www.chessprogramming.org/Mate_Distance_Pruning
- https://chessprogramming.org/Transposition_Table · https://chessprogramming.org/Pruning

Engine-author writeups / papers:
- Glaurung LMR article (archive): https://web.archive.org/web/20150212051846/http:/www.glaurungchess.com/lmr.html
- David-Tabibi & Netanyahu, Verified Null-Move Pruning (ICGA J. 25(3)): https://arxiv.org/abs/0808.1125
- Breuker et al., Replacement Schemes for Transposition Tables: https://www.researchgate.net/publication/2737817_Replacement_Schemes_for_Transposition_Tables
- Bruce Moreland, The Main Transposition Table (archive): https://web.archive.org/web/20071031100051/http:/www.brucemo.com/compchess/programming/hashing.htm
- frayn.net Beowulf theory (futility+razoring ~75 Elo claim): http://frayn.net/beowulf/theory.html
- chessprogramming.net (Maverick/Juggernaut author, SE ~+34 Elo): https://www.chessprogramming.net/juggernaut-2-0-released/
- Ethereal releases (per-patch Elo culture): https://github.com/AndyGrant/Ethereal/releases
- TalkChess: SE Elo thread https://talkchess.com/viewtopic.php?t=83513 · TT replacement schemes https://www.talkchess.com/forum3/viewtopic.php?f=7&t=60056&p=670440

Small-engine SPRT measurements (GitHub PRs, all cited inline above):
- LMR base: maiolica#16, better-chess-engine#39, Matrex#33, pannonia-mickey/ChessEngine#8, rusty-chess-v2#48, Tacktixs#35
- LMR enhanced: lemonate#341/#258/#263, Simple#58, BenBot#671, Chess_Engine#19, veloce#79, Stockfish#5727
- Futility: wompbreaker#99, maiolica#18, SoberChess#27, better-chess-engine#39, lemonate#179
- LMP: wompbreaker#102, coeusyk#372, maiolica#24, BenBot#721, rusty-chess-v2#64
- Razoring: ferrook#6, StratChess#1128/#1189
- Null move: stone-chess-go#121, verified NM paper (above)
- SE/multi-cut: meltdown#237, veloce#69, aurora#8, BenBot#757/#822, StockDory#149, ferrook#20/#21
- IID: wakwak#85, StratChess#885
- Countermove/history: BenBot#798, lemonate#154, coeusyk#476, rusty-chess-v2#79, pannonia-mickey#23, Tacktixs#35, Stockfish commits 2e96c51/240a5b1/675f6a0
- Checks: pannonia-mickey#20, veloce#31, bkim3164#28, Styx-Chess#24, Triumph/Triumviratus releases
- MDP: Eleanor#197, coeusyk#612, rusty-chess-v2#57/#64
