#!/usr/bin/env python3
"""G1 fixed-depth d6 driver for the E7b-T1 candidate (PRE-COMMITTED, NOT RUN).

Runs one fixed-depth search per suite line against one engine binary over
UCI and writes a RAW per-position log. Requires a new master CPU token
before any execution; this file is committed as suite tooling only.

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
bestmove, wall_s. One row per suite line, in suite order. Stdlib only;
deterministic given the engine binary. Exits non-zero on any timeout.
"""
import argparse
import os
import select
import subprocess
import sys
import time


class UciEngine:
    def __init__(self, path):
        self.proc = subprocess.Popen([path], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, bufsize=0)
        self._buf = b""
        self._send("uci")
        self._read_until("uciok")
        self._send("isready")
        self._read_until("readyok")

    def _send(self, line):
        self.proc.stdin.write((line + "\n").encode())
        self.proc.stdin.flush()

    def _read_until(self, prefix, timeout_s):
        lines = []
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            while b"\n" in self._buf:
                raw, self._buf = self._buf.split(b"\n", 1)
                line = raw.decode(errors="replace").strip()
                lines.append(line)
                if line.startswith(prefix):
                    return line, lines
            ready, _, _ = select.select([self.proc.stdout], [], [],
                                         max(0.0, deadline - time.time()))
            if not ready:
                break
            chunk = os.read(self.proc.stdout.fileno(), 4096)
            if not chunk:
                break
            self._buf += chunk
        raise TimeoutError(f"no line starting with {prefix!r} within {timeout_s}s")

    def new_game(self):
        self._send("ucinewgame")
        self._send("isready")
        self._read_until("readyok", 30)

    def search(self, fen, depth, timeout_s):
        self._send(f"position fen {fen}")
        self._send(f"go depth {depth}")
        bestmove, lines = self._read_until("bestmove", timeout_s)
        info = None
        for line in lines:
            if line.startswith("info depth"):
                info = line
        res = {"depth": None, "kind": None, "score": None, "nodes": None,
               "bestmove": bestmove.split()[1] if len(bestmove.split()) > 1 else "0000"}
        if info:
            parts = info.split()
            res["depth"] = int(parts[2])
            if parts[4] == "cp":
                res["kind"], res["score"] = "cp", int(parts[5])
            elif parts[4] == "mate":
                res["kind"], res["score"] = "mate", int(parts[5])
            if "nodes" in parts:
                res["nodes"] = int(parts[parts.index("nodes") + 1])
        return res

    def close(self):
        try:
            self._send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--engine', required=True)
    ap.add_argument('--suite', required=True)
    ap.add_argument('--depth', type=int, default=6)
    ap.add_argument('--out', required=True)
    ap.add_argument('--timeout', type=float, default=300.0)
    args = ap.parse_args()

    with open(args.suite) as fh:
        fens = [l.strip() for l in fh if l.strip()]
    eng = UciEngine(args.engine)
    n_err = 0
    try:
        with open(args.out, 'w') as out:
            out.write("fen\tdepth\tscore_kind\tscore\tnodes\tbestmove\twall_s\n")
            for i, fen in enumerate(fens):
                eng.new_game()
                t0 = time.time()
                try:
                    res = eng.search(fen, args.depth, args.timeout)
                    wall = time.time() - t0
                    out.write(f"{fen}\t{res['depth']}\t{res['kind']}\t{res['score']}"
                              f"\t{res['nodes']}\t{res['bestmove']}\t{wall:.6f}\n")
                except TimeoutError as e:
                    n_err += 1
                    out.write(f"{fen}\tERROR\t\t\t\t\t\n")
                    print(f"ERROR row {i}: {e}", file=sys.stderr)
                out.flush()
                if (i + 1) % 50 == 0:
                    print(f"  ... {i + 1}/{len(fens)}", file=sys.stderr, flush=True)
    finally:
        eng.close()
    print(f"wrote {len(fens)} rows ({n_err} errors) to {args.out}", file=sys.stderr)
    if n_err:
        sys.exit(2)


if __name__ == '__main__':
    main()
