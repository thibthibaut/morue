# Panel Exclusion List — Sources, Rules, and Reproduction

This document is the source manifest for the morue sealed-panel exclusion
list generator (`tools/make_panel_exclusions.py`). It records exactly what
was read, the extraction/validation/normalization rules, and how to
reproduce and verify the output.

**Current artifact: v3 (pinned in-repo)** — `tools/panel_exclusions.fen`
(47,020 keys, sha256 `da383f5dc4d8397ee8e3f3c14b958b34b955d1530e68b7cfa78692454214b526`,
+233 beyond v1, **0 missing v1 keys**). This file is the **canonical pinned
artifact**: an exact byte copy of the verified generation-time output
`/tmp/morue-panel-exclusions-v3.fen`, committed so the reference is
reproducible even though the live source worktrees move. **Regeneration is
informational only**: re-running the generator against the live worktrees
reflects their current (moving) state and may differ from the pinned
artifact; the pinned file is the reference of record. Aggregate-only
summary: `tools/panel_exclusions_manifest.json` (no FEN rows). The earlier
v2 file is superseded (renamed `…v2.SUPERSEDED-DO-NOT-USE.fen`); do not sync
or launch with it.

**PR scope: tooling/data only — NO PANEL RUN.** This PR adds the generator,
its synthetic tests, this sources doc, the aggregate-only manifest, and the
pinned exclusion artifact. It runs no panel, no engine, no matches, and
touches no sealed rows. The pre-existing `~/data/panel_exclusions.fen`
(pookie) is not overwritten or modified by this PR.

## 1. Purpose

The sealed heldout panel must not contain positions that were seen during
development. The exclusion list is the set of normalized four-field FENs
(`board side castling en-passant`) that appear in public/dev artifacts; panel
positions matching any key are excluded. v1 covered dev/tuning data files;
v2/v3 additionally harvest every FEN-like quoted/backtick string from the
public candidate worktrees (src test FENs, pinned-FEN value tests, experiment
docs), closing the reviewer's enumeration gap.

No sealed/heldout data is read or emitted by the generator. Only the public
inputs listed below are read.

## 2. Inputs

### 2.1 Existing v1 list (preserved verbatim)

| path | sha256 | lines | unique |
|---|---|---|---|
| `/tmp/morue-panel-exclusions.fen` | `8ec76c6221bd89a6bc8031f1199ae29b45e016cc3c9c6022748ce1c8474cfca1` | 46,787 | 46,787 |

v1 keys are preserved **verbatim**: only the line terminator (LF or CRLF) is
removed. No whitespace collapsing, trimming, or canonicalization is applied,
so key identity is never altered. (Audit of this v1: 0 CRLF lines, 0 empty
lines, 0 lines whose identity would be at risk from whitespace
normalization, 0 strict-validation failures, 0 non-canonical castling
fields, 0 en-passant squares outside ranks 3/6.)

### 2.2 Public worktrees (harvested; working tree as on disk, dirty included)

Refs below are as recorded in the v3 manifest at generation time; each
worktree also carries an `input_digest_sha256` over every scanned file
(relpath + content sha256), so a re-run can verify the inputs are unchanged.

| worktree | branch | HEAD | dirty files | files scanned | input digest (prefix) |
|---|---|---|---|---|---|
| `/Users/thibaut/ws/morue-main-merge` | `main` | `fdde0c32bf3e493bc2b487b1262e0a05e377d5e8` | 0 | 70 | `a2bf3462d2bca015…` |
| `/Users/thibaut/ws/morue-e2cr` | `e2-c-revival` | `343f87ebde6788e593223e70b0df5280122b244e` | 1 | 36 | `9dd4410aaa5ee9c0…` |
| `/Users/thibaut/ws/morue-e6b2` | `e6-b2` | `ef6efc91d086c74340bffab02767f74f225480f4` | 0 | 52 | `4650acb85165fddd…` |
| `/Users/thibaut/ws/morue-e7` | `e7` | `71b313754bc4ce521f82a354843a5450a76e93e2` | 0 | 52 | `47c7db58a775cd3c…` |
| `/Users/thibaut/ws/morue-e7-t2` | `e7-t2` | `719b87484c9d0009901caa71fbc8e0e584d0c0fe` | 0 | 52 | `355752dd6cf66f56…` |
| `/Users/thibaut/ws/morue-e7b` | `e7b` | `4546630650250e623580f37bdec180ea28e5d9f0` | 3 | 52 | `846f2bd7207614c8…` |
| `/Users/thibaut/ws/morue-e6c` | `e6-c-kbnk-only` | `138b17892981f00710dcf5d454cfb10bb66bd013` | 0 | 49 | `033f0ffc2e3b3409…` |
| `/Users/thibaut/ws/morue-e6a` | `e6-a` | `49738752c383847a87b73331578d34d32bc29bbe` | 14 | 60 | `ded38f6589ef948a…` |

Per-worktree scope (working-tree files, dirty state included deliberately):

- `src/**` — all files (73 files across worktrees)
- `tools/**` — all files except binary extensions (`.rtbw`, `.rtbz`, images,
  archives, …) (50 files)
- root-level `*.md` and `experiments.jsonl` (79 files)
- `experiments/**` — all files (221 files)

`.git` and `target/` directories are skipped. Total: 423 files scanned.

## 3. Extraction rules

1. **String kinds** — each kind is extracted in an *independent pass* over
   the file text, so a span of one kind can never swallow a span of another
   kind (e.g. a prose apostrophe pair cannot hide a backticked FEN):
   - `dquote`: double-quoted strings, backslash-escape aware, may span lines
   - `squote`: single-quoted strings, backslash-escape aware, span capped at 500 chars
   - `backtick`: markdown inline code spans (backtick runs paired by equal length)
   - `fence`: fenced code blocks (```` ``` ```` … ```` ``` ````), content yielded as one candidate string
   - `raw`: Rust raw strings `r"…"` / `r#"…"#` / `r##"…"##`; other passes skip inside raw spans
2. **Pre-filter** — a candidate string must contain `/` and at least one
   whitespace token matching `^[prnbqkPRNBQK1-8]+(/[prnbqkPRNBQK1-8]+){7}$`
   (loose 8-rank board shape).
3. **Accepted shapes** (whole string, whitespace-collapsed):
   - 2 tokens `board side` → padded to four fields with `- -`
   - 4 tokens `board side castling ep` → kept
   - 6 tokens (full FEN) → halfmove/fullmove counters dropped
   - side field a `{placeholder}` (e.g. `{turn}`) → expanded over **both**
     `w` and `b` (the placeholder form itself is not a valid four-field key,
     so it is audited in the manifest, not emitted)
   - fallback: token windows of size 6 then 4 inside longer strings, each
     window fully validated — harvests FENs embedded in e.g. UCI
     `position fen … moves …` commands and prose
4. **Strict validation** (syntax only; legality such as king counts is not
   checked):
   - board: exactly 8 `/`-separated ranks; chars in `prnbqkPRNBQK` or digits
     `1-8`; each rank sums to exactly 8 squares
   - side: exactly `w` or `b`
   - castling: `-` or a duplicate-free subset of `KQkq`
   - en passant: `-` or `^[a-h][1-8]$`
   - counters (6-token windows only): `^\d+$` each, then dropped
5. **Normalization** (harvested candidates only):
   - CRLF/CR stripped to LF before extraction; whitespace runs collapsed to
     single spaces
   - six-field → first four fields; two-field → padded `- -`
   - castling emitted in canonical `KQkq` order **and** the original
     non-canonical form is also emitted when they differ (both forms kept;
     nothing is substituted). In the current corpus this fired 0 times.
6. **Dedup + sort** — exact four-field strings, deduplicated, sorted by
   Python codepoint order (identical to C-locale byte order for ASCII), one
   per line, LF endings, trailing newline. Output is deterministic: identical
   inputs produce byte-identical output, manifest, and stdout.

## 4. Superset enforcement (v3 hardening)

- The output must be a **true superset of v1**. The generator computes
  `missing_v1 = |v1 keys − output keys|` on verbatim keys and **exits
  non-zero** if it is not exactly 0. The manifest records `missing_v1`,
  `missing_v1_examples`, `added_beyond_v1`, and `v1_subset_verified`.
- v1 keys are never normalized or canonicalized (see §2.1); harvested
  candidates that require canonicalization emit both original and canonical
  forms (§3.5).
- **Verification pitfall**: compare with a locale-consistent method, e.g.
  `export LC_ALL=C; comm -23 <(sort v1) <(sort v3)` or a byte-exact set
  comparison. Running `comm` under a different locale than the `sort` that
  produced its inputs yields false missing/added counts (this exact pitfall
  produces phantom "144 missing / 377 added" numbers on a true superset).

## 5. Output (v3, pinned)

| property | value |
|---|---|
| pinned artifact | `tools/panel_exclusions.fen` (byte-identical to generation-time `/tmp/morue-panel-exclusions-v3.fen`) |
| aggregate manifest | `tools/panel_exclusions_manifest.json` (aggregate counts only, no FEN rows) |
| keys | 47,020 |
| sha256 | `da383f5dc4d8397ee8e3f3c14b958b34b955d1530e68b7cfa78692454214b526` |
| added beyond v1 | 233 |
| missing v1 keys | **0** (enforced) |
| harvested unique | 242 (9 already in v1) |
| sort | codepoint (= C-locale byte order for ASCII), LF, trailing newline |

**Aggregate controls (master-measured, recorded for this PR):** 
`heldout_overlap = 0`, `self = 47020`, `dev = 46553`. These are aggregate
counts supplied by master; this tooling accessed no sealed rows beyond them.

Harvest statistics (v3 run): 42,736 strings extracted (backtick 24,552 /
dquote 15,389 / squote 2,559 / fence 225 / raw 11); 2,867 FEN-like
candidates; 2,774 accepted candidate strings; acceptance routes:
whole-6field 2,487, whole-2field-padded 204, window-6 48, window-4 24,
whole-placeholder-turn 22. Rejections (audited in the manifest with
examples): board-only-no-side 51, invalid-board 16, invalid-side 8,
invalid-castling 8, invalid-ep 8, unsupported-field-count 2.

Coverage of the reviewer's enumeration gap: all `src/main.rs` test FENs are
included — per worktree 143–162 unique FENs sourced from `src/main.rs`
(193 union across worktrees), including the `{turn}`-template expansions
(both turns) and the candidate-specific pins (e.g. e6a `test_kpk_known_pins`,
e7/e7b pinned-FEN value tests, doc-referenced pins such as the
e5b/e5c/e6-c counterexample FENs in `metrics.csv`, `CORRECTIONS.md`,
`PAPER_NOTES.md`, `EXPERIMENTS.md`).

## 6. Known boundaries (documented, audited in the manifest)

- **Board-only fragments** (no side-to-move field) are rejected: a
  four-field key cannot be derived without inventing the side. 8 unique such
  boards were seen; 5 are not attested anywhere with full fields (listed in
  `audit.board_only_rejections`).
- **Plain-list files** (`tools/*.fen`, `tools/*.txt`) are not harvested
  line-by-line; only quoted/backtick strings are. Their contents are covered
  when the same FENs appear quoted elsewhere (verified for
  `tools/endgame_suite.fen` — fully contained in v1 — and
  `tools/e6a_kpk_fens.txt` — all 6 covered via quoted sources).
- **Programmatically constructed FENs** (runtime string building) are not
  statically harvestable, except `{turn}`-style side placeholders, which are
  expanded over both turns.
- **Two-token window scanning** (board+side inside longer strings) is
  deliberately not used for harvesting; the manifest audits that it would
  add 0 keys on this corpus.

## 7. Reproduce and verify

```sh
cd /Users/thibaut/ws/morue-exclusions

# pinned artifact (canonical reference of record)
shasum -a 256 tools/panel_exclusions.fen
# → da383f5dc4d8397ee8e3f3c14b958b34b955d1530e68b7cfa78692454214b526

# tests (synthetic fixtures only; no sealed data, no engine)
uv run --no-project python tests/test_make_panel_exclusions.py

# verify the pinned artifact is a true superset of v1 (locale-consistent!)
export LC_ALL=C
comm -23 <(sort /tmp/morue-panel-exclusions.fen) <(sort tools/panel_exclusions.fen) | wc -l   # must be 0
comm -13 <(sort /tmp/morue-panel-exclusions.fen) <(sort tools/panel_exclusions.fen) | wc -l   # 233 added

# informational regeneration only (live worktrees move; output may differ
# from the pinned artifact — the pinned file is the reference of record):
uv run --no-project python tools/make_panel_exclusions.py \
  --out /tmp/regenerate-check.fen --manifest /tmp/regenerate-check.manifest.json \
  --expect-v1-sha256 8ec76c6221bd89a6bc8031f1199ae29b45e016cc3c9c6022748ce1c8474cfca1
```

The generator reads only the inputs in §2, runs no engine/cargo/matches, and
touches no sealed data. The full generation-time manifest (per-FEN
provenance, per-worktree input digests, rejection audits) is kept at
`/tmp/morue-panel-exclusions-v3.manifest.json`; the in-repo
`tools/panel_exclusions_manifest.json` is aggregate-only.
