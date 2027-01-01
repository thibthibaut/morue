#!/usr/bin/env python3
"""Blocked/free passer sub-bucket analysis for the E5-a variant screen.

Classifies every dev position by passer status (my E5-a definition:
no enemy pawn ahead on same/adjacent files; no own pawn ahead on the
same file), scores all positions with four engines via --eval batch
mode, and reports MAE per sub-bucket per engine. Tests scout2 idea #3
(blocked/blockaded passers paid full bonus in E5-a).

Buckets:
  no_passer    - no passed pawn for either side
  free_only    - >=1 passer, every passer's stop square empty
  has_blocked  - >=1 passer whose stop square (directly ahead) is occupied
Cross-tab with piece count (<10 endgame vs rest).

Usage: uv run --with python-chess python this.py
"""
import subprocess
from concurrent.futures import ThreadPoolExecutor

import chess

ENGINES = {
    "main": "/tmp/morue-screen-ref/target/release/moruesec",
    "e5a": "/tmp/morue-screen-a1/target/release/moruesec",
    "e5a2": "/tmp/morue-screen-a2/target/release/moruesec",
    "e5a3": "/tmp/morue-screen-a3/target/release/moruesec",
}
TSV = "/tmp/sample_dev.tsv"
OUT = "/tmp/e5screen_scores.tsv"
JOBS = 8


def passer_status(board):
    """Return (n_passers, n_blocked) using the E5-a detection definition."""
    n_pass = n_blocked = 0
    for sq in chess.SQUARES:
        p = board.piece_at(sq)
        if not p or p.piece_type != chess.PAWN:
            continue
        f, r = chess.square_file(sq), chess.square_rank(sq)
        direction = 1 if p.color == chess.WHITE else -1
        passed = True
        rr = r + direction
        while 0 <= rr <= 7:
            for df in (-1, 0, 1):
                ff = f + df
                if 0 <= ff <= 7:
                    q = board.piece_at(chess.square(ff, rr))
                    if q and q.piece_type == chess.PAWN:
                        if q.color != p.color or df == 0:
                            passed = False
            rr += direction
        if passed:
            n_pass += 1
            stop = chess.square(f, r + direction)
            if 0 <= r + direction <= 7 and board.piece_at(stop) is not None:
                n_blocked += 1
    return n_pass, n_blocked


def eval_chunk(engine, fens):
    stdin = "\n".join(fens) + "\n"
    proc = subprocess.run([engine, "--eval"], input=stdin, capture_output=True,
                          text=True, timeout=600)
    out = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        out.append(None if line == "ERROR" else float(line))
    if len(out) != len(fens):
        raise RuntimeError(f"count mismatch {len(out)} vs {len(fens)}")
    return out


def main():
    rows = []
    with open(TSV) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2:
                rows.append((parts[0], int(parts[1])))
    n = len(rows)
    fens = [r[0] for r in rows]
    labels = [r[1] for r in rows]

    # classify
    statuses = []
    for fen in fens:
        board = chess.Board(fen + " 0 1" if len(fen.split()) == 4 else fen)
        np_, nb = passer_status(board)
        pc = sum(c.isalpha() for c in fen.split()[0])
        if np_ == 0:
            bucket = "no_passer"
        elif nb == 0:
            bucket = "free_only"
        else:
            bucket = "has_blocked"
        statuses.append((bucket, pc < 10, np_, nb))

    # score with all engines (sharded)
    k = JOBS
    chunks = [fens[i::k] for i in range(k)]
    scores = {}
    for name, engine in ENGINES.items():
        with ThreadPoolExecutor(max_workers=k) as ex:
            results = list(ex.map(lambda c: eval_chunk(engine, c), chunks))
        s = [None] * n
        for i in range(k):
            for j, v in enumerate(results[i]):
                s[i + j * k] = v
        scores[name] = s
        print(f"scored {name}", flush=True)

    with open(OUT, "w") as f:
        f.write("fen\tlabel\tbucket\tendgame\tn_pass\tn_blocked\t"
                + "\t".join(ENGINES) + "\n")
        for i in range(n):
            b, eg, np_, nb = statuses[i]
            f.write(f"{fens[i]}\t{labels[i]}\t{b}\t{int(eg)}\t{np_}\t{nb}\t"
                    + "\t".join(str(scores[name][i]) for name in ENGINES) + "\n")
    print(f"wrote {OUT}")

    # report
    def mae(name, pred):
        sel = [(scores[name][i], labels[i]) for i in range(n)
               if scores[name][i] is not None and pred(i)]
        if not sel:
            return None, 0
        return sum(abs(s - l) for s, l in sel) / len(sel), len(sel)

    buckets = {
        "no_passer": lambda i: statuses[i][0] == "no_passer",
        "free_only": lambda i: statuses[i][0] == "free_only",
        "has_blocked": lambda i: statuses[i][0] == "has_blocked",
        "endgame<10 & no_passer": lambda i: statuses[i][0] == "no_passer" and statuses[i][1],
        "endgame<10 & free_only": lambda i: statuses[i][0] == "free_only" and statuses[i][1],
        "endgame<10 & has_blocked": lambda i: statuses[i][0] == "has_blocked" and statuses[i][1],
        "endgame<10 (all)": lambda i: statuses[i][1],
    }
    print(f"\n{'bucket':28s} {'n':>6s} " + " ".join(f"{name:>8s}" for name in ENGINES)
          + "   (MAE cp; delta vs main in parentheses)")
    for bname, pred in buckets.items():
        vals = {}
        cnt = 0
        for name in ENGINES:
            m, c = mae(name, pred)
            vals[name] = m
            cnt = c
        if cnt == 0:
            continue
        base = vals["main"]
        cells = []
        for name in ENGINES:
            d = vals[name] - base
            cells.append(f"{vals[name]:8.1f}" if name == "main"
                         else f"{vals[name]:8.1f}")
        deltas = " ".join(f"{vals[name]-base:+7.1f}" for name in ENGINES if name != "main")
        print(f"{bname:28s} {cnt:6d} " + " ".join(cells) + f"   deltas: {deltas}")


if __name__ == "__main__":
    main()
