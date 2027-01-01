#!/bin/bash
# E4-b local deterministic fixed-depth A/B — EXECUTE ONLY WITH AN EXPLICIT
# CPU TOKEN from the master (throttle: sequential, jobs<=2, per-worktree
# permission). Do not run during load emergencies. Never touches pookie.
#
# Plan: candidate (E4-b, b7cbec9) as engine A vs main (origin/main
# 4546630, src identical to the pookie gate's main) as engine B, fixed
# depth per move (deterministic, contention-immune), colors-reversed
# pairs, on (a) a local book-exit reconstruction (book_exits20.fen is
# pookie-only) and (b) tools/endgame_suite.fen. No Syzygy locally, so
# endgames play out to mate or the MAX_PLIES cap (default 250) instead
# of TB adjudication — documented deviation from the pookie protocol.
set -euo pipefail

EB=/Users/thibaut/ws/morue-e4b
AB=/Users/thibaut/ws/morue-e4b-ab
MAIN_COMMIT=4546630650250e623580f37bdec180ea28e5d9f0   # origin/main
JOBS=${JOBS:-2}                                          # throttle: <=2
PY="~/.local/bin/uv run --with python-chess"

echo "== 1. AB worktree at origin/main (tools: fastgate.sh, match.py --depth, endgame_suite.fen) =="
git -C "$EB" worktree add "$AB" -b e4-b-ab "$MAIN_COMMIT"

echo "== 2. builds (sequential) =="
cargo build --release --manifest-path "$AB/Cargo.toml"        # main binary
cargo build --release --manifest-path "$EB/Cargo.toml"       # candidate (b7cbec9)
MAIN_BIN="$AB/target/release/moruesec"
CAND_BIN="$EB/target/release/moruesec"

echo "== 3. verify both binaries against recorded deterministic numbers (d6 bench) =="
mkdir -p "$AB/e4b-ab-raw"
cd "$AB"
$PY tools/search_eval.py bench --engine "$MAIN_BIN" --depth 6 | tee e4b-ab-raw/verify-main-d6.txt
$PY tools/search_eval.py bench --engine "$CAND_BIN" --depth 6 | tee e4b-ab-raw/verify-cand-d6.txt
echo "expect main d6 == e4b-raw/ref-bench-d678.txt d6 block; candidate d6 == v1 d6 block"

echo "== 4. local book-exit suite (deterministic reconstruction) =="
$PY "$EB/e4b-raw/make_book_exits_local.py" --engine "$MAIN_BIN" \
    --out e4b-ab-raw/book_exits_local.fen --depth 3 | tee e4b-ab-raw/book-exits-gen.txt

echo "== 5. fastgate A/B, A = candidate (score direct), jobs=$JOBS =="
# depth 5 first on both suites; depth 7 after (task: 'if useful')
tools/fastgate.sh "$CAND_BIN" "$MAIN_BIN" 5 e4b-ab-raw/book_exits_local.fen "$JOBS" 2 2>&1 | tee e4b-ab-raw/fastgate-d5-bookexits.txt
tools/fastgate.sh "$CAND_BIN" "$MAIN_BIN" 5 tools/endgame_suite.fen "$JOBS" 2 2>&1 | tee e4b-ab-raw/fastgate-d5-endgame.txt
tools/fastgate.sh "$CAND_BIN" "$MAIN_BIN" 7 e4b-ab-raw/book_exits_local.fen "$JOBS" 2 2>&1 | tee e4b-ab-raw/fastgate-d7-bookexits.txt
tools/fastgate.sh "$CAND_BIN" "$MAIN_BIN" 7 tools/endgame_suite.fen "$JOBS" 2 2>&1 | tee e4b-ab-raw/fastgate-d7-endgame.txt

echo "== DONE. Compare FASTGATE totals; candidate perspective (A) throughout. =="
