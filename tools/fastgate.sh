#!/bin/bash
# fastgate.sh — parallel fixed-depth A/B gate (the fast iteration loop).
# Fixed-depth games are deterministic, so chunks run in parallel with
# zero timing noise. Usage (from repo root):
#   tools/fastgate.sh <engineA> <engineB> <depth> <fenfile> [jobs] [games-per-fen]
# A is the "engine" side; colors alternate within each colors-reversed
# pair. Aggregates points across chunks. Measures strength at EQUAL
# DEPTH (not equal time) — complements movetime gates; see METRICS.md.
set -u
A=$1; B=$2; D=$3; FENS=$4; JOBS=${5:-4}; GPF=${6:-2}
TMP=$(mktemp -d)
total=$(grep -c . "$FENS")
chunk=$(( (total + JOBS - 1) / JOBS ))
split -l "$chunk" "$FENS" "$TMP/part_"
ls "$TMP"/part_* | xargs -P "$JOBS" -I{} ${PY_RUNNER:-~/.local/bin/uv run --with python-chess} \
  tools/match.py --engine "$A" --opponent engine --opponent-engine "$B" \
  --depth "$D" --start-fens {} --games-per-fen "$GPF" --max-plies "${MAX_PLIES:-250}" \
  2>/dev/null | grep "^score:" > "$TMP/results.txt"
python3 - "$TMP/results.txt" <<'PYEOF'
import re, sys
pts = n = 0
for line in open(sys.argv[1]):
    m = re.match(r"score: ([\d.]+)/(\d+)", line)
    if m:
        pts += float(m.group(1)); n += int(m.group(2))
print(f"FASTGATE total: {pts}/{n} = {100*pts/n:.1f}%" if n else "FASTGATE: no results")
PYEOF
rm -rf "$TMP"