# Fresh holdout protocol — pre-registered for the morue HL paper

## Status and purpose

This document fixes the **entire sampling and sealing rule before any engine
evaluation of the resulting panel**.  The implementer has only used synthetic
fixtures; no real dataset scan, morue build/run, match, or static screen is part
of this change.

The output is one sealed confirmation panel, not a tuning set.  There is **no
train/dev split** and no second sample from this output.  Every row in
`~/data/fresh_holdout_232k.tsv` is reserved for one future pre-registered
confirmation panel.

**The candidate set (exact source commits/binaries, genes, weights, and decision
rules) must be fixed and recorded before any engine evaluation on this file.**
After the first aggregate result is revealed, no new variant may be tried on the
same panel.  In particular, **no gene shopping** is allowed: do not select a
gene, weight, branch, or checkpoint because it looks better on this holdout,
do not repeatedly resample until a preferred result appears, and do not inspect
per-position errors to choose a follow-up variant.  An eval-changing follow-up
requires a new, independently pre-registered fresh holdout drawn from previously
unused data before implementation/tuning.  Allocation-only or documentation
changes may reuse a result only under the separately documented byte-identity
rule.

## Fixed inputs and access boundaries

| Item | Fixed value |
|---|---|
| Source | pookie `~/data/lichess_db_eval.jsonl.zst` |
| Source schema | nested lichess eval JSONL: `{"fen": ..., "evals": [{"depth": ..., "pvs": [{"cp"|"mate": ..., "line": ...}], "knodes": ...}]}` |
| Decompression | `zstd -dc <source>`; no shell and no materialized decompressed dataset |
| Public exclusions | pookie `~/data/panel_exclusions.fen` |
| Public exclusion audit | Expected normalized key count and SHA-256 are explicit master-supplied arguments from the approved v3 manifest; no stale audit values are embedded |
| Old sealed exclusions | every normalized first-column FEN key in `~/data/sample_heldout.tsv` |
| Seed | `20270101` |
| Requested sample | exactly `232000` rows |
| Output | `~/data/fresh_holdout_232k.tsv` |

Expected audit values are never hardcoded.  When the resolved destination set
is production-keyed (defined below), the master must supply both
`--exclusions-sha256` and `--exclusions-count` from the approved v3 manifest.
The file is hashed and its normalized unique-key count is checked before
sampling; a mismatch or missing expected value aborts the run.  No superseded
audit SHA/count is hardcoded.  Custom synthetic outputs may omit these arguments
or supply them for verification, and the actual aggregate hash/count is recorded
in metadata.  The old sealed file is read only by the master-run sampler, only
to construct its key set.  Its rows, labels, and overlapping keys are never
printed or copied into logs/metadata.  The implementer must not open that file
while developing or testing this tool.

For synthetic tests, `--input` accepts plain JSONL (auto-detected by a
non-`.zst` suffix, or explicitly with `--input-format plain`), and `--output`
redirects the TSV.  Tests also pass temporary `--exclusions` and `--old-heldout`
paths (or explicitly empty values) so they never touch real data.  `--n` is a
test-only convenience for tiny fixtures; the production invocation must retain
the default `232000` and the fixed seed.

## Label and position rules

For each nonblank JSONL source row:

1. Read the nested `evals` array.  The label PV is the **primary/first** PV
   (`pvs[0]`); secondary PVs are not alternative labels to shop through.
2. Filter **each eval entry independently before selecting a label**: require
   `depth >= 30`, nonempty `pvs`, a primary PV with an integer `cp` key, and
   `abs(cp) <= 2000`.  Entries failing any of these checks are skipped.
3. Choose the deepest qualifying entry; ties retain the first source entry.
   Therefore a deeper invalid, mate-only, or out-of-range entry falls back to a
   shallower qualifying cp rather than dropping the position.  A valid cp is
   accepted even when a `mate` key coexists on the same PV, matching canonical
   `hl_measure.py`; a mate-only PV fails the cp-present filter.  A row with no
   qualifying entry is rejected.  The boundaries `cp=2000` and `cp=-2000` are
   accepted.
4. Normalize the source FEN to exactly four whitespace-separated fields:
   `board turn castling ep`.  Halfmove and fullmove counters are discarded.
   The same normalization is applied to both exclusion sources and to output
   verification.
5. No additional legality, material, or other label filter is silently added
   beyond the rules above.  Any such change would require a new pre-registration.

Malformed JSON is an abort condition.  A JSON row with an invalid/missing
four-field FEN is counted in `invalid_rows` and skipped; rows without a
qualified label are simply unqualified.  Error and progress messages contain
counts and paths only, never source FENs or cp/mate values.

## Deduplication, exclusions, and Algorithm R

The streaming order is fixed:

```text
source row
  -> per-entry label/depth/cp filter, then deepest qualifying selection
  -> four-field FEN normalization
  -> qualified-row count
  -> normalized-FEN deduplication
  -> public + old-sealed exclusion check
  -> Algorithm R offer
```

The first qualified occurrence of a normalized FEN supplies its label.  Later
qualified occurrences with different clocks or labels are duplicates and are
skipped **before** the reservoir.  Exclusion is also before the reservoir.
`exclusion_count` counts unique qualified keys removed by either exclusion
source; repeated source rows are counted separately in `duplicate_count`.

Let `n=232000`, and let the eligible stream contain only qualified, unique,
nonexcluded positions in source order.  Initialize the reservoir with the first
`n` eligible positions.  For each subsequent eligible position, with 1-based
eligible-stream index `i` (`i > n`), perform exactly one call:

```python
j = rng.randrange(i)       # rng = random.Random(20270101)
if j < n:
    reservoir[j] = position
```

There is one `randrange` call for every post-initial eligible row, including a
row that does not replace anything; there are no calls for initial fill,
duplicates, exclusions, or unqualified rows.  No other random operation is
used.  Reservoir slot order is the output order.  If fewer than `n` eligible
positions exist, the run aborts rather than emitting a short panel.

## Output, hashes, and aggregate metadata

The TSV is headerless UTF-8 with exactly two columns per row:

```text
<four-field-FEN>\t<integer-cp>\n
```

The default run also writes:

* `~/data/fresh_holdout_232k.tsv.sha256` — standard `<sha256>  <filename>` line;
* `~/data/fresh_holdout_232k.tsv.meta.json` — aggregate metadata, also printed
  as one JSON object on stdout.

The metadata includes `source_path`, `seed`, `requested_n`, `qualified_rows`,
`duplicate_count`, `exclusion_count`, `final_n`, `elapsed_seconds`,
`output_sha256`, and `verification_overlap`, plus audit counts for input rows,
unique qualified rows, eligible rows, invalid rows, exclusion keys, and
`randrange_calls`.  Count definitions are:

* `qualified_rows`: valid label + valid four-field FEN rows before dedup and
  exclusions;
* `unique_qualified_rows`: distinct normalized keys after dedup, including
  keys subsequently excluded;
* `eligible_rows`: unique nonexcluded rows offered to Algorithm R;
* `final_n`: rows actually written, which must equal `requested_n`;
* `verification_overlap`: overlap between the re-read new output and the union
  of public and old-sealed keys; it must be exactly `0` (public and old overlap
  counts are also recorded separately);
* `production_destination_guard`: boolean recording whether the resolved TSV,
  metadata, or SHA destination set triggered and passed the output-keyed
  production guard.  It is `false` for custom/non-production destinations; a
  rejected production run writes no success metadata.

Before the destination is replaced, the temporary new TSV is re-read to check
row count, two-column shape, four-field normalization, uniqueness, and zero
overlap.  The SHA-256 is computed from those exact bytes.  Existing destinations
are refused; `--force` can replace them only for non-production destinations and
is always refused for production-keyed destinations.  Metadata elapsed time is
intentionally not deterministic; the TSV and its SHA-256 are deterministic for
identical input bytes, exclusion keys, seed, and algorithm.

## Master-only production run

Run only on pookie after master review, with the sealed files available and
before any candidate engine evaluation.  Set both audit variables from the
approved v3 exclusion manifest; they are deliberately not replaced with stale
audit values in this document or in the script:

```bash
cd ~/ws/morue-holdout
export APPROVED_V3_PANEL_EXCLUSIONS_SHA256='<master-supplied-v3-sha256>'
export APPROVED_V3_PANEL_EXCLUSIONS_COUNT='<master-supplied-v3-count>'
~/.local/bin/uv run python tools/sample_fresh_holdout.py \
  --input ~/data/lichess_db_eval.jsonl.zst \
  --output ~/data/fresh_holdout_232k.tsv \
  --exclusions ~/data/panel_exclusions.fen \
  --exclusions-sha256 "$APPROVED_V3_PANEL_EXCLUSIONS_SHA256" \
  --exclusions-count "$APPROVED_V3_PANEL_EXCLUSIONS_COUNT" \
  --old-heldout ~/data/sample_heldout.tsv
```

The safety guard is **output-keyed**, not input- or exclusion-path-keyed.  If
any resolved TSV, metadata, or SHA destination equals `DEFAULT_OUTPUT` or either
of its default sidecars, the run must satisfy all of these conditions before
scanning or writing:

* `--force` is refused and `n` must be exactly `232000`;
* public exclusions must resolve to the exact default
  `~/data/panel_exclusions.fen` path;
* old heldout must resolve to the exact default `~/data/sample_heldout.tsv`,
  exist as a file, and yield nonempty keys (so a custom file cannot make the
  overlap check vacuous);
* expected public SHA/count must be explicit and actually verify, and both
  public and old key sets must be nonempty after loading.

Protected-path, sidecar-distinctness, and existing-destination checks apply to
every run.  Thus empty/unverified sets and custom or mistyped exclusion paths
cannot write a production filename with `hash_verified=false` or a vacuous
`overlap=0`.  Custom synthetic destinations remain flexible, but still
cannot alias protected inputs or one another.  The script itself invokes
`zstd -dc`; do not run a separate full scan or an engine command as part of
sampling.  Archive the aggregate metadata and SHA sidecars with the
pre-registration record.  Do not publish or inspect the TSV rows during tuning.

## Synthetic test run

From this worktree:

```bash
~/.local/bin/uv run python -m unittest discover \
  -s tests -p 'test_sample_fresh_holdout.py' -v
```

The tests use only temporary plain-text JSONL, temporary public/old exclusion
fixtures, and temporary outputs.  They cover deterministic output, Algorithm R
replacement/call behavior on a tiny fixture, per-entry filtering with explicit
deep-invalid fallback and cp+mate cases, first-on-tie selection, four-field
normalization, pre-reservoir deduplication, both exclusion sources, explicit
expected-SHA/count audit arguments, the pookie production exclusion default,
and zero-overlap verification, plus a mocked check of the exact `zstd -dc`
command.  A dynamic guard matrix redirects every production default to temporary
paths and covers missing/mismatched audits, empty/custom/mistyped exclusions,
`--force`, wrong `n`, insufficient rows, existing/protected/duplicate
destinations, resolved sidecar aliases, and custom-output flexibility.  They do
not invoke morue, cargo, matches, static screens, or the real 21 GiB dataset.
