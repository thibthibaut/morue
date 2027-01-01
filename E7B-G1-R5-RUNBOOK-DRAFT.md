# PR #24 G1+R5 one-shot runbook / CPU-token DRAFT

> **DRAFT ONLY — NOT ACTIVE — DO NOT EXECUTE WITHOUT ONE EXPLICIT MASTER CPU TOKEN.**
> Spec-base reviewed head: `f4fda23df9bef2d6db0f1f449dc5fdbdfa126de6`.
> `FINAL_PR_HEAD=FINAL_PR_HEAD_PLACEHOLDER` — master inserts the normal fast-forward
> tooling head after commit; candidate/reference/suite/driver/R5 pins are unchanged.
> The optional driver-docstring nit is intentionally **unchanged**; master accepts it as
> non-blocking because the authoritative `E7b-LOG.md` is pinned below. This is a review
> draft pinned by the `FINAL_PR_HEAD` placeholder. No build, engine, real-data scan,
> G1/R5, or pookie/SSH was performed for this tooling revision; only its source-tooling
> commit/push is authorized.

## 1. Fixed identities (abort on any mismatch)

| Role | Exact commit/path | SHA-256 / git identity |
|---|---|---|
| Spec-base PR/tooling head | `f4fda23df9bef2d6db0f1f449dc5fdbdfa126de6` | candidate `src/` blobs identical to code head |
| Final PR/tooling head | `FINAL_PR_HEAD_PLACEHOLDER` | master inserts after the normal fast-forward tooling commit |
| Reference source | `4546630650250e623580f37bdec180ea28e5d9f0` | `src/` tree `b00c5de2f17e448c9149f57be5cd96aa9cb6ed5f`; `src/eval.rs` `5719a40cb18f9e2c1b29ef5f24a9e7de710327ff`; `src/main.rs` `8dc99fa603b869d32ca2f3424e062f6d5f8842aa` |
| Candidate code source | `86dddd80d45e29af738fdcd272ab8992f25df186` | `src/` tree `2f7e8048d2c701b07778b853d772c28ba512e1fc`; `src/eval.rs` `3d31d129ba98ebe01b277e8a642be83b8b341967`; `src/main.rs` `1128b155db0b3811bf9d4289217e85be0f43519a` |
| Reference tracked-source SHA | computed BEFORE lock generation | `381394c9fe498e0b6a6dcbfcfbc10322751833aab45076580f2c031fea7b8c68` (59 files) |
| Candidate tracked-source SHA | computed BEFORE lock generation | `5778e83f36cfe18791e24f6a3e9d973201189f6799e77add4ad1f2d43ca85dbb` (93 files) |
| Authoritative log | `E7b-LOG.md` @ reviewed head | content SHA-256 `5ce1ae712516e639684227b3e9c3b05d1143f9d6ba6ddb93cbc1557d8c1f9d43` |
| G1 driver | `experiments/e7b/g1_run_d6.py` @ reviewed head | content SHA-256 `dd2362ff16b0366934cf13b7ba174cc04211cd00e98fbcc5c26c726982535d91` |
| G1 comparator | `experiments/e7b/g1_compare_d6.py` | content SHA-256 `14849d2b04680ffc3a335c39215ea3e71a6d70bebd0858bd752781164d256289` |
| Comparator synthetic tests | `experiments/e7b/test_g1_compare_d6.py` | content SHA-256 `a0bfa17121aea60d5a5e63d7319c54fb814afd08f8f05e33c74f2d2219aad5bc` |
| Suite generator (provenance only) | `experiments/e7b/make_g1_public_suite.py` @ reviewed head | content SHA-256 `411ab19aa645009ebad75663a720ea779feba3d0d080992486ce9828a7117a68` |
| G1 suite | `experiments/e7b/g1_public_suite.fens` | **396 rows / 198 pairs**, SHA-256 `09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3` |
| Removed terminal rows (audit only) | `experiments/e7b/g1_suite_terminal_rows.fens` | 8 rows / 4 pairs, SHA-256 `57eb2f568509ae934e224f3438f0699e2f8f6c282e6c3993a6a7520100e2402e` |
| R5 scorer, signed-off source | `/Users/thibaut/ws/morue-master/tools/static_mae_precise.py` | SHA-256 `a27aa409761464582d4ac7c84e27d973138ae910783216a92165ae26c0bff700` |
| R5 scorer, required pookie copy | `~/static_mae_precise.py` | must be byte-identical to the signed-off source / same SHA-256 |
| R5 public dev, pookie | `~/data/sample_dev.tsv` | **46,553 rows**, SHA-256 `beeb97c70cfb9da93073ed682572edd2855889b7bd12089f3c6b9e3af2108fc6` |

The tracked-source SHA uses the master wrapper definition exactly: SHA-256 of the
path-sorted concatenation of `<relpath> <file-sha256>\n` for every clean-worktree file
before lock generation, excluding `.git` and every directory whose name starts with
`target`; generated `Cargo.lock` is hashed separately. The two expected values above
were computed read-only from git objects and independently reproduced from `git archive`;
the fresh-worktree preflight MUST recompute and match them. Neither pin contains a tracked
`Cargo.lock` or symlink. Historical reference binary
`/Users/thibaut/ws/morue-main-ref/moruesec` SHA-256
`ddb9027fc73b8d7ddbd6f164ac690620452fa44687acbedc3456223956e89f1c` is **not an input**:
do not mix it with the fresh candidate build or silently retarget reference source.

## 2. Host, exclusion, and budget gates

- **Host:** pookie only, `tibo@192.168.1.122` (Debian 12, 4c/8t), repo `~/ws/morue`,
  Python `~/venv/bin/python`, Cargo `~/.cargo/bin/cargo`. No local-Mac engine run.
- **Exclusive window:** master confirms no other agent/job for the entire token. At every
  checkpoint record `cat /proc/loadavg` and process output in `$RUN/host-gates.log`.
  **Proposed strict default pending master approval:** 1-minute load `<1.0` (stricter than
  the historical `<1.5` clean gate). No `moruesec`, `cargo`, `rustc`, `match.py`,
  `fastgate`, `ab_match`, `static_mae`, `g1_run_d6`, heldout/fresh-sampling process may be
  present except the explicitly running token command; check before and after every build,
  G1 arm, and R5. Any violation after START invalidates the run; no retry.
- **Concurrency:** one token only; worktrees/lock generation/builds/G1 arms sequential;
  build `-j1`; R5 exactly `--jobs 2` (at most two scorer shards; `--jobs 1` only if master
  amends the token before START). No parallel gate farm.
- **Budget:** fast/static R5 wall-clock **<=15 min** (master fast-loop cap). Proposed for
  master approval before START: preflight+builds **<=15 min**, fixed-depth G1 **<=30 min**,
  total token **<=60 min**. G1 is fixed-depth evidence only; **no movetime/@200ms/match.py
  slow loop is authorized**. Budget numbers not supplied by E7b-LOG are proposals, not
  claimed reviewer facts.
- **Scope:** only the commands below. NO reruns, variants, gene changes, G2, sealed data,
  fresh-holdout sampling/scan, or push. A7's small panel excludes E7b; nothing here claims
  A7 governs G2. Any failure after `$RUN/STARTED` consumes the token and preserves logs.

## 3. Exact one-shot procedure (future, only after token START)

Set exactly:

```sh
RUN="$HOME/ws/pr24-g1r5-f4fda23"
REPO="$HOME/ws/morue"
PY="$HOME/venv/bin/python"
CARGO="$HOME/.cargo/bin/cargo"
REF=4546630650250e623580f37bdec180ea28e5d9f0
CAND=86dddd80d45e29af738fdcd272ab8992f25df186
FINAL_PR_HEAD=FINAL_PR_HEAD_PLACEHOLDER
TOOLING="$FINAL_PR_HEAD"
```

Before START, master stages both commits and the reviewed tooling commit in `$REPO`,
verifies every fixed identity above, approves the comparator/budget/load fields in §5,
and confirms `$RUN` does not exist. At START, create `$RUN` once and write `$RUN/STARTED`
with token ID, UTC time, host/load/process evidence, and every pin. **`test ! -e "$RUN"` is
mandatory before creation; an existing path aborts rather than being deleted or reused.**

### A. Fresh detached preflight and disposable locks (sequential; no build yet)

```sh
git -C "$REPO" worktree add --detach "$RUN/wt-reference" "$REF"
git -C "$REPO" worktree add --detach "$RUN/wt-candidate" "$CAND"
```

For each worktree, in reference then candidate order: verify exact HEAD and clean status;
recompute/match tracked-source SHA and the `src/` blobs in §1; record Cargo/rustc version
strings, active toolchain, resolved tool binaries and their SHA-256 in `$RUN/toolchain.log`;
then run, sequentially:

```sh
(cd "$RUN/wt-reference" && "$CARGO" generate-lockfile --offline) >"$RUN/genlock-reference.log" 2>&1
(cd "$RUN/wt-candidate" && "$CARGO" generate-lockfile --offline) >"$RUN/genlock-candidate.log" 2>&1
```

After each generation, `Cargo.lock` must exist and remain untracked; `git status --porcelain`
must be empty or exactly `?? Cargo.lock` (the repo ignores it), with every other status line
fatal. Record each lock/log SHA in `$RUN/preflight.json`. **Before any build, compare the two
lockfiles byte-for-byte; mismatch aborts.** Record their shared SHA-256.

### B. Fresh sequential release builds

```sh
(cd "$RUN/wt-reference" && "$CARGO" build --release --locked -j1 --target-dir "$RUN/target-reference") >"$RUN/build-reference.log" 2>&1
(cd "$RUN/wt-candidate" && "$CARGO" build --release --locked -j1 --target-dir "$RUN/target-candidate") >"$RUN/build-candidate.log" 2>&1
```

Target dirs must be fresh. Record exact argv, command SHA-256 (SHA-256 of default-separator
JSON argv), build-log SHA-256, return code, and binary SHA-256 for:
`$RUN/target-reference/release/moruesec` and `$RUN/target-candidate/release/moruesec`.
Any failure stops the token; no rebuild.

Stage reviewed tooling directly from `$TOOLING` into `$RUN/g1_run_d6.py`,
`$RUN/g1_public_suite.fens`, and `$RUN/g1_compare_d6.py`; re-verify SHA-256
`dd2362ff…`, `09192fc2…`, and `14849d2b…` respectively. The comparator's
source-relative path is `experiments/e7b/g1_compare_d6.py`.

### C. G1 d6, candidate then reference, one arm at a time

```sh
"$PY" "$RUN/g1_run_d6.py" --engine "$RUN/target-candidate/release/moruesec" \
  --suite "$RUN/g1_public_suite.fens" --depth 6 --out "$RUN/g1_candidate_d6.tsv" \
  >"$RUN/g1_candidate_d6.stdout.log" 2>"$RUN/g1_candidate_d6.stderr.log"
"$PY" "$RUN/g1_run_d6.py" --engine "$RUN/target-reference/release/moruesec" \
  --suite "$RUN/g1_public_suite.fens" --depth 6 --out "$RUN/g1_reference_d6.tsv" \
  >"$RUN/g1_reference_d6.stdout.log" 2>"$RUN/g1_reference_d6.stderr.log"
```

Both commands must exit 0. Each TSV's **final line** must be exactly the appropriate
`# G1-D6-COMPLETE rows=396 suite_sha256=09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3 engine_sha256=<that fresh binary's SHA> depth=6`
with 396 data rows and nothing after the sentinel. Missing/mismatched sentinel, `info
string`, depth 0, `bestmove 0000`, malformed row, crash, or timeout invalidates the arm.

Run the pinned stdlib comparator (`experiments/e7b/g1_compare_d6.py`, content SHA-256
`14849d2b04680ffc3a335c39215ea3e71a6d70bebd0858bd752781164d256289`) with this exact
full argv (every argument is required):

```sh
"$PY" "$RUN/g1_compare_d6.py" \
  --candidate-log "$RUN/g1_candidate_d6.tsv" \
  --reference-log "$RUN/g1_reference_d6.tsv" \
  --suite "$RUN/g1_public_suite.fens" \
  --expect-suite-sha256 09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3 \
  --candidate-engine "$RUN/target-candidate/release/moruesec" \
  --reference-engine "$RUN/target-reference/release/moruesec" \
  --depth 6 \
  --flip-threshold-cp 300 \
  --delta-count-threshold-cp 50 \
  --mean-signed-bar-cp 5 \
  --nps-bar-pct 3 \
  --nps-mode flag \
  --out "$RUN/g1_metrics.log"
```

The selected `flag` mode and ratio-of-sums primary nps are the recorded PRE-START
amendment in `E7b-LOG.md`; per-row min/mean/max and cp-cp-only nps are secondary.
Mate preservation requires identical kind+score+bestmove. Every other bar is unchanged:
inclusive `|ref|>=300` zero flips, `|mean signed|<=5cp`, and report-only mean absolute,
`|delta|>50`, below-threshold bestmove, and mate-depth differences. Exit 0 = PASS,
1 = GATE_FAIL (metrics written), 2 = usage, 3 = INPUT_INVALID (no out created/modified).
Output is deterministic, aggregate-only, and binds self/argv/log/suite/engine SHAs.

### D. Exactly one R5 scorer invocation / one raw aggregate log

Using the fresh candidate binary SHA `$CAND_BIN_SHA` recorded in B, append the scorer's
unchanged stdout after aggregate-only provenance; this block contains **one** scorer call:

```sh
{
  printf 'label=e7b-t1-occupied-r5\nsource_commit=%s\nbinary_sha256=%s\nscorer=static_mae_precise.py\nscorer_sha256=a27aa409761464582d4ac7c84e27d973138ae910783216a92165ae26c0bff700\nlauncher_commit=%s\ndev_sha256=beeb97c70cfb9da93073ed682572edd2855889b7bd12089f3c6b9e3af2108fc6\ndev_rows=46553\njobs=2\n' "$CAND" "$CAND_BIN_SHA" "$TOOLING"
  "$PY" "$HOME/static_mae_precise.py" --engine "$RUN/target-candidate/release/moruesec" \
    --tsv "$HOME/data/sample_dev.tsv" --jobs 2
} >"$RUN/r5_candidate_aggregate.log" 2>"$RUN/r5_candidate_aggregate.stderr.log"
```

Require exit 0; `46553/46553`; numeric full MAE, equal, 100–500, >=500, additive
`|label|>=300`, >=20pc, 10–19pc, <10pc, rho, and sign aggregates; and piece-count n
16,114 / 18,595 / 11,844 respectively. **NO reference R5, second candidate R5, per-position
scores, worst-position list, or rerun.** Record aggregate-log and stderr-log SHA-256.

## 4. Exact artifact manifest

All paths are under `$RUN` (`$HOME/ws/pr24-g1r5-f4fda23`):

- `STARTED`, `host-gates.log`, `toolchain.log`, `preflight.json`;
- `wt-reference/`, `wt-candidate/`, including each disposable `Cargo.lock`;
- `genlock-reference.log`, `genlock-candidate.log`, `build-reference.log`, `build-candidate.log`;
- `target-reference/release/moruesec`, `target-candidate/release/moruesec`;
- `g1_run_d6.py`, `g1_compare_d6.py`, `g1_public_suite.fens`;
- `g1_candidate_d6.tsv`, `g1_reference_d6.tsv` and their `.stdout.log`/`.stderr.log` sidecars;
- `g1_metrics.log`;
- `r5_candidate_aggregate.log`, `r5_candidate_aggregate.stderr.log`;
- `final-provenance.json` and `artifact-sha256.txt`, written **only after every gate passes**,
  binding token → commits → toolchain/source/lock/build/binary → suite/driver/scorer/dev →
  G1 sentinels/metrics → R5 aggregate log. Failure leaves no success manifest.

## 5. Master token template (fill bracketed fields before START)

```text
TOKEN_ID=PR24-G1R5-F4FDA23-01
STATUS=DRAFT_NOT_ACTIVE__MASTER_SIGNATURE_REQUIRED
HOST=tibo@192.168.1.122__EXCLUSIVE_WINDOW_CONFIRMED_AT=<UTC>
REPO=~/ws/morue
RUN_ROOT=~/ws/pr24-g1r5-f4fda23__MUST_NOT_EXIST
REVIEWED_HEAD=f4fda23df9bef2d6db0f1f449dc5fdbdfa126de6
FINAL_PR_HEAD=FINAL_PR_HEAD_PLACEHOLDER
REFERENCE_COMMIT=4546630650250e623580f37bdec180ea28e5d9f0
REFERENCE_SRC_TREE=b00c5de2f17e448c9149f57be5cd96aa9cb6ed5f
REFERENCE_EVAL_BLOB=5719a40cb18f9e2c1b29ef5f24a9e7de710327ff
REFERENCE_MAIN_BLOB=8dc99fa603b869d32ca2f3424e062f6d5f8842aa
REFERENCE_TRACKED_SOURCE_SHA256=381394c9fe498e0b6a6dcbfcfbc10322751833aab45076580f2c031fea7b8c68
CANDIDATE_CODE_COMMIT=86dddd80d45e29af738fdcd272ab8992f25df186
CANDIDATE_SRC_TREE=2f7e8048d2c701b07778b853d772c28ba512e1fc
CANDIDATE_TRACKED_SOURCE_SHA256=5778e83f36cfe18791e24f6a3e9d973201189f6799e77add4ad1f2d43ca85dbb
CANDIDATE_EVAL_BLOB=3d31d129ba98ebe01b277e8a642be83b8b341967
CANDIDATE_MAIN_BLOB=1128b155db0b3811bf9d4289217e85be0f43519a
AUTHORITATIVE_LOG_SHA256=5ce1ae712516e639684227b3e9c3b05d1143f9d6ba6ddb93cbc1557d8c1f9d43
G1_DRIVER_SHA256=dd2362ff16b0366934cf13b7ba174cc04211cd00e98fbcc5c26c726982535d91
G1_GENERATOR_SHA256=411ab19aa645009ebad75663a720ea779feba3d0d080992486ce9828a7117a68
G1_SUITE_ROWS=396
G1_SUITE_SHA256=09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3
G1_TERMINAL_ROWS_SHA256=57eb2f568509ae934e224f3438f0699e2f8f6c282e6c3993a6a7520100e2402e
R5_SCORER_PATH=~/static_mae_precise.py
R5_SCORER_SHA256=a27aa409761464582d4ac7c84e27d973138ae910783216a92165ae26c0bff700
R5_DEV_PATH=~/data/sample_dev.tsv
R5_DEV_ROWS=46553
R5_DEV_SHA256=beeb97c70cfb9da93073ed682572edd2855889b7bd12089f3c6b9e3af2108fc6
BUILD_JOBS=1
R5_JOBS=2
FAST_R5_BUDGET_SEC=900
PREFLIGHT_BUILD_BUDGET_SEC=[MASTER_APPROVE_PROPOSED_900]
SLOW_G1_BUDGET_SEC=[MASTER_APPROVE_PROPOSED_1800]
TOTAL_TOKEN_BUDGET_SEC=[MASTER_APPROVE_PROPOSED_3600]
LOAD_1MIN_MAX=[MASTER_APPROVE_PROPOSED_1.0]__NO_OTHER_JOBS
G1_COMPARATOR_PATH=experiments/e7b/g1_compare_d6.py
G1_COMPARATOR_SHA256=14849d2b04680ffc3a335c39215ea3e71a6d70bebd0858bd752781164d256289
G1_COMPARATOR_TEST_SHA256=a0bfa17121aea60d5a5e63d7319c54fb814afd08f8f05e33c74f2d2219aad5bc
G1_COMPARATOR_EXACT_ARGV="$PY $RUN/g1_compare_d6.py --candidate-log $RUN/g1_candidate_d6.tsv --reference-log $RUN/g1_reference_d6.tsv --suite $RUN/g1_public_suite.fens --expect-suite-sha256 09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3 --candidate-engine $RUN/target-candidate/release/moruesec --reference-engine $RUN/target-reference/release/moruesec --depth 6 --flip-threshold-cp 300 --delta-count-threshold-cp 50 --mean-signed-bar-cp 5 --nps-bar-pct 3 --nps-mode flag --out $RUN/g1_metrics.log"
RUNBOOK_PATH=/Users/thibaut/ws/morue-e7b-t1/E7B-G1-R5-RUNBOOK-DRAFT.md
RUNBOOK_SHA256=[MASTER_INSERTS_SHA_FROM_ACCOMPANYING_REVIEW_MESSAGE]
CARGO_VERSION_SHA256=[RUNTIME_RECORD]
RUSTC_VERSION_SHA256=[RUNTIME_RECORD]
REFERENCE_GENERATED_LOCK_SHA256=[RUNTIME_RECORD]
CANDIDATE_GENERATED_LOCK_SHA256=[RUNTIME_RECORD]
SHARED_LOCK_SHA256=[RUNTIME_PREBUILD_BYTE_IDENTITY_CHECK]
REFERENCE_BINARY_SHA256=[RUNTIME_RECORD]
CANDIDATE_BINARY_SHA256=[RUNTIME_RECORD]
G1_REFERENCE_LOG_SHA256=[RUNTIME_RECORD]
G1_CANDIDATE_LOG_SHA256=[RUNTIME_RECORD]
G1_METRICS_LOG_SHA256=[RUNTIME_RECORD]
R5_AGGREGATE_LOG_SHA256=[RUNTIME_RECORD]
R5_STDERR_LOG_SHA256=[RUNTIME_RECORD]
FINAL_PROVENANCE_SHA256=[SUCCESS_ONLY_RUNTIME_RECORD]
RUNTIME_RECORD_REQUIRED="cargo/rustc versions+tool binaries+SHAs; both tracked-source SHAs; both genlock commands/logs/lock SHAs+byte-identity; both build argv/log SHAs+binary SHAs; both G1 log SHAs+sentinel engine SHAs; comparator+metrics SHAs; R5 aggregate/stderr SHAs; final manifest SHA"
PROHIBITED="reruns__variants__G2__sealed__fresh_scan__movetime__match.py__push"
```
