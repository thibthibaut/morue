# OPT2 corrected evaluation harness — PRE-REGISTRATION v3 (final pre-data)

- **Status:** v3 pre-registration. **NO_MEASUREMENT — no measurement data exists.** Every
  number herein is a read-only provenance fact re-verified 2027-01-02T10:34Z (Appendix A). No
  engine, build, test, benchmark, or old-harness execution; no network/SSH/Pookie/sealed data;
  no repo or GitHub mutation. This document does not implement the harness.
- **Supersedes:** v2 `opt2-prereg-v2.md` SHA-256
  `069b60fad28f4a885d4504132c06b4eaf2296832fa568bafd587803f039f77ec`, which received an
  independent **NO-GO** re-review (`opt2-prereg-v2-review.md` SHA-256
  `a6f40c6cb4162aee3d16ef78b1faa2ef14612c546f80f28d1c5635ff8bf87eeb`, 2027-01-02T10:33Z) with
  exactly **one** remaining blocking issue (v2-B9) plus nits n1–n8. v3 pins v2-B9 with the
  reviewer's recommended operative wording and applies n1–n8; **all prior B1–B8 / R1–R9
  resolutions and all provenance pins are unchanged** (compliance matrices:
  `opt2-prereg-v3-changes.md`). v1 draft, v1 review, v2, v2-changes, and both reviews are
  preserved unchanged.
- **Lineage:** v1 draft `b250e52915bccde97527ebb59fa2035ef789eb79fcfa59eb347a754dda9e67fc` →
  v1 review `946bd2762f7847ac48d5e19ac796c0d625492705c596b8349906170b5c1e3837` (NO-GO, B1–B8 +
  R1–R9) → v2 `069b60fa…f77ec` + changes `5beacc4c2332c9c451310e8112214e1f57e258563ffbbc5fed5a78ed5c98b6a0`
  → v2 review `a6f40c6c…7eeb` (NO-GO, v2-B9 + n1–n8) → **v3 (this document)**.
- **Amendments:** fixed before any measurement (METRICS.md rule 1). Any post-data amendment
  is logged via CORRECTIONS.md and voidates the affected claim. **Any change to the base or
  candidate head voids this pre-registration** (§2, R6).

---

## 1. Hypothesis, scope, claim separation

Four separable claims, never conflated (§12):

- **H-identity:** candidate `d0b6364…` yields bit-identical search fingerprints
  (depth/nodes/score/mate/bestmove) to base `4b41b4d…` at requested depths d5–d8 over the
  pinned suites — 236 **requested** position-depth rows over **59 unique positions**, with
  per-row depth classification (§8; never "236 meaningful/full-depth rows").
- **H-allocation:** candidate strictly reduces allocation **suite totals** (events AND gross
  bytes) vs base at d5 on the 7-position bench suite, measured with a counting allocator in
  fresh source copies (§9).
- **H-timing:** no wall-clock regression beyond A/A-calibrated upper bounds at d7/d8 under a
  clean revision+binary-bound window (§10). Bounds are **asymmetric upper bounds only**;
  speedups are unbounded and never penalized (N2).
- **H-strength:** **not evaluated by this harness**; requires the separate full strength gate
  of §11 (R2). Candidate motivation per binding Readme policy: "Minimum dynamic allocation —
  zero in hot paths if possible… instead of `Vec` in move generation, **attack detection**,
  and the search path"; search changes "must prove strength conversion in gates before
  merging".

**Scope:** one candidate commit on one base; the two-file diff only; the two pinned suites
from the archived base; Mac-local, jobs=1; stdlib-only harness (§6); old harness is defect
reference only (§14); no sealed/heldout data (FRESH_HOLDOUT_PROTOCOL respected; its
byte-identity reuse rule is consciously **declined** for OPT2, §11).

## 2. Provenance pins (commits, diff, suites, binaries)

Pin commits, never branch names. Local `main`=`fdde0c32bf3e493bc2b487b1262e0a05e377d5e8`
(`4b41b4d…` is not its ancestor); checkout HEAD=`940e5a63bb45782f92bc0aaa7eb4299bbdb2be2c`;
neither is ever a pin.

| Item | Pinned value (re-verified 2027-01-02T10:34Z) |
|---|---|
| Base commit / tree | `4b41b4d32229978b08f22277e5b9cae4eeabc6fc` / `d2fcbe1c4cb4bc77154f0646094df4e2fa649736` |
| Candidate commit / tree / parent | `d0b63643d0e9b8d13b6416b610e21abde84bdc6e` / `ff3973cfa89471515e3bf99031c126baa61b30e6` / exactly base (1 parent line, non-merge) |
| Candidate diff SHA-256 | `fa72f6e8b6b4e1a319e2273edd6caeb7e15d862fc1afff4203fdabcdb47f279d` (= `opt2-attack.diff`; numstat 34/13 `src/board/mod.rs` + 33/1 `src/main.rs` = +67/−14, exactly those two `M`) |
| `tools/search_eval.py` @ base | SHA-256 `6193338d50e41446e9c4fae855fef158854d324d489630ad263e79b14cb161c3` (7 `BENCH_POSITIONS`) |
| `tools/endgame_suite.fen` @ base raw | SHA-256 `5aae4e0fdd8f7cb0dadd9a6334072b189acf203e0262361bbdb9b53a1bcff205` (52 rows = 40×4-field + 12×6-field) |
| Normalized endgame (52) / bench (7) / combined (59) | SHA-256 `13f729e1e11371eb04c2d03bf77cedbb7c2d7f54c0bd9b020bf10e3d43d586cf` / `224dbf21f21e4add03dc6e1e1802e489cc88ea48ebc45c19a9a459493a1578fb` / `07aef3c2110fac0d00933d9b35c73b6429547ea540db2800b29ebe893d50bb32` (construction §7) |
| Base / candidate **uninstrumented release** binary SHA-256 | recorded at build time (§5); re-verified before every phase; **these** are the SHA-256s bound in every window declaration (§10) |
| Live main (recorded separately, never substituted) | `origin/main`=`27bb47d6a5379885d169040727ed46ea24a08357` (PR #53 C-78 docs merge; parents `4b41b4d…`+`e313c005635ebb28001f3fdd0b1fac01fbd3d0b2`); diff vs base docs-only (+6 CORRECTIONS.md, +7 EXPERIMENTS.md, +2 metrics.csv); `tools/` byte-identical to base |

**Head-change clause (R6):** any amend/rebase/new head of base or candidate voids this
pre-registration; re-issue with new pins plus a fresh independent exact-head review is
required before any measurement. §13's hash-mismatch stop enforces this mechanically.

**Refusals (→ exit 1, §13):** candidate==base; parent≠base; merge commit; any pinned-hash,
suite-hash, manifest, or binary-hash mismatch.

## 3. Withdrawn evidence (explicit non-reliance)

- **C-78** (live-main CORRECTIONS.md §20): old `identity_position_depth_pairs_passed=236`
  (metrics.csv line 258) is invalid — 40 four-field FENs were sent raw, rejected by the engine
  (`info string position: expected 6 FEN fields`, board unchanged), and the driver printed
  PASS anyway; all 40 matched startpos identity at d5–d8 (d5 27962/b1c3/cp40; d6 63444/b1c3/
  cp0; d7 600631/e2e4/cp35; d8 954590/e2e4/cp0; `harness-fen-audit.json/.txt`).
- **"76"** = 19×4 upper-bound arithmetic only, not a verified count.
- **Old rows' provenance (R3):** metrics.csv lines 258–260 record candidate
  `8c7598eac6b0d6ed4000abbbe180624510e7fb54` with reference source
  `4546630650250e623580f37bdec180ea28e5d9f0` — **neither** is the current candidate
  `d0b6364…` nor base `4b41b4d…`. The old allocation deltas (−50.87% events, −6.28% bytes)
  are therefore **not** A/B against the pinned base; all are re-measured from scratch (§8–§9).

## 4. Source acquisition: `git archive` + manifest verification (modes included, R5)

Per pinned rev (base, candidate; fresh copies again for §9): `git archive --format=tar` into a
fresh run dir; record archive SHA-256 + tree SHA; extract with `filter="data"` (Python 3.14.8
supports it) or equivalent member validation (no absolute paths/`..`/links/devices); verify
the extracted manifest against `git ls-tree -r <rev>` comparing **path, blob ID, and file
mode** (base contains one mode-100755 file, `tools/fastgate.sh`; a blob-only check would miss
a mode change). Preconditions verified at base: no `.gitattributes`, no symlinks. Record
toolchain + scrubbed env. Any mismatch → exit 1.

## 5. Builds, gates, prerequisites, jobs=1, phase budgets

- Build **both** sides from their archives, separate target dirs, `cargo build --release -j 1`
  with `CARGO_BUILD_JOBS=1`; **no prebuilt reference binary**. Record both **uninstrumented
  release** binary SHA-256s immediately; re-verify before every phase.
- Named gates on both archived sources, all `-j 1` / `--test-threads=1`: (1) build;
  (2) `cargo test --release`; (3) **named perft phase** `cargo test --release perft` — kept
  **deliberately** although it duplicates tests already in (2): it is intentional explicit
  perft evidence, not redundancy to be trimmed (R9); (4) `cargo clippy --all-targets -- -D
  warnings`. Any failure → **exit 1 (NO-GO for the affected claim)** (n2).
- **Mac prerequisites (R9, verified present 2027-01-02):** python3 **3.14.8** (tarfile
  `filter`, `fcntl.flock`, `os.getloadavg`); `cargo`, `rustc`, `cargo-clippy`/`clippy-driver`
  in `~/.cargo/bin`; `shasum -a 256`; git. Record versions in `report.json`.
- **jobs=1 everywhere:** `CARGO_BUILD_JOBS=1`, `-j 1`, `--test-threads=1`; engine searches
  strictly sequential, one process at a time; single harness instance via `flock`.
- **Hard phase budgets:** each build/test phase and each identity/allocation phase
  **≤ 15 min**; A/A calibration **plus** candidate timing **≤ 60 min total** (combined, §10).
  A phase may start only if it can finish within both its budget and the window's
  `expires_at`; **no phase chaining beyond the authorized window(s)** (§10, n5). Any budget
  or expiry miss → **NOT_EVALUATED (exit 4)** for the affected phase (§10/§13), never a pass.

## 6. Harness constraints; `harness_sha256` definition (B8)

- **Python 3 stdlib only** (`subprocess, select, hashlib, json, statistics, tarfile, ast,
  fcntl, os, sys, time, pathlib`); **no python-chess, no uv, no network**. `search_eval.py`'s
  only `chess.` use is inside `cmd_mae` (not run here); the 7 bench FENs are extracted from
  the archived file via stdlib `ast.literal_eval` and hash-verified (§2). Own minimal UCI
  driver: unbuffered pipes + `select`, timeouts, read-until-`bestmove`, captures **all**
  lines.
- **`harness_sha256` (B8):** SHA-256 over the canonical UTF-8 manifest of lines
  `"<file_sha256>  <relpath>\n"` (two spaces), **sorted by relpath**, covering **every**
  harness file. The manifest itself and `harness_sha256` are recorded in `report.json` and
  `harness_sha256` is bound in every window declaration (§10). Per-file SHA-256s are also
  recorded.

## 7. Suites: normalization, info-string rejection, exact counts, exit mapping

- **Normalization (N7):** every FEN normalized to exactly six fields; 4-field rows get
  explicit defaults `halfmove=0 fullmove=1` appended (`"<fen4> 0 1"`), 6-field rows pass
  through. This is the repo's own precedent — `norm_fen()` at `tools/search_eval.py:133–137`
  @ base appends exactly `" 0 1"`; the old defect was bypassing it. **Caveat:** `0 1` is a
  convention, not a recovered game state; A/B validity is unaffected because both arms
  receive identical FENs. Canonical combined construction (bench order then endgame file
  order, `\n`-joined, trailing `\n`) must reproduce SHA-256 `07aef3c2…bb32`.
- **Six-field assert is mandatory (R4):** the engine **silently truncates** `position fen`
  with >6 fields (`parts.by_ref().take(6)`, `src/uci.rs:235` @ base) with **no** info string —
  the harness's own assert is the only guard. Preserve per-row mapping
  `{suite,row_index,raw_fen,normalized_fen,raw_sha256,normalized_sha256}`; hash the mapping
  and normalized suite files into `report.json`.
- **Info-string rejection (R4):** scan **all** engine output lines on every `position`/`go`;
  **any** line starting with `info string` aborts the run (exit 2). Emitters at base:
  `src/uci.rs:106` (`invalid go command`) and `:222,230,237,244,248,254,265,274`
  (`position:` rejections). Normal `go depth N` emits none, so no false-abort risk.
- **Exact nonempty counts:** bench **7**, endgame **52** (raw histogram 40×4 + 12×6),
  combined **59**; unique normalized positions **7 / 52 / 59**, overlap **0** (asserted;
  pre-registered values re-verified 2027-01-02). 236 = 59 × 4 requested depths.
- **Exit mapping (B1, uniform):** suite/count/manifest/provenance/verification failures →
  **exit 1** everywhere (§7/§8/§12/§13); any `info string` line or fingerprint mismatch →
  **exit 2**. No vacuous PASS: empty suite, wrong count, non-six-field row → exit 1.

## 8. Phase A — Identity (all 236 requested rows executed and compared; classified)

- **Reset discipline & lifecycle (B3):** **every** search in **every** phase, on **both**
  arms and **both** repeats, is preceded on that arm's process by `ucinewgame` + `isready`
  (wait for `readyok`) — the TT persists across `go` and is cleared **only** on `ucinewgame`
  (`src/uci.rs:72–74`, `src/search.rs:84–85` @ base), so a warm TT would change nodes.
  Phase A and Phase C use **one persistent process per arm** with strictly sequential
  commands (read-until-`bestmove` before the next command; a new `position`/`go` silently
  discards a running search). Phase B uses one fresh process per position/arm (§9).
- **Execution:** for each requested depth d ∈ {5,6,7,8} × each of 59 normalized positions:
  reset, `position fen <normalized>`, `go depth <d>`, on both engines, interleaved
  alternating order per (depth, position index) (kept for uniformity with §10, N4); each row
  run **twice per arm** under the same pinned reset.
- **Fingerprint:** `{depth_reported, nodes, score_cp, mate, bestmove}` from the single
  `info depth …` line before `bestmove` (engine emits exactly one info + one bestmove per
  search, `src/uci.rs:431–451`); `depth_reported` is part of the comparison, so arm
  divergence in achieved depth is caught.
- **Row classification (B2) — executed and compared for all 236 requested rows, then
  classified:** **full-depth** (`depth_reported == requested`), **mate-shortened**
  (`depth_reported < requested` with a mate score — winning forced mates stop iterative
  deepening early, `src/search.rs:124–128`), **terminal** (`bestmove 0000`, depth 0 —
  `src/uci.rs:442–446`). Report subtotals per class per depth (bench 28 + endgame 208 requested
  rows). **Terminal rows are never vacuous evidence:** they are reported as their own
  subtotal, excluded from any "meaningful pairs" count, and identity reporting states
  "236 requested position-depth rows compared, of which N full-depth / M mate-shortened / K
  terminal" — never "236 meaningful/full-depth rows".
- **Pass rule:** base fingerprint == candidate fingerprint exactly on all 236 rows, and
  within-arm repeats identical (determinism check meaningful only under the pinned reset).
  Any mismatch or info-string line → **exit 2**; later phases do not run. Budget ≤ 15 min.

## 9. Phase B — Allocation A/B (primary 7-position d5 suite only; suite-totals GO)

- **Scope (R8):** primary **7 bench positions at d5 only**; the optional secondary
  52-position allocation suite is **dropped entirely**.
- **Instrumentation:** counting allocator as a **separate module** (`alloc_count.rs` + one-line
  `mod` + `#[global_allocator]` + stderr epilogue) injected into **fresh copies** of both
  archived sources — no in-place mutation of §5/§8/§10 trees, no header-prepend; diff audit
  recorded (only module + `mod` line + epilogue may differ). Both instrumented binaries built
  fresh (`-j 1`); SHA-256s recorded.
- **Pinned counter semantics (B4):** **events** = each `alloc` / `alloc_zeroed` / `realloc`
  call counted **once**; **gross bytes** = sum of requested `size` (`new_size` for `realloc`);
  **`dealloc` never subtracts** (gross, not net/peak); counters **snapshotted before any
  printing** (the epilogue's own formatting must not allocate after the read).
- **Process lifecycle (B3/B4):** **one fresh engine process per (position, arm)** in Phase B,
  so per-position counters exist; each process still gets `ucinewgame`+`isready` before its
  search (§8 discipline).
- **Identity cross-check:** instrumented per-position fingerprints must match each other and
  the uninstrumented Phase-A d5 rows for the same 7 positions (identical command streams both
  arms). Mismatch → exit 2.
- **GO rule (B4, fixed now):** allocation GO iff on **suite totals** over the 7 positions:
  `events_cand_total < events_base_total` **and** `gross_bytes_cand_total < gross_bytes_base_total`.
  Per-position deltas are reported; **positive per-position deltas are flagged but are not
  independently gating**. Claims stated only as events/gross-bytes deltas. Budget ≤ 15 min.

## 10. Phase C — Timing (only after Phase A + B GO; calibrated, windowed, budgeted)

**Ordering:** runs only if identity GO and allocation GO; otherwise NOT_EVALUATED (exit 4).

**Window declarations (B5/B8, n4/n5):** master-issued, user-only-writable location (not
world-writable `/tmp`), exact single line — **full 40-hex commit values and full 64-hex
binary/harness values, never truncated or abbreviated** (n4):

```
OPT2_WINDOW kind=AA|TIMING base_commit=4b41b4d32229978b08f22277e5b9cae4eeabc6fc candidate_commit=d0b63643d0e9b8d13b6416b610e21abde84bdc6e base_binary_sha256=<full 64-hex SHA-256 of the §5 uninstrumented base release binary, as recorded in report.json> candidate_binary_sha256=<full 64-hex SHA-256 of the §5 uninstrumented candidate release binary, as recorded in report.json> harness_sha256=<full 64-hex §6 manifest hash> issued_at=<ISO8601Z> expires_at=<ISO8601Z>
```

Checks: exact-line equality computed on the **full** strings (bound to both revs + both
**uninstrumented** binary SHA-256s + `harness_sha256`), freshness (`now < expires_at`),
exclusive `flock`, re-checked **immediately before and after every session**. `kind=AA` and
`kind=TIMING` are **separate declarations and may be separate windows** (n5): the `T_m(d)`
calibrated in the AA window **apply to** the TIMING window; **both** windows must meet the
**identical cleanliness standard** (same pre-check/after-check load rules below, `uptime`/`ps`
snapshots, `flock`, before/after re-checks) and **bind identical revs, uninstrumented binary
SHA-256s, and harness_sha256**. The **combined AA + TIMING budget remains ≤ 60 min**, and
**no re-run or phase chaining outside the authorized window(s)** is permitted (n5). Load
alone never authorizes timing.

**A/A calibration (B5/B6, n1/n6):** for each depth d ∈ {7,8}, **exactly one A/A session,
attempted exactly once**, all A/A sessions inside **one** valid `kind=AA` window. Each A/A
session uses **fresh processes** (arm A vs arm B, both base — two independently built base
binaries if their SHA-256s differ, else the same binary in both arms, recorded) under the
interleaved median-of-5 protocol. **A/A sessions compute the same three metrics
(`total_ratio`, `median_non_short_ratio`, `max_non_short_ratio`) under the identical
eligibility rules as candidate timing** — same depth/terminal exclusions
(`depth_reported != requested` or `bestmove 0000`/depth 0 excluded from gating ratios) and
the same eligible non-short definition (`max(base,cand) ≥ 0.05 s` from same-session medians,
`base_median == 0` excluded+reported) — so `s_m(d)` is calibrated on identical definitions
(n6). `s_m(d) = max(0, AA_metric_m(d) − 1)` from that single session's five-sample medians.
**Any invalidated A/A session (load, window, provenance, identity) makes the whole Phase C
NOT_EVALUATED (exit 4); no re-run**, absent a logged amendment that voids the timing claim
(B6). *(Design disclosure, n1: v1 specified 3 A/A sessions per depth with `s_m(d)` = max
excess across the 3; v2 changed to exactly one session per depth retaining the same `3 ×`
multiplier; v3 retains exactly one fail-closed session per depth. This conservatism reduction
is deliberate, fixed pre-data, and disclosed — not hidden — in `opt2-prereg-v3-changes.md`.)*

**Thresholds (fixed pre-data; N2 asymmetric):** `T_m(d) = 1 + max(floor_m, 3 × s_m(d))` for
m ∈ {total_ratio, median_non_short_ratio, max_non_short_ratio}, floors
`floor_total=0.01, floor_median=0.01, floor_max=0.05`. Legacy 1.02/1.10 are **not** adopted
unless calibration yields them; computed `T_m(d)` are written into `report.json` **before**
candidate timing. Upper bounds only; ratios < 1 (speedups) are unbounded and never penalized.

**Session protocol:** interleaved **median-of-5** (`statistics.median` of exactly 5 samples
per arm per position; `runs==5` asserted) at d7 and d8 over the 7 bench positions, alternating
order per (run, position index); per-row identity re-checked in the timing JSON; both
uninstrumented binary SHA-256s re-verified before the session; one persistent process per arm
with §8 reset discipline before **every** search.

**Load rules (v2-B9, pinned with the reviewer's recommended operative wording):** pre-check:
fresh multi-sample `os.getloadavg()` — **all 3 samples, taken 5 s apart, must have
load1 < 1.0**; **pre-session baseline = max of those 3 samples**; plus `uptime` and `ps`
snapshot (METRICS.md rule 2). After-check (single rule): **load1 must return to ≤ pre-session
baseline + 0.25 within 60 s, sampled every 5 s** (the engine has exactly one search worker
thread plus an idle stdin reader, N1; macOS 1-min loadavg decays with ~60 s time constant, so
no absolute post-session threshold is imposed). All samples logged. Any failure → stop (§13).

**Metric definitions (B5, fixed):** per-position `ratio = cand_median / base_median` from the
same session's five-sample medians; **`base_median == 0` → row excluded and reported**.
**Eligibility (B2):** every row with `depth_reported != requested` **or** terminal
(`bestmove 0000` / depth 0) is **excluded from all gating ratios and reported separately**.
**Non-short:** `max(base_median, cand_median) ≥ 0.05 s` from the same session's medians.
`total_ratio = Σ cand_medians / Σ base_medians` over **eligible non-short** rows;
`median_non_short_ratio` / `max_non_short_ratio` over per-position ratios of eligible
non-short rows. **Eligible timing sets must be nonempty** — if a depth has zero eligible
non-short rows, that depth is NOT_EVALUATED (exit 4), not a pass.

**GO rule:** timing GO iff at **both** d7 and d8 all three ratios ≤ their calibrated `T_m(d)`.
Otherwise NO-GO (exit 3). **Budget:** combined A/A + candidate timing ≤ 60 min; window expiry
or budget miss → NOT_EVALUATED (exit 4); no phase chaining beyond the authorized window(s)
(§5, n5).

## 11. Phase D — Strength (separate full gate; R2, n7)

- Not evaluated by this harness. Required gate per METRICS.md panel metric 4 (live main):
  `tools/match.py --opponent engine --opponent-engine <SF19> --opponent-elo {1800|2500}
  --movetime 200 --start-fens book_exits20.fen --games-per-fen 2` (colors reversed) +
  `--syzygy-path <tables>` — 40 book-exit paired games with Syzygy TB adjudication,
  **self-contained A/B** (fresh main reference blocks in the same session), reporting
  winrate + **two-proportion z/p** vs reference (`gate_sf1800_200ms` / `gate_sf2500_200ms`).
- `match.py` requires `uv run --with python-chess`, a Stockfish binary, and Syzygy tables —
  **outside the stdlib-only scope of §6, which binds only the OPT2 harness**. Venue is an
  **exclusive Pookie window** (METRICS.md rule 2 / panel 4) and **requires separate
  authorization**; this document does not authorize venue or tools for that gate — the
  separate strength pre-registration must.
- **Book-exit suite pin (n7):** `book_exits20.fen` is **absent from the repo tree** (verified
  2027-01-02 at both base and live main: no `book_exits20.fen` in any tree; only the
  generator `experiments/e4/e4b-prepared-not-executed/make_book_exits_local.py` exists). The
  separate strength pre-registration **MUST pin that file's source and SHA-256** before any
  strength measurement.
- **FRESH_HOLDOUT_PROTOCOL.md byte-identity rule cited and consciously DECLINED (R2):** its
  lines 23–24 allow allocation-only/documentation changes to reuse a result "only under the
  separately documented byte-identity rule". For OPT2 that rule is **not invoked**; the
  **strict full strength gate above is required** — no result reuse.

## 12. Claim separation, GO/NO-GO, exit codes, conditions tags (fixed pre-data)

| Claim | GO condition (all must hold) | Failure → |
|---|---|---|
| Identity (§8) | provenance/build gates pass; counts 7/52/59 asserted; zero info-string lines; all 236 requested rows compared with exact fingerprint match + deterministic repeats; classification subtotals reported | exit 1 (provenance/count) or exit 2 (info-string/fingerprint); later phases don't run |
| Allocation (§9) | identity GO; instrumented identity matches; **suite totals**: events AND gross bytes strictly lower on primary 7-position d5 | exit 3 (NO-GO) or exit 2 (identity) |
| Timing (§10) | identity+allocation GO; valid `kind=TIMING` window; A/A attempted once per depth in one valid `kind=AA` window with no invalidation; `T` recorded pre-data; nonempty eligible sets; at d7 **and** d8 all ratios ≤ `T_m(d)`; budgets/window respected | exit 4 NOT_EVALUATED (no valid window, invalidated A/A, empty eligible set, budget/expiry miss) or exit 3 NO-GO |
| Strength (§11) | separate pre-registered full match.py gate GO in an authorized exclusive window, with `book_exits20.fen` source+SHA-256 pinned (n7) | absent → overall merge NO-GO |

**Overall merge GO** = identity + allocation + timing + strength GO + independent exact-head
review (incl. harness code) + fresh CI + simplicity review + same-commit logging (§13).
**Exit codes (B1, uniform):** `0` all evaluated gates pass (GO candidate, not merge approval);
`1` suite/count/manifest/provenance/verification error; `2` info-string line or fingerprint
mismatch; `3` rule fail (NO-GO); `4` not evaluated. Automation must never read 4 as success.
**Conditions tags (B7, per METRICS.md schema):** identity and allocation (deterministic
fixed-depth) → `clean-local`; **all wall-clock timing → `noisy-local`** with window/load
evidence cited in `notes`; known/suspected contention → `contested` (lower bound only).

## 13. Stop / contested marking; logging; merge gates

- **Immediate stop** on any pinned-hash/manifest/binary/suite/harness mismatch, head change
  (R6), info-string line, fingerprint mismatch, window absent/mismatched/expired, load-rule
  failure, competing jobs in `ps`, binary SHA change, or budget/expiry miss.
- **Stop-trigger → exit-code mapping (n3, uniform with §12):** provenance/manifest/binary/
  suite/harness/hash mismatch or head change → **1**; info-string line or fingerprint
  mismatch → **2**; allocation-totals or calibrated-threshold breach → **3**; window
  absent/mismatched/expired, load-rule failure (pre- or post-check), competing jobs,
  invalidated A/A session, empty eligible timing set, budget/expiry miss → **4**
  (NOT_EVALUATED). Any data taken under known or suspected contention is marked `contested`
  and treated as lower bound only, never clean.
- **Logging (R7):** the final stable repo location of this pre-registration will be
  **`BASELINE_OPT2.md`** at repo root, **committed through independent review before any
  measurement**; `metrics.csv` `notes` cite its commit and file SHA-256. The evidence copy
  remains in `/Users/thibaut/ws/morue-rounds-20270102/` (v1, v2, v3, changes files, and both
  reviews). Results append-only to `experiments/metrics.csv` (protocol tags e.g.
  `opt2-identity-d5-d8-normalized-v2`, `opt2-alloc-d5-gross-v2`, `opt2-timing-d7-noisy-local-v2`;
  never overwrite; every merge appends panel rows in the same commit); EXPERIMENTS.md entry;
  corrections only via CORRECTIONS.md old→new + evidence; **negative results published**.
  v3's SHA-256 is recorded in `opt2-prereg-v3-changes.md` and logged per this section before
  any measurement.
- **Merge gates:** independent exact-head review of `d0b6364…` **and** of the harness code;
  **fresh CI** — `.github/workflows/rust.yml` runs on **GitHub `ubuntu-latest`** (external to
  the Mac-local harness; implies a PR/push exists) and must pass on the exact head (N3);
  strength gate (§11); simplicity review (Readme: "Simplicity is a merge criterion");
  head-change void clause (§2, R6); same-commit logging (§13) (n3 cross-reference fixed).

## 14. Defect reference: old harness → remediation (R1 corrected, n8 citation fixed)

Old harness (reference only, never executed): `/Users/thibaut/ws/morue-opt2/target/opt2/`
(`bench_ab.py`, `verify_opt2_split.py`, `mac_local_opt2_attack_timing.py`).

| Old fact (verified) | Remediation in v3 |
|---|---|
| 40 four-field FENs sent raw; engine rejected (`uci.rs:237`), board unchanged; driver ignored info strings → false "236/236 PASS" (C-78) | §7 six-field normalization + mandatory assert + abort on any info-string line |
| Vacuous PASS on empty suites; no exact counts | §7 exact nonempty asserts 7/52 + unique counts 7/52/59 |
| Suites/driver loaded from mutable worktree (`parents[2]`) | §2/§4 archived-base extraction, SHA-256-pinned |
| Unfiltered `extractall()`; no manifest check | §4 `filter="data"` + path/blob/**mode** manifest verification (R5) |
| Unpinned `uv run --with python-chess`; shared cache; inherited env | §6 stdlib-only, no uv/network, recorded env |
| Prebuilt reference binary `ddb9027f…` from `4546630…` (foreign tree) | §5 both binaries built fresh from pinned archives; SHA-256 re-verified per phase |
| Old `mac_local` window **did** bind branch+candidate_commit+reference_commit+both binary SHA-256s (`EXPECTED_WINDOW` **assignment lines 69–76, binding content 70–75** — n8) and **did** take an exclusive `flock` (lines 375/434) — v1's "branch name only / no flock" was **wrong** (R1). Actual gaps: pins **hardcoded in the script** (not master-issued per run); token **and** lock in world-writable `/tmp`; **no expiry**; **no harness binding**; single load sample; no `ps`/`uptime`; no after-check grace; ref-only non-short; fixed 1.02/1.02/1.10 | §10 master-issued per-run declarations bound to revs + uninstrumented binary SHAs + `harness_sha256`, with `issued_at`/`expires_at`, user-only location, `flock`, before/after re-checks, multi-sample load + `ps`/`uptime`, single baseline-relative after-check rule with pinned aggregation (B9); §10 same-session `max(base,cand)≥0.05s` non-short; A/A-calibrated thresholds (B6) |
| `instrument_main` header-prepend into the same mutated tree; brittle needle; regex-parsed stdout | §9 separate module in fresh copies, diff audit, structured stderr counters, snapshot-before-print (B4) |
| "best-of-5" misnomer (actually median); no `runs==5` assert; no per-row identity re-check in timing | §10 median-of-5, `runs==5` asserted, per-row identity re-check |
| `total_ratio` included short rows; non-short ref-only; no zero-division guard; undefined aggregation | §10 eligible non-short only, `max(base,cand)≥0.05s`, `base_median==0` exclusion, ratio-of-sums total, per-position ratio defined (B5) |
| Exit 0 for `NOT_EVALUATED_FOR_MERGE`; substring sniffing `"identity mismatch" in stdout` | §12 distinct exit codes 0/1/2/3/4; structured verdicts |
| No explicit perft phase | §5 named perft phase (kept deliberately, R9) |
| Old rows measured candidate `8c7598e…` vs reference `4546630…` (R3) | §3 states this outright; all claims re-measured against pinned base `4b41b4d…` |

---

## Appendix A — v3 read-only re-verification log (2027-01-02T10:34Z)

All checks read-only (`git rev-parse/cat-file/show/diff/numstat/ls-tree/merge-base`,
`shasum -a 256`, `awk`/`python3` stdlib over `git show` output, `grep/sed/ls` over evidence
files). No writes except this v3 file and the v3 changes file; no builds/tests/engine/
network/SSH/Pookie/sealed data/repo mutations. **NO_MEASUREMENT.**

Re-verified **exactly** at 10:34Z: base/candidate commits, trees, single parent, diff SHA-256
`fa72f6e8…f279d`, numstat 34/13 + 33/1; `origin/main`=`27bb47d…`, local `main`=`fdde0c3…`,
HEAD=`940e5a6…`; live-main vs base numstat +6/+7/+2 docs-only, `tools/` identical; suite
SHA-256s `6193338d…`, `5aae4e0f…`, `13f729e1…`, `224dbf21…`, `07aef3c2…`; 52 rows = 40×4+12×6;
bench 7 unique; combined 59 unique, overlap 0. Previously verified and unchanged: `norm_fen`
at `search_eval.py:133–137`; `src/uci.rs` info-string emitters 106/222/230/237/244/248/254/
265/274 and `take(6)` at :235; `bestmove 0000` at :442–446; TT cleared only on `ucinewgame`
(`uci.rs:72–74`, `search.rs:84–85`); mate early-break `search.rs:124–128`; `tools/fastgate.sh`
mode 100755; no `.gitattributes`/symlinks at base; metrics.csv lines 258–260 provenance
(`8c7598e…`/`4546630…`); `match.py` CLI flags; METRICS.md panel-4 row and conditions
vocabulary; FRESH_HOLDOUT_PROTOCOL.md lines 23–24; python3 3.14.8; `cargo`/`rustc`/
`cargo-clippy`/`clippy-driver` present in `~/.cargo/bin` (presence only — not executed).

New in v3, verified 10:34Z: old `mac_local` `EXPECTED_WINDOW` **assignment spans lines 69–76
with binding content at lines 70–75** (n8; `sed -n '69,76p'`); **`book_exits20.fen` absent
from both base and live-main trees** (n7; `git ls-tree -r --name-only` matches only
`experiments/e4/e4b-prepared-not-executed/make_book_exits_local.py` and `games/*.pgn`).

Preservation re-verified 10:34Z (all unchanged): v1 draft `b250e52915bccde97527ebb59fa2035ef789eb79fcfa59eb347a754dda9e67fc`;
v1 review `946bd2762f7847ac48d5e19ac796c0d625492705c596b8349906170b5c1e3837`; v2
`069b60fad28f4a885d4504132c06b4eaf2296832fa568bafd587803f039f77ec`; v2-changes
`5beacc4c2332c9c451310e8112214e1f57e258563ffbbc5fed5a78ed5c98b6a0`; v2 review
`a6f40c6cb4162aee3d16ef78b1faa2ef14612c546f80f28d1c5635ff8bf87eeb`.

**End of pre-registration v3 (final pre-data). NO_MEASUREMENT — no data exists; §12
conditions are fixed as of this writing.**
