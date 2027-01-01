# opt-2-attack — isolated attack-scan hunk

- Base: `origin/main` @ `63d794d`; source hunk: PR #10 head `ff5e58b`.
- Included: `src/board/mod.rs` early-exit `scan_attackers` and the directly
  related comment in `src/main.rs` only.
- Excluded: `sort_by_key`, `SearchPath`, the depth clamp, and boundary tests.
  `src/search.rs` retains the original `Vec` repetition path and original
  `sort_by_cached_key`.

## Sort disposition

`sort_by_key` is intentionally left out of both split branches. Independent
review measured **5.69× `move_score` recomputation**, **+33.8% isolated sort
cost**, and approximately **+1% engine regression**. It is a likely revert,
especially because E4-c/SEE would make repeated key evaluation hazardous.

No engine commands were run to prepare this split. Attack semantics and list
order were reviewed on the PR head; clean-load timing remains required. This
local branch is unpushed and is not independent merge approval.
