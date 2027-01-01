#!/bin/bash
# fastgate.sh — fail-closed sequential fixed-depth A/B runner.
# Usage: tools/fastgate.sh <engineA> <engineB> <depth> <fenfile> [jobs=1] [games-per-fen=2]
# Requires FASTGATE_TOKEN. Evidence is always preserved; no strength claim is made here.
set -euo pipefail
ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
EVID=$(mktemp -d "${TMPDIR:-/tmp}/fastgate.XXXXXXXX")
REPORT="$EVID/report.txt"
LOCK=${FASTGATE_LOCK:-${TMPDIR:-/tmp}/morue-fastgate.lock}
LOCKED=0
printf 'FASTGATE evidence dir: %s\n' "$EVID"
cleanup() {
  rc=$?
  printf '%s\n' "$rc" > "$EVID/exit.status" 2>/dev/null || true
  if test "$LOCKED" = 1; then rmdir "$LOCK" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
fail() {
  printf 'FASTGATE ERROR: %s\n' "$*" >&2
  printf 'ERROR: %s\n' "$*" >> "$REPORT"
  exit 1
}
sha256() {
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1"; else sha256sum "$1"; fi
}
sha256_str() {
  if command -v shasum >/dev/null 2>&1; then printf '%s' "$1" | shasum -a 256 | awk '{print $1}'; else printf '%s' "$1" | sha256sum | awk '{print $1}'; fi
}
host_gate() {
  label=$1
  load=$(uptime | sed -E 's/.*load averages?: ([0-9.]+).*/\1/') || return 1
  ps -eo pid=,comm=,args= > "$EVID/ps.$label" || return 1
  printf 'host_%s_load1=%s\nhost_%s_ps=%s\n' "$label" "$load" "$label" "$EVID/ps.$label" >> "$REPORT" || return 1
  awk -v x="$load" 'BEGIN { if (x !~ /^[0-9]+([.][0-9]+)?$/) exit 1; exit !(x + 0 < 1.0) }' || return 1
  awk -v self="$$" '$1 != self && ($2 ~ /^(cargo|rustc|moruesec|stockfish)$/ || ($2 ~ /^(python|python3|uv)$/ && $0 ~ /(tools\/match.py|static_mae_precise.py|g1_run_d6.py)/))' \
    "$EVID/ps.$label" > "$EVID/competing.$label" || return 1
  test ! -s "$EVID/competing.$label"
}
test "$#" -ge 4 -a "$#" -le 6 || fail "usage: engineA engineB depth fenfile [jobs=1] [games-per-fen=2]"
A=$1; B=$2; D=$3; FENS=$4; JOBS=${5:-1}; GPF=${6:-2}
case "$D" in ''|*[!0-9]*) fail "depth must be a positive integer (movetime is never selected)";; esac
case "$GPF" in ''|*[!0-9]*) fail "games-per-fen must be a positive even integer";; esac
test "$D" -gt 0 || fail "depth must be a positive integer (movetime is never selected)"
test "$GPF" -gt 0 || fail "games-per-fen must be a positive even integer"
test "$JOBS" = 1 || fail "jobs must be exactly 1 (sequential runner)"
test $((10#$GPF % 2)) -eq 0 || fail "games-per-fen must be even for complete color pairs"
D=$((10#$D)); GPF=$((10#$GPF))
test -n "${FASTGATE_TOKEN:-}" || fail "FASTGATE_TOKEN is required"
test -f "$A" -a -f "$B" -a -s "$FENS" || fail "engines must be files and FEN file must be nonempty"
MATCH=$ROOT/tools/match.py
# uv is discovered on PATH first for portability; the historical hard-coded
# location stays as fallback. FASTGATE_PYTHON/PY_RUNNER are split on whitespace
# (read -a below): paths containing spaces are unsupported and fail closed via
# the child/validator exit status.
UV_BIN=$(command -v uv || true)
PYTHON_CMD=${FASTGATE_PYTHON:-${UV_BIN:-$HOME/.local/bin/uv} run --with python-chess python}
RUNNER=${PY_RUNNER:-$PYTHON_CMD}
MAX_PLIES=${MAX_PLIES:-250}
case "$MAX_PLIES" in ''|*[!0-9]*) fail "MAX_PLIES must be a positive integer";; esac
test "$MAX_PLIES" -gt 0 || fail "MAX_PLIES must be a positive integer"
MAX_PLIES=$((10#$MAX_PLIES))
# Evidence must never contain the raw gate token: record only a fingerprint.
TOKEN_FP=$(sha256_str "$FASTGATE_TOKEN") || fail "cannot fingerprint FASTGATE_TOKEN"
printf 'utc=%s\ntoken=REDACTED\ntoken_sha256=%s\nargv=' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$TOKEN_FP" > "$REPORT"
printf '%s ' "$@" >> "$REPORT"
printf '\nevidence=%s\n' "$EVID" >> "$REPORT"
if ! mkdir "$LOCK" 2>/dev/null; then fail "exclusive lock exists: $LOCK"; fi
LOCKED=1
SOURCE_HEAD=$(git -C "$ROOT" rev-parse HEAD) || fail "git rev-parse HEAD failed; cannot record provenance"
SOURCE_STATUS=$(git -C "$ROOT" status --porcelain) || fail "git status failed; cannot prove a clean worktree"
{
  printf 'source_head=%s\n' "$SOURCE_HEAD"
  printf 'source_status_begin\n'
  test -z "$SOURCE_STATUS" || printf '%s\n' "$SOURCE_STATUS"
  printf 'source_status_end\n'
  sha256 "$A" || fail "cannot hash engine A"
  sha256 "$B" || fail "cannot hash engine B"
  sha256 "$FENS" || fail "cannot hash FEN file"
  sha256 "$MATCH" || fail "cannot hash match.py"
  sha256 "$ROOT/tools/fastgate.sh" || fail "cannot hash fastgate.sh"
} >> "$REPORT"
test -z "$SOURCE_STATUS" || fail "source worktree must be clean"
host_gate before || fail "pre-run load/no-job gate failed; see $EVID"
TOTAL=$(awk 'NF { n++ } END { print n + 0 }' "$FENS")
test "$TOTAL" -gt 0 || fail "FEN file has no nonempty rows"
EXPECTED=$((TOTAL * GPF))
read -r -a CMD <<< "$RUNNER"
{
  printf 'match_argv='; printf '%q ' "${CMD[@]}" "$MATCH" --engine "$A" --opponent engine --opponent-engine "$B" \
    --depth "$D" --start-fens "$FENS" --games-per-fen "$GPF" --max-plies "$MAX_PLIES"; printf '\n'
  printf 'expected_games=%s\nexpected_fens=%s\n' "$EXPECTED" "$TOTAL"
} >> "$REPORT"
set +e
"${CMD[@]}" "$MATCH" --engine "$A" --opponent engine --opponent-engine "$B" \
  --depth "$D" --start-fens "$FENS" --games-per-fen "$GPF" --max-plies "$MAX_PLIES" \
  > "$EVID/match.stdout" 2> "$EVID/match.stderr"
CHILD_RC=$?
set -e
printf 'child_status=%s\n' "$CHILD_RC" >> "$REPORT"
printf '%s\n' "$CHILD_RC" > "$EVID/match.status"
host_gate after || fail "post-run load/no-job gate failed; see $EVID"
test "$CHILD_RC" -eq 0 || fail "match child failed with status $CHILD_RC; partial output is not aggregated"
read -r -a PVCMD <<< "$PYTHON_CMD"
set +e
"${PVCMD[@]}" - "$EVID" "$EXPECTED" "$D" "$GPF" <<'PY' > "$EVID/validate.out" 2> "$EVID/validate.err"
import ast, re, sys
from pathlib import Path
E = Path(sys.argv[1])
expected, depth, gpf = map(int, sys.argv[2:5])
out = (E / "match.stdout").read_text()
err = (E / "match.stderr").read_text()
def fail(msg):
    raise SystemExit("validation: " + msg)
if err:
    fail("stderr is not empty: " + err.strip())
lines = out.splitlines()
game_re = re.compile(r"^game (\d+)/(\d+): engine as (white|black): (win|draw|loss|error) \((.*)\), (\d+) plies \(start fen (\d+)\)$")
sum_re = re.compile(r"^engine vs engine over (\d+) games \(depth (\d+)\): (\d+)W (\d+)D (\d+)L (\d+)E$")
score_re = re.compile(r"^score: ([0-9.]+)/(\d+) = ([0-9.]+)%  \(as white: (\{.*\}), as black: (\{.*\})\)$")
games, summaries, scores = [], [], []
for line in lines:
    if not line.strip():
        continue
    if line.startswith("game "): games.append(line)
    elif line.startswith("engine vs "): summaries.append(line)
    elif line.startswith("score:"): scores.append(line)
    else: fail("unknown output line: " + repr(line))
if len(games) != expected: fail(f"game lines {len(games)} != expected {expected}")
if len(summaries) != 1: fail(f"summary lines {len(summaries)} != 1")
if len(scores) != 1: fail(f"score lines {len(scores)} != 1")
counts = {k: 0 for k in ("win", "draw", "loss", "error")}
by_color = {c: dict(counts) for c in ("white", "black")}
for i, line in enumerate(games, 1):
    m = game_re.match(line)
    if not m: fail("unparseable game line: " + repr(line))
    idx, total, color, result, detail, plies, fen = m.groups()
    if (int(idx), int(total)) != (i, expected): fail(f"game index/total mismatch at {i}")
    if int(fen) != (i - 1) // gpf + 1: fail(f"FEN coverage mismatch at game {i}")
    want_color = "white" if (i - 1) % 2 == 0 else "black"
    if color != want_color: fail(f"color mismatch at game {i}: {color} != {want_color}")
    if result == "error": fail(f"error game at {i}")
    if detail.startswith("engine fault:"):
        fail(f"engine-fault game at {i} must not be scored as {result}")
    counts[result] += 1
    by_color[color][result] += 1
sm = sum_re.match(summaries[0])
if not sm: fail("summary missing, malformed, or not fixed-depth")
total, seen_depth, w, d, l, errors = map(int, sm.groups())
if (total, seen_depth) != (expected, depth): fail("summary total/depth mismatch")
if errors or (w, d, l) != (counts["win"], counts["draw"], counts["loss"]):
    fail("summary faults/counts mismatch")
sc = score_re.match(scores[0])
if not sc: fail("score line missing or malformed")
pts, n, pct = float(sc.group(1)), int(sc.group(2)), float(sc.group(3))
if n != expected: fail(f"score denominator {n} != expected {expected}")
if abs(pts - (w + 0.5 * d)) > 1e-9: fail("score numerator mismatch")
if abs(pct - 100.0 * pts / n) > 0.051: fail("score percentage mismatch")
try:
    white, black = ast.literal_eval(sc.group(4)), ast.literal_eval(sc.group(5))
except (ValueError, SyntaxError) as exc:
    fail(f"color dictionaries invalid: {exc}")
if white != by_color["white"] or black != by_color["black"]:
    fail("score color dictionaries mismatch game lines")
print(f"FASTGATE total: {pts}/{n} = {pct:.1f}%")
print(f"FASTGATE verified: games={expected}/{expected}, faults=0, denominator exact, evidence={E}")
PY
VAL_RC=$?
set -e
{
  printf 'validator_status=%s\n' "$VAL_RC"
  cat "$EVID/validate.out"
  cat "$EVID/validate.err"
} >> "$REPORT"
test "$VAL_RC" -eq 0 || { cat "$EVID/validate.err" >&2; fail "output validation failed; no aggregate accepted"; }
cat "$EVID/validate.out"
printf 'status=PASS\n' >> "$REPORT"
