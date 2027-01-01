# PRE-REGISTRATION — paired-SE calibration for the sealed panel (morue HL paper)

Status: pre-registered BEFORE any real run. Development and testing used
synthetic fixtures only: no real engine has been executed, no public-dev scan
has been run, and no sealed/holdout data has been read. Nothing is committed
and no PR is opened until master review.

Tool: `tools/paired_se_calibrate.py` (stdlib only) + `tests/test_paired_se_calibrate.py`.
Output: one versioned aggregate JSON provenance record (`schema_version` 3) on stdout.

## Master rule (fixed now)

**SE_used = max(existing model pin, max exact-candidate paired SE).**

- The existing model pin is a floor: **no pin relaxation**. Calibration can only
  keep the pin or raise the SE; the pin may never be lowered, widened, or
  replaced because a candidate looks better on dev.
- **No sealed data**: calibration uses the public dev TSV only. The sealed panel
  is not read, scored, or touched by this tool; the real run happens only after
  master review grants the public-dev CPU token.
- The candidate set (exact source commits + binaries) is fixed by the master
  before any run and recorded in the provenance record; this tool does not
  choose candidates or weights.

## FINAL consolidated SE rule (master correction; supersedes the earlier 1.05 margin)

- **Margin**: flat **1.25** empirical SD inflation (heavy-tail bootstrap reached
  1.2005). It is an empirical margin, **not** a claimed universal 95% UCB.
- **SD0** = `0.5*sqrt(dev_total_n)`, computed at full double precision from the
  exact dev row count — **never hard-coded, never rounded down**. Production dev
  n = 46,553 gives **107.88072116926175**. The measured-SD threshold
  `SD0/1.25` = **86.3045769354…** is likewise computed, not hard-coded.
- **Per MAE bucket** (full + 7 canonical buckets), the calibration JSON records
  exact `dev_n`, `n_prop = dev_n*11694/46553` (dev proportions; full bucket has
  `n_prop = 11694` exactly), `exact_asserted = SD0/sqrt(n_prop)`, the
  master-supplied `legacy_reference` (full .9976134511; equal 1.09; 100-500 2.89;
  >=500 4.71; >=20pc 1.70; 10-19 1.58; endgame 1.98; decisive300 3.27),
  `asserted = max(exact_asserted, legacy_reference)`, the max paired sample SD
  across exact candidates, and `SD_star = max(SD0, 1.25*maxSD)`.
- **Runtime**: `final_SE = max(asserted, SD_star/sqrt(actual sealed bucket n))`,
  with asserts `final >= asserted` and `final >= SD0/sqrt(actual n)`.
- **Sign** (|label| >= 100): paired correctness difference `d_i = A_i - B_i` in
  {-1,0,+1} (A = main correct, B = candidate correct); the paired SD is the
  **sample SD of d** (not of an individual indicator). `SD0_SIGN = 0.5`
  (worst case); `n_prop_sign = dev_sign_n*11694/46553` **unrounded** for the
  `0.5/sqrt(n_prop_sign)` term; only the legacy p=.76 reference uses
  `floor(n_prop_sign)`: `legacy = sqrt(.76*.24/floor(n_prop_sign))`
  (production dev sign_n = 7,632 → .0097544180). `asserted = max(legacy,
  0.5/sqrt(n_prop_sign))`; `SD_star_sign = max(0.5, 1.25*max paired SD)`;
  `final = max(asserted, SD_star_sign/sqrt(actual sign_n))`; both floor asserts.
- **Rho**: `SE_RHO = 1/sqrt(11694)` exactly (guard-only yardstick; `1/sqrt(N)`
  for a fresh target N). No rigorous paired estimator for Spearman differences
  is implemented or claimed — none is invented.
- **A7.4**: if the full pin rises (`SD_star_full > SD0`), fresh sample sizing
  scales **×(SD_star_full/SD0)²**, MDE scales linearly ×ratio, and power is
  **RECOMPUTED (not scaled)**; for a fresh target N, bucket n = `dev_n*N/46553`
  and `SE_RHO = 1/sqrt(N)`. Master reference points at ratio 1.25: power ~.141
  single / ~.0395 Holm-1.

## Integrity / worksheet rules

- Before runtime floor assertions, `exact_asserted` and `SD_star` must be
  **recomputed from the raw JSON fields** (`dev_n`, `max_paired_sd`,
  full-precision constants) and **cross-checked against the stored values** —
  assertions on stored values alone are tautological. The calibration tool runs
  the same cross-check on its own output before emitting (any mismatch aborts).
- The decision worksheet must show **asserted / calibrated / final SE and
  sensitivity** together with **calibration SHA/provenance**; a **pending or
  missing calibration JSON hard-aborts** any sealed-panel decision. Exact values
  are read from the JSON at full precision — no hardcoded rounded constants.

## Provenance record contents (versioned, aggregate-only)

Public dev SHA-256 + exact row count; exact dev bucket counts and sign count;
main reference and every exact candidate **source commit + binary SHA-256**;
**scorer SHA-256**; **candidate-set hash** (definition pinned in the JSON);
per-metric max paired sample SD for full + all seven buckets; per-candidate
per-bucket n / mean_d / sample SD / SE at dev n / SE scaled to target n. **No
per-position scores, FENs, labels, or d_i rows are emitted**; error messages
carry counts, paths, and row indices only; all floats at full double precision.

## Assumptions flagged for master confirmation

- Canonical buckets match `tools/static_mae.py`: equal = |label| < 100,
  100-500 = 100 <= |label| < 500, >=500, piece-count buckets >=20 / 10-19 / <10
  (alpha chars in the FEN placement field); plus the additive |label| >= 300
  bucket (overlaps the label partition; master name "decisive300").
- TSV: headerless two-column `<FEN>\t<cp>` (repo canonical format).
- Engine contract: `<engine> --eval`, FENs on stdin, one numeric cp per line on
  stdout in order; nonzero returncode, count mismatch, non-numeric line
  (including `ERROR`), or timeout aborts the run (paired calibration drops
  nothing, unlike `static_mae.py` which tolerates `ERROR`).
- Sign correctness rule: `(score > 0) == (label > 0)`, on |label| >= 100 rows only.
- Source commits are master-supplied and recorded as given; the tool computes
  binary SHA-256s but does not verify commit↔binary binding.

## Production wrapper (fail-closed) — tools/run_calibration_production.py

Added at master request; synthetic-tested only (fake git/cargo/rustc/engines —
no real cargo, engines, data, or sealed files).

- Exact refs (fixed in production mode; label -> commit): main
  `4546630650250e623580f37bdec180ea28e5d9f0` (reference), e2c
  `343f87ebde6788e593223e70b0df5280122b244e`, e6b2
  `ef6efc91d086c74340bffab02767f74f225480f4`, T2
  `df106eed935491bcf228f34ca52c57816257827a`, combo
  `71b313754bc4ce521f82a354843a5450a76e93e2`.
- Per ref: all commits verified up front, then FRESH disposable detached
  worktree, HEAD + clean-source verified, tracked-source SHA recorded, then
  `cargo generate-lockfile --offline` (the pinned refs carry no tracked
  Cargo.lock and ignore it via .gitignore; no tracked-source changes — the
  generated Cargo.lock may be ignored (empty status) or untracked
  (`?? Cargo.lock`)).  ALL generated lockfiles are
  preflighted byte-identical BEFORE any build (mismatch aborts pre-build);
  the generated lockfile SHA is recorded separately from the tracked-source
  SHA.  Then sequential `cargo build --release --locked -j1` into fresh clean
  target dirs; rustc/cargo versions, build-command SHA, build-log SHA and
  binary SHA-256 recorded.
- Input gate: production public dev ONLY at the master-approved path
  (`~/data/sample_dev.tsv`) with SHA-256
  `beeb97c70cfb9da93073ed682572edd2855889b7bd12089f3c6b9e3af2108fc6` and
  n = 46,553; sealed/holdout paths refused in every mode for the dev TSV AND
  for `--out-calibration-json`, `--out-provenance-json` and `--work-root`;
  ALL production overrides refused; `--synthetic` must be explicit and
  accepts only temp fixtures.
- Toolchain provenance: git/cargo/rustc resolved on PATH (`shutil.which`;
  the production invocation sets PATH to include `~/.cargo/bin`), recorded
  as absolute resolved path + binary file SHA-256 + the PATH used;
  resolution failure aborts (fail closed). Rustup proxy hardlinks are
  recorded honestly (proxy flag + best-effort actual toolchain path/SHA via
  `rustup which`) with the proxy-vs-toolchain SHA limitation noted.
- Transactional outputs: both JSONs are staged as temp files and atomically
  renamed as ONE transaction; any failure removes every file the run
  created, so only complete success leaves the bound pair (injected
  second-write / second-rename failure tests); no-overwrite preserved.
- Core tool invoked with DEFAULTS ONLY (no margin/SD0/legacy/target
  overrides), `--jobs` 1 or 2, exit 0 required, output JSON hashed and
  binding-cross-checked (dev SHA/count, commits, binary SHA-256s, scorer
  SHA, default constants).
- Wrapper provenance JSON emitted ONLY on complete success, binding label ->
  commit -> binary SHA -> calibration JSON SHA -> tool/build/input hashes;
  existing outputs refused; any failure emits no calibration JSON (exit 2,
  clean message, no traceback).

Amendments to this pre-registration are logged transparently (repo rule,
METRICS.md rule 1).
