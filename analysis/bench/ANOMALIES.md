# Anomalies observed in this benchmark run

Run metadata: see `loss_bench.json` → `metadata` (2027-01-01, depths 4/6/8,
cap 300s, load 82→32 on 8 cores, all rows deterministic, 0 capped).

## Row: FEN `3qr1k1/3bppb1/3p2p1/ppr3B1/2nNPQ1P/1B3P2/PPP5/1K1R3R w - - 0 1`, depth 8 (game 6 critical position)

- morue produced **no info line and no bestmove**; the process **exited
  after 14.85s** (stdout EOF). Both duplicate runs behaved identically
  (hence `morue_deterministic: true` — determinism of the failure, not of
  a result). Row recorded with null morue move/score/nodes.
- Depths 4 and 6 on the same FEN completed normally (d6: 723,711 nodes,
  7.39s, move f4c1). SF19 completed d8 normally (h4h5, +22).
- **Suspected engine bug (needs reproduction when a CPU token is
  issued):** search-thread crash at depth 8 on this tactically complex
  position. Source evidence (read-only inspection, origin/main @ 4546630):
  - `src/uci.rs:195` spawns the search with plain `thread::spawn` —
    **default 2 MiB stack, no `stack_size`** — while `src/search.rs`
    recursion (negamax + quiescence, `MAX_PLY = 100` cap at
    `src/search.rs:26`) deepens with depth; a stack overflow aborts the
    whole process with no bestmove, matching the observed stdout EOF.
  - `src/uci.rs:179` (`join_worker`) reports search-thread panics only
    via `eprintln!` (stderr) and prints no bestmove — a panic would also
    leave a client waiting; the benchmark driver did not capture stderr
    in this run (driver limitation, fixed in `tools/loss_bench.py`:
    `morue_error` / `morue_stderr_tail` fields now recorded).
- **Action for master:** reproduce with stderr captured, e.g.
  `printf 'uci\nposition fen 3qr1k1/3bppb1/3p2p1/ppr3B1/2nNPQ1P/1B3P2/PPP5/1K1R3R w - - 0 1\ngo depth 8\n' | <binary>`
  and check exit status/stderr; if it is a stack overflow, the fix is a
  `thread::Builder` with explicit `stack_size` in `spawn_search`
  (engine-source change — outside this analysis PR's scope).

## Driver limitations noted (fixed in the committed script)

- This run's driver did not capture morue stderr, so the crash reason is
  inferred, not confirmed. `tools/loss_bench.py` now records
  `morue_error` and `morue_stderr_tail` per row.
- SF19 static eval returns none for in-check positions (SF19 behavior);
  none of the 5 critical FENs were in-check, so no static rows were
  excluded in this run.
