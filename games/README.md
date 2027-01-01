# Historical match games — PR #11 analysis artifacts

> ## DATA CAVEAT — READ BEFORE USING THESE NUMBERS
> **(added in the independent re-review of the tools-hardening rev, commit 14b831b)**
>
> 1. **game_09 hit the 160-ply cap and was ADJUDICATED — it is NOT a real draw.**
>    `game_09_book_sf1800_b.pgn` (book-exit suite vs SF 1800, morue Black) reached
>    `plies = 160` = the `--max-plies 160` cap with the game still undecided. The
>    **old** (pre-hardening) `tools/play_and_save.py` recorded ply-cap games as
>    `result = "1/2-1/2"`, `morue_result = "draw"`. It is the **only** game at
>    160 plies in this set (verified against `results.json`).
> 2. **All 24 historical games lack `termination` / `adjudicated` fields** — they
>    were produced before the hardening rev added them, so ply-cap adjudications
>    vs real draws cannot be distinguished from `results.json` alone (except via
>    `plies == 160`, which identifies game_09 here).
> 3. **All historical outputs in this PR predate the tooling hardening**, and the
>    old draw/win-rate counts **include this misclassification**: the recorded
>    **6W-5L-13D** should be read as **6W-5L-12D + 1 adjudicated (game_09)**
>    until the match is re-run with the hardened tool. Any win-rate drawn from
>    these files inherits the error.
> 4. Historical files are **preserved as-is (not rewritten)**. To get
>    termination-aware results, re-run the hardened `tools/play_and_save.py`
>    (ply-cap games now record `termination="ply_cap_adjudicated"`,
>    `morue_result="adjudicated"`, PGN `Result="*"` + Termination header, and
>    `summarize_results()` counts them separately from real draws).

## Contents

- `game_XX_<suite>_sf<elo>_<w|b>.pgn` — 24 games (12 book-exit + 12 endgame
  suite starts, vs Stockfish 19 at UCI_Elo 1800/2500, movetime 150ms, max 160 plies)
- `results.json` — per-game results **as recorded by the old pre-hardening tool**
  (no `termination` field; see caveat above)

Related caveats live at the top of `../ANALYSIS.md` (§0) and in
`../analysis/tool_hardening_pytest.txt` (hardening test evidence).
