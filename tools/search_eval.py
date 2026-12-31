#!/usr/bin/env python3
"""Search-based evaluation measurement for morue, driven over UCI.

No engine changes needed: morue already prints "info depth D score cp S
nodes N" + "bestmove" per finished search, and clears the TT on
ucinewgame. This script drives that interface.

Subcommands:
  mae   Search-eval MAE: run a fixed-movetime search per position and
        compare the root score against lichess cloud-eval cp labels
        (the "medium loop" between static MAE and full games).
        Scores are side-to-move perspective in negamax; they are
        negated when Black is to move to compare against White-
        perspective labels. Mate scores are skipped and counted.
  bench Nodes-to-depth benchmark: fixed position suite, run at a fixed
        movetime (or fixed depth), print depth/nodes/nps per position.
        This is the fast metric for search-side HL experiments.

Usage:
  uv run --with python-chess tools/search_eval.py mae --engine target/release/moruesec \
      --tsv sample_dev.tsv --limit 2000 --movetime 50
  uv run --with python-chess tools/search_eval.py bench --engine target/release/moruesec --movetime 100

Only stdlib + python-chess (for FEN turn parsing) are used.
"""

import argparse
import math
import subprocess
import sys
import time

import chess

BENCH_POSITIONS = [
    ("startpos", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"),
    ("kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"),
    ("bookexit1", "rnbqk1nr/pp3ppp/4p3/2bp4/P2N4/2N5/1PP1PPPP/R1BQKB1R w KQkq - 0 1"),
    ("bookexit2", "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 1"),
    ("krk", "1R6/8/8/8/8/7k/4K3/8 w - - 0 1"),
    ("pawn_endgame", "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"),
    ("tactical", "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQ1RK1 w kq - 0 1"),
]


class UciEngine:
    """Minimal blocking UCI driver for morue.

    Uses unbuffered binary pipes + select: mixing select with Python's
    buffered text reader deadlocks (the buffer holds lines while select
    waits on the drained fd)."""

    def __init__(self, path):
        import os
        self._os = os
        self.proc = subprocess.Popen(
            [path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0,
        )
        self._buf = b""
        self._send("uci")
        self._read_until("uciok")
        self._send("isready")
        self._read_until("readyok")

    def _send(self, line):
        self.proc.stdin.write((line + "\n").encode())
        self.proc.stdin.flush()

    def _read_until(self, prefix, timeout_s=30):
        """Read lines until one starts with prefix; return (line, all_lines)."""
        import select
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
            chunk = self._os.read(self.proc.stdout.fileno(), 4096)
            if not chunk:
                break
            self._buf += chunk
        raise TimeoutError(f"no line starting with {prefix!r} within {timeout_s}s")

    def new_game(self):
        self._send("ucinewgame")
        self._send("isready")
        self._read_until("readyok")

    def search(self, fen, movetime_ms=None, depth=None, timeout_s=30):
        """Run one search; return dict(depth, score_cp, mate, nodes, bestmove).
        score_cp is None when the score is a mate score."""
        self._send(f"position fen {fen}")
        if depth is not None:
            self._send(f"go depth {depth}")
        else:
            self._send(f"go movetime {movetime_ms}")
        timeout = timeout_s if depth is not None else movetime_ms / 1000 + 10
        bestmove, lines = self._read_until("bestmove", timeout_s=timeout)
        info = None
        for line in lines:
            if line.startswith("info depth"):
                info = line
        result = {"bestmove": bestmove.split()[1] if len(bestmove.split()) > 1 else None,
                  "depth": None, "score_cp": None, "mate": None, "nodes": None,
                  "info": info}
        if info:
            parts = info.split()
            # info depth D score cp S nodes N   |   info depth D score mate M nodes N
            result["depth"] = int(parts[2])
            if parts[4] == "cp":
                result["score_cp"] = int(parts[5])
            elif parts[4] == "mate":
                result["mate"] = int(parts[5])
            if "nodes" in parts:
                result["nodes"] = int(parts[parts.index("nodes") + 1])
        return result

    def close(self):
        try:
            self._send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def norm_fen(line):
    line = line.strip()
    if len(line.split()) == 4:
        line += " 0 1"
    return line


def pearson(x, y):
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y))
    vx = sum((a - mx) ** 2 for a in x)
    vy = sum((b - my) ** 2 for b in y)
    return cov / math.sqrt(vx * vy) if vx > 0 and vy > 0 else float("nan")


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def cmd_mae(args):
    rows = []
    with open(args.tsv) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2:
                rows.append((norm_fen(parts[0]), int(parts[1])))
            else:  # plain FEN file: no labels, just collect scores
                rows.append((norm_fen(parts[0]), None))
    if args.limit:
        rows = rows[: args.limit]
    eng = UciEngine(args.engine)
    ours, labels, depths, mates = [], [], [], 0
    t0 = time.time()
    try:
        for i, (fen, label) in enumerate(rows):
            if not args.no_reset:
                eng.new_game()
            res = eng.search(fen, movetime_ms=args.movetime)
            if res["mate"] is not None or res["score_cp"] is None:
                mates += 1
                continue
            board = chess.Board(fen)
            score = res["score_cp"] if board.turn == chess.WHITE else -res["score_cp"]
            ours.append(score)
            depths.append(res["depth"])
            if label is not None:
                labels.append(label)
            if (i + 1) % 200 == 0:
                print(f"  ... {i + 1}/{len(rows)} positions "
                      f"({time.time() - t0:.0f}s)", flush=True)
    finally:
        eng.close()
    n = len(ours)
    mode = "no-reset" if args.no_reset else "reset-per-position"
    print(f"\n=== search-eval over {n} positions "
          f"({mates} mate-scored skipped) @ {args.movetime}ms [{mode}] ===")
    if labels and len(labels) == n:
        mae = sum(abs(o - l) for o, l in zip(ours, labels)) / n
        dec = [(o, l) for o, l in zip(ours, labels) if abs(l) >= 100]
        agree = sum(1 for o, l in dec if (o > 0) == (l > 0)) / len(dec) if dec else float("nan")
        print(f"MAE: {mae:.1f} cp   Spearman: {pearson(ranks(ours), ranks(labels)):.3f}"
              f"   sign agreement (|label|>=100, n={len(dec)}): {agree:.3f}")
    if depths:
        print(f"depth reached: mean {sum(depths)/len(depths):.1f} "
              f"min {min(depths)} max {max(depths)}")
    print(f"wall time: {time.time() - t0:.0f}s")


def cmd_bench(args):
    eng = UciEngine(args.engine)
    print(f"{'position':14s} {'depth':>5s} {'nodes':>8s} {'nps':>8s} "
          f"{'score':>8s} {'time':>6s}  bestmove")
    try:
        for name, fen in BENCH_POSITIONS:
            eng.new_game()
            t0 = time.time()
            if args.depth:
                res = eng.search(fen, depth=args.depth, timeout_s=60)
            else:
                res = eng.search(fen, movetime_ms=args.movetime)
            dt = time.time() - t0
            nodes = res["nodes"] or 0
            nps = int(nodes / dt) if dt > 0 else 0
            score = (f"mate{res['mate']}" if res["mate"] is not None
                     else f"cp{res['score_cp']}")
            print(f"{name:14s} {res['depth']!s:>5s} {nodes:8d} {nps:8d} "
                  f"{score:>8s} {dt:5.2f}s  {res['bestmove']}", flush=True)
    finally:
        eng.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("mae", "bench"):
        p = sub.add_parser(name)
        p.add_argument("--engine", required=True)
        p.add_argument("--movetime", type=int, default=100)
        if name == "mae":
            p.add_argument("--tsv", required=True, help="fen\tcp per line (or plain FENs)")
            p.add_argument("--limit", type=int, default=0)
            p.add_argument("--no-reset", action="store_true",
                           help="skip ucinewgame between positions: TT and any learned "
                                "tables (e.g. corrhist) carry over. Measures cross-position "
                                "persistence; NOT comparable to the standard reset run.")
        else:
            p.add_argument("--depth", type=int, default=0,
                           help="fixed depth instead of movetime")
    args = parser.parse_args()
    if args.cmd == "mae":
        cmd_mae(args)
    else:
        cmd_bench(args)


if __name__ == "__main__":
    main()
