#!/usr/bin/env python3
"""G1 fixed-depth d6 driver for the E7b-T1 candidate (PRE-COMMITTED, NOT RUN).

Runs one fixed-depth search per suite line against one engine binary over
UCI and writes a RAW per-position log. Requires a new master CPU token
before any execution; this file is committed as suite tooling only.

Review fixes (PR #24 review rounds 2-3):
- Startup handshake now always passes an explicit timeout (round 2 found
  _read_until called without the required timeout_s -> startup crash).
- info/bestmove parsing is token-based, not positional; any missing or
  malformed depth/score/nodes/bestmove, any engine process error, EOF, or
  timeout exits NONZERO immediately instead of writing a silent row.
- STALE-BOARD FAIL-OPEN GUARD (round 3, master ruling): any `info string`
  line is FATAL — morue prints it when rejecting a command (e.g. an invalid
  FEN) and leaves the old board in place, so a later `go` would search the
  wrong position. `bestmove 0000` (terminal/no-legal-move) is also fatal:
  the d6 cp/nps gate is undefined on terminal depth-0 nodes, and terminal
  pairs are excluded from the suite by the generator.
- SUCCESS-ONLY COMPLETION SENTINEL (round 3, master ruling): only after
  every row succeeds does the driver append
  `# G1-D6-COMPLETE rows=N suite_sha256=… engine_sha256=… depth=D` as the
  final TSV line, so a partial TSV can never be compared as complete.
  Any failure exits nonzero and leaves NO sentinel.
- Suite lines are validated (6-field FEN shape) before the engine starts.

Why a dedicated driver: morue's UCI loop is asynchronous (src/uci.rs) — a
`position`/`ucinewgame`/`quit` pipelined immediately after `go` aborts the
running search and discards its result — so each search must wait for its
`bestmove` before the next command is sent (same pattern as
tools/search_eval.py's UciEngine). The engine prints one
`info depth D score cp S nodes N` (or `score mate M`) line plus `bestmove`
per finished search; nps is not printed, so the gate derives
nps = nodes / wall_seconds from this log's per-search wall time.

Usage (exact G1 d6 command, recorded in E7b-LOG.md):
  python3 experiments/e7b/g1_run_d6.py --engine ./target/release/moruesec \
      --suite experiments/e7b/g1_public_suite.fens --depth 6 \
      --out /tmp/g1_candidate_d6.tsv
  python3 experiments/e7b/g1_run_d6.py \
      --engine /Users/thibaut/ws/morue-main-ref/moruesec \
      --suite experiments/e7b/g1_public_suite.fens --depth 6 \
      --out /tmp/g1_reference_d6.tsv

Output TSV columns: fen, depth, score_kind (cp|mate), score, nodes,
bestmove, wall_s. One row per suite line, in suite order, written only for
successful searches; any failure exits nonzero immediately. Stdlib only;
deterministic given the engine binary.
"""
import argparse
import hashlib
import os
import re
import select
import subprocess
import sys
import time

FEN6_RE = re.compile(
    r'^([1-8pnbrqkPNBRQK]+/){7}[1-8pnbrqkPNBRQK]+ [wb] [-KQkq]+ '
    r'(?:[a-h][1-8]|-) \d+ \d+$')
MOVE_RE = re.compile(r'^[a-h][1-8][a-h][1-8][qrbn]?$')


class EngineError(RuntimeError):
    """Any engine process/protocol failure; always exits nonzero."""


class UciEngine:
    def __init__(self, path, handshake_timeout=30.0):
        try:
            self.proc = subprocess.Popen([path], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, bufsize=0)
        except OSError as e:
            raise EngineError(f"cannot start engine {path!r}: {e}")
        self._buf = b""
        try:
            self._send("uci")
            self._read_until("uciok", handshake_timeout)
            self._send("isready")
            self._read_until("readyok", handshake_timeout)
        except Exception:
            self.close()
            raise

    def _send(self, line):
        try:
            self.proc.stdin.write((line + "\n").encode())
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as e:
            raise EngineError(f"engine pipe broken on send {line!r}: {e}")

    def _read_until(self, prefix, timeout_s):
        """Read lines until one starts with prefix; return (line, all_lines).

        Raises EngineError on timeout or on engine stdout EOF (process
        error); both are fatal for the gate.
        """
        if timeout_s is None or timeout_s <= 0:
            raise ValueError("timeout_s must be a positive number")
        lines = []
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            while b"\n" in self._buf:
                raw, self._buf = self._buf.split(b"\n", 1)
                line = raw.decode(errors="replace").strip()
                lines.append(line)
                # STALE-BOARD FAIL-OPEN GUARD (master ruling): morue prints
                # `info string ...` when it rejects a command (e.g. an
                # invalid FEN) and LEAVES THE OLD BOARD in place — a
                # subsequent `go` would search the wrong position and the
                # row would silently compare the wrong board. Any
                # `info string` line is therefore fatal.
                if line.startswith("info string"):
                    raise EngineError(
                        f"engine printed {line!r} — rejected command / stale "
                        f"board risk; aborting (fail-closed)")
                if line.startswith(prefix):
                    return line, lines
            ready, _, _ = select.select([self.proc.stdout], [], [],
                                         max(0.0, deadline - time.time()))
            if not ready:
                break
            chunk = os.read(self.proc.stdout.fileno(), 4096)
            if not chunk:
                raise EngineError(
                    f"engine closed stdout while waiting for {prefix!r} "
                    f"(process error; last lines: {lines[-3:]!r})")
            self._buf += chunk
        raise EngineError(
            f"timeout after {timeout_s}s waiting for {prefix!r} "
            f"(last lines: {lines[-3:]!r})")

    def new_game(self, timeout=30.0):
        self._send("ucinewgame")
        self._send("isready")
        self._read_until("readyok", timeout)

    def search(self, fen, depth, timeout_s):
        self._send(f"position fen {fen}")
        self._send(f"go depth {depth}")
        bestmove_line, lines = self._read_until("bestmove", timeout_s)
        info_lines = [l for l in lines if l.startswith("info depth")]
        if not info_lines:
            raise EngineError(f"no info line before bestmove for {fen!r}")
        depth_v, kind, score, nodes = parse_info(info_lines[-1])
        bestmove = parse_bestmove(bestmove_line)
        if bestmove == "0000":
            # Terminal position (no legal move): the d6 cp/nps gate is
            # undefined here (master ruling) — terminal pairs must be
            # excluded from the suite; if one slips through, fail closed.
            raise EngineError(
                f"terminal position (bestmove 0000) is undefined for the d6 "
                f"gate: {fen!r} — suite must exclude no-legal-move pairs")
        return {"depth": depth_v, "kind": kind, "score": score,
                "nodes": nodes, "bestmove": bestmove}

    def close(self):
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self._send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()
        finally:
            for stream in (self.proc.stdin, self.proc.stdout):
                try:
                    if stream is not None and not stream.closed:
                        stream.close()
                except Exception:
                    pass


def _token_after(tokens, key, line):
    if key not in tokens:
        raise EngineError(f"malformed info line (missing {key!r}): {line!r}")
    i = tokens.index(key)
    if i + 1 >= len(tokens):
        raise EngineError(f"malformed info line (no value after {key!r}): {line!r}")
    return tokens[i + 1]


def parse_info(line):
    """Token-based parse of 'info depth D score cp S nodes N' (or mate M).

    Returns (depth, kind, score, nodes); raises EngineError on any missing
    or malformed token.
    """
    tokens = line.split()
    if not tokens or tokens[0] != "info":
        raise EngineError(f"malformed info line: {line!r}")
    try:
        depth = int(_token_after(tokens, "depth", line))
        i = tokens.index("score")
        if i + 2 >= len(tokens):
            raise EngineError(f"malformed info line (truncated score): {line!r}")
        kind = tokens[i + 1]
        if kind not in ("cp", "mate"):
            raise EngineError(f"malformed info line (bad score kind {kind!r}): {line!r}")
        score = int(tokens[i + 2])
        nodes = int(_token_after(tokens, "nodes", line))
    except ValueError as e:
        raise EngineError(f"malformed info line (bad integer): {line!r} ({e})")
    if depth < 1:
        raise EngineError(f"malformed info line (depth {depth}): {line!r}")
    if nodes < 0:
        raise EngineError(f"malformed info line (nodes {nodes}): {line!r}")
    return depth, kind, score, nodes


def parse_bestmove(line):
    tokens = line.split()
    if len(tokens) != 2 or tokens[0] != "bestmove":
        raise EngineError(f"malformed bestmove line: {line!r}")
    mv = tokens[1]
    if mv != "0000" and not MOVE_RE.match(mv):
        raise EngineError(f"malformed bestmove {mv!r} in line: {line!r}")
    return mv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--engine', required=True)
    ap.add_argument('--suite', required=True)
    ap.add_argument('--depth', type=int, default=6)
    ap.add_argument('--out', required=True)
    ap.add_argument('--timeout', type=float, default=300.0)
    args = ap.parse_args()
    if args.depth < 1 or args.timeout <= 0:
        print("error: --depth must be >= 1 and --timeout > 0", file=sys.stderr)
        sys.exit(2)

    with open(args.suite, 'rb') as fh:
        suite_bytes = fh.read()
    suite_sha = hashlib.sha256(suite_bytes).hexdigest()
    fens = [l.strip() for l in suite_bytes.decode().splitlines() if l.strip()]
    for i, fen in enumerate(fens):
        if not FEN6_RE.match(fen):
            print(f"error: suite line {i + 1} is not a 6-field FEN: {fen!r}",
                  file=sys.stderr)
            sys.exit(2)
    try:
        with open(args.engine, 'rb') as fh:
            engine_sha = hashlib.sha256(fh.read()).hexdigest()
    except OSError as e:
        print(f"error: cannot hash engine binary {args.engine!r}: {e}",
              file=sys.stderr)
        sys.exit(2)

    eng = None
    try:
        eng = UciEngine(args.engine)
        with open(args.out, 'w') as out:
            out.write("fen\tdepth\tscore_kind\tscore\tnodes\tbestmove\twall_s\n")
            for i, fen in enumerate(fens):
                eng.new_game()
                t0 = time.time()
                res = eng.search(fen, args.depth, args.timeout)
                wall = time.time() - t0
                out.write(f"{fen}\t{res['depth']}\t{res['kind']}\t{res['score']}"
                          f"\t{res['nodes']}\t{res['bestmove']}\t{wall:.6f}\n")
                out.flush()
                if (i + 1) % 50 == 0:
                    print(f"  ... {i + 1}/{len(fens)}", file=sys.stderr, flush=True)
            # SUCCESS-ONLY completion sentinel (master ruling): written only
            # after every row succeeded, so a partial TSV can never be
            # compared as complete. Consumers must require this line and
            # match rows + suite_sha256 before comparing two logs.
            sentinel = (f"# G1-D6-COMPLETE rows={len(fens)} "
                        f"suite_sha256={suite_sha} engine_sha256={engine_sha} "
                        f"depth={args.depth}")
            out.write(sentinel + "\n")
            out.flush()
            print(sentinel, file=sys.stderr)
    except (EngineError, OSError) as e:
        print(f"FATAL: {e}", file=sys.stderr)
        sys.exit(3)
    finally:
        if eng is not None:
            eng.close()
    print(f"OK: wrote {len(fens)} rows + completion sentinel to {args.out}",
          file=sys.stderr)


if __name__ == '__main__':
    main()
