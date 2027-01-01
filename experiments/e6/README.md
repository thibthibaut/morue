# E6-a archival scope — pre-refactor evidence versus current unverified refactor

Master spot-check: 2027-01-01. Documentation only; no engine, Cargo, project tool, SSH, or sealed/heldout access was used for this archival package.

## Git and artifact identity

- Local branch/base: `e6-a` at `49738752c383847a87b73331578d34d32bc29bbe`.
- Master-observed worktree status: modified `src/eval.rs` and `src/main.rs`; untracked `src/kpk.rs`, `E6-LOG.md`, `E6-REVIEW.md`, `E6A-ABLATION-PROTOCOL.md`, and tools/Syzygy assets. The tracked diff alone is 776 insertions/23 deletions; untracked files are additional.
- No commit, push, PR, or merge is claimed. Missing local remote-tracking refs are not used to infer remote state.
- `e6a-local-artifacts.sha256` records current local file identities only. It is not behavioral verification and does not make the current code a merge candidate.

Published document identities (exact copies of the local documents):

- `e6a-log.md`: `b1dc52091598012a8f2a1e2dce1ad66a9c9bba932f3c3a06bfb9179dccf7711f`.
- `e6a-review.md`: `94b17408df7227bd07b60204656102fc1ab47a18e6b51c75003eb4ade3f1d44d`.
- `e6a-ablation-protocol.md`: `f00d864fe99234db339e7ba1f93d4026d9e9de5a2ea80f15e085d78c0342ede4`.
- `e6a-local-artifacts.sha256`: `031147ea387c08282acc171f74690415c8a0ac12bec5753f2cb83a72f1cd805f`.

Current local engine code and tool implementations are deliberately not published as verified artifacts by this documentation PR.

## Evidence scopes that must not be conflated

### Phase 1, pre-refactor local evidence

The independent review targeted the earlier worktree state based on `4973875` and reports `src/kpk.rs` at 744 lines and 146+4 tests. It independently reproduced:

- Syzygy WDL agreement **662,704/662,704 = 100%**;
- own retrograde-oracle WDL agreement **662,704/662,704 = 100%**;
- Blend300 self-play **5W 7D 0L** at depth 6 over 6 FENs × 2 colors, seed 42 (thin n=12 evidence, not a strength certification);
- bench `pawn_endgame`: candidate **cp0/e1f2** versus reference **cp95/e2e3**, with the other 6/7 bench cells bit-identical.

The review verdict is **SAFE TO SCREEN**, not merge-ready; simplicity and strength-conversion concerns remain binding. These results are historical pre-refactor evidence and must not be attached to the current refactored files as verified current-code results.

### Implementer-only or degenerate evidence

- Override **2W 10D 0L** and three repetition draws are implementer-reported; the independent reviewer explicitly did not reproduce them (`E6-REVIEW.md` MINOR 4). They are NOT_VERIFIED, not an independent negative result.
- Dev KPK subset **67/67 draws, labels 0** is implementer-recorded and degenerate for the proposed MAE target.

### Current refactor and ablation

Current artifacts have different identities/sizes (`src/kpk.rs` 852 lines, `src/eval.rs` 404, `src/main.rs` 3343) and only implementer-recorded 148+4 tests, clippy, and CLI spot-checks. Exhaustive fixpoint, Syzygy, retro, bulk, legality, variant, heuristic-agreement, and fastgate checks remain pending.

The ablation protocol is **UNEXECUTED**: no variant builds, batch evals, dev MAE, fastgate, or screen recommendation. Its script was syntax-checked only. Reactivation requires a new master task, fresh evidence, an explicit CPU token, and panel approval. No result value may be invented for these pending stages.
