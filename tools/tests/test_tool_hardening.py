#!/usr/bin/env python3
"""Synthetic regression tests for the PR #11 tooling-hardening revision.

ALL engines are inline stub scripts (no real morue/Stockfish, no dataset,
no cargo) — run with:
  uv run --with python-chess --with pytest pytest tools/tests/ -v

Covers each must-fix from the research-eval review (/tmp/e8review):
  1. batch output-length validation fails loudly; critical-first sampling;
     empty-diff guard; tolerant morue info parsing; bestmove-without-info
     error; ERROR rows mapped cleanly
  2. atomic writes (temp + os.replace) everywhere
  3. subprocess timeouts + returncode + stderr validation on batch and
     play/analyze paths
  4. ply-cap games recorded as adjudicated, never counted as real draws
  plus: process-group cleanup on parent kill, CLI path overrides,
  missing-suite warnings, SF configure failure cleanup, material label fix,
  consistent endgame definitions, decompose_eval drift exit code.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import chess
import chess.engine

import e8_common
from e8_common import ToolError
import loss_bench as lb
import eval_compare as ec
import decompose_eval as dec
import play_and_save as ps
import analyze_losses as al
import make_report as mr

START = chess.STARTING_FEN

# ------------------------------- stub engines -------------------------------

STUB_UCI = r'''#!/usr/bin/env python3
"""Synthetic UCI engine. Tracks the board from position commands and plays
the first legal move (sorted by uci). STUB_MODE env selects behavior:
  normal     python-chess-safe info line (with pv) + bestmove
  extrafield info line with EXTRA fields (seldepth) + bestmove   [raw parse test]
  malformed  extra-field info + bestmove 0000                     [raw parse test]
  noinfo     bestmove only, no info line                          [raw parse test]
  exit       stderr message + exit(3) on go
  hang       sleep 3600 on go
  badcfg     stderr + exit(4) on setoption
"""
import sys, os, time
import chess

MODE = os.environ.get("STUB_MODE", "normal")

def emit(s):
    sys.stdout.write(s + "\n")
    sys.stdout.flush()

board = chess.Board()
for raw in sys.stdin:
    line = raw.strip()
    if not line:
        continue
    if line == "uci":
        emit("id name stub")
        emit("option name Threads type spin default 1 min 1 max 1024")
        emit("option name Hash type spin default 16 min 1 max 1024")
        emit("option name UCI_LimitStrength type check default false")
        emit("option name UCI_Elo type spin default 1350 min 1350 max 2850")
        emit("uciok")
    elif line == "isready":
        emit("readyok")
    elif line.startswith("setoption"):
        if MODE == "badcfg":
            sys.stderr.write("stub cfg failure\n")
            sys.stderr.flush()
            sys.exit(4)
    elif line.startswith("position"):
        parts = line.split()
        if parts[1] == "startpos":
            board = chess.Board()
            moves = parts[2:]
        else:
            board = chess.Board(" ".join(parts[2:8]))
            moves = parts[8:]
        if moves and moves[0] == "moves":
            for m in moves[1:]:
                board.push_uci(m)
    elif line.startswith("go"):
        if MODE == "exit":
            sys.stderr.write("stub dying without bestmove\n")
            sys.stderr.flush()
            sys.exit(3)
        if MODE == "hang":
            time.sleep(3600)
        move = sorted(board.legal_moves, key=lambda m: m.uci())[0].uci()
        if MODE == "noinfo":
            emit(f"bestmove {move}")
        elif MODE == "malformed":
            emit("info depth 8 seldepth 99 score cp 7 nodes 123")
            emit("bestmove 0000")
        elif MODE == "extrafield":
            emit("info depth 8 seldepth 99 score cp 7 nodes 123")
            emit(f"bestmove {move}")
        else:
            emit(f"info depth 4 score cp 12 nodes 1000 pv {move}")
            emit(f"bestmove {move}")
    elif line == "quit":
        break
'''

STUB_EVAL = r'''#!/usr/bin/env python3
"""Synthetic morue --eval batch stub: one score per input line.
STUB_MODE: normal | truncate (drops row 2) | errorrow (ERROR on row 2) | badrc"""
import sys, os
MODE = os.environ.get("STUB_MODE", "normal")
n = 0
for raw in sys.stdin:
    line = raw.strip()
    if not line:
        continue
    n += 1
    if MODE == "badrc":
        sys.stderr.write("stub eval boom\n")
        sys.stderr.flush()
        sys.exit(5)
    if MODE == "truncate" and n == 2:
        continue
    if MODE == "errorrow" and n == 2:
        print("ERROR", flush=True)
        continue
    print(str(100 + n), flush=True)
'''

STUB_SF_EVAL = r'''#!/usr/bin/env python3
"""Synthetic Stockfish `eval` stub.
STUB_MODE: normal (+0.40) | incheck (none (in check)) | short (no line) | badrc"""
import sys, os
MODE = os.environ.get("STUB_MODE", "normal")
for raw in sys.stdin:
    line = raw.strip()
    if line.startswith("position"):
        continue
    if line == "eval":
        if MODE == "badrc":
            sys.stderr.write("sf stub boom\n")
            sys.stderr.flush()
            sys.exit(6)
        if MODE == "incheck":
            print("Final evaluation: none (in check)", flush=True)
        elif MODE == "short":
            pass
        else:
            print("Final evaluation      +0.40 (white side)", flush=True)
        print(flush=True)
    elif line == "quit":
        break
'''


def write_stub(tmp_path, name, content):
    p = tmp_path / name
    p.write_text(content)
    p.chmod(0o755)
    return str(p)


@pytest.fixture
def uci_stub(tmp_path):
    return write_stub(tmp_path, "stub_uci.py", STUB_UCI)


@pytest.fixture
def eval_stub(tmp_path):
    return write_stub(tmp_path, "stub_eval.py", STUB_EVAL)


@pytest.fixture
def sf_eval_stub(tmp_path):
    return write_stub(tmp_path, "stub_sf_eval.py", STUB_SF_EVAL)


def make_fens(n, seed=1234):
    """n distinct, non-terminal FENs via seeded random playouts."""
    import random
    rng = random.Random(seed)
    fens, seen = [], set()
    while len(fens) < n:
        b = chess.Board()
        for _ in range(rng.randint(2, 14)):
            moves = list(b.legal_moves)
            if not moves:
                break
            b.push(rng.choice(moves))
        if b.is_game_over(claim_draw=True):
            continue
        f = b.fen()
        if f not in seen:
            seen.add(f)
            fens.append(f)
    return fens


# ------------------------------- e8_common ----------------------------------

def test_validate_batch_lengths_loud():
    e8_common.validate_batch_lengths("x", 3, 3)  # ok
    with pytest.raises(ToolError, match="output length 2 != input length 3"):
        e8_common.validate_batch_lengths("x", 3, 2)


def test_parse_morue_info_line_tolerant():
    p = e8_common.parse_morue_info_line("info depth 8 seldepth 99 score cp 7 nodes 123 hashfull 10")
    assert p == {"depth": 8, "cp": 7, "mate": None, "nodes": 123}
    p = e8_common.parse_morue_info_line("info depth 5 score mate -3 nodes 99 pv e2e4")
    assert p["mate"] == -3 and p["cp"] is None and p["nodes"] == 99
    assert e8_common.parse_morue_info_line("bestmove e2e4") is None
    assert e8_common.parse_morue_info_line("info depth 4") is None  # no score/nodes


def test_atomic_writes(tmp_path):
    p = tmp_path / "out.json"
    e8_common.atomic_write_json(p, {"a": 1})
    assert json.loads(p.read_text()) == {"a": 1}
    assert not list(tmp_path.glob(".*.tmp.*"))  # no temp leftovers
    # failed replace leaves the original intact and cleans the temp file
    orig = p.read_text()
    real_replace = os.replace
    def boom(a, b):
        raise OSError("simulated replace failure")
    os.replace = boom
    try:
        with pytest.raises(OSError):
            e8_common.atomic_write_text(p, "new content")
    finally:
        os.replace = real_replace
    assert p.read_text() == orig
    assert not list(tmp_path.glob(".*.tmp.*"))


def test_run_checked_timeout():
    t0 = time.perf_counter()
    with pytest.raises(ToolError, match="timeout"):
        e8_common.run_checked([sys.executable, "-c", "import time; time.sleep(30)"],
                              timeout=1.0, name="sleeper")
    assert time.perf_counter() - t0 < 10


def test_run_checked_bad_returncode_and_stderr():
    with pytest.raises(ToolError, match="exit code 3"):
        e8_common.run_checked([sys.executable, "-c",
                               "import sys; sys.stderr.write('boom\\n'); sys.exit(3)"],
                              name="failer")
    with pytest.raises(ToolError, match="unexpected stderr"):
        e8_common.run_checked([sys.executable, "-c", "import sys; sys.stderr.write('warn\\n')"],
                              name="noisy")


def test_run_checked_defensive_getattr(monkeypatch):
    """Review-driver stubs return result objects with ONLY .stdout."""
    class FakeRes:
        def __init__(self, stdout):
            self.stdout = stdout
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: FakeRes("100\n200\n"))
    res = e8_common.run_checked(["whatever"], input_text="x", name="fake")
    assert res.stdout == "100\n200\n"


def test_process_group_cleanup_on_parent_kill():
    import signal as _signal
    proc = e8_common.spawn_managed([sys.executable, "-c", "import time; time.sleep(60)"])
    assert proc in e8_common.active_processes()
    e8_common._cleanup_registered()  # simulates parent kill / atexit
    rc = proc.wait(timeout=10)  # reap; SIGKILL was delivered to the process group
    assert rc == -_signal.SIGKILL
    assert e8_common.active_processes() == []


def test_watchdog_fires():
    t0 = time.perf_counter()
    with pytest.raises(ToolError, match="watchdog timeout"):
        with e8_common.watchdog(1):
            time.sleep(5)
    assert time.perf_counter() - t0 < 4


def test_critical_first_sample():
    fens = make_fens(35)
    crit = fens[30:]
    out = e8_common.critical_first_sample(fens, crit, 10)
    assert len(out) == 10
    assert all(f in out for f in crit)  # every critical FEN always kept
    # no sampling needed -> original order preserved
    assert e8_common.critical_first_sample(fens, crit, 100) == fens
    # exactly n criticals -> all kept, no rest
    assert e8_common.critical_first_sample(fens, crit, 5) == crit
    # MORE criticals than n -> LOUD ToolError, never silent crit[:n]
    # (re-review fix: old code returned crit[:n] while claiming all kept)
    with pytest.raises(ToolError, match="critical FENs exceed n=3"):
        e8_common.critical_first_sample(fens, crit, 3)
    with pytest.raises(ToolError, match="--n 5"):
        e8_common.critical_first_sample(fens, crit, 4)


def test_eval_compare_crit_overflow_loud(tmp_path, monkeypatch):
    """main-level: more criticals than --n must raise ToolError (never silently
    drop criticals while claiming all kept)."""
    fens = make_fens(35)
    loss = tmp_path / "loss.fen"
    crit = tmp_path / "crit.fen"
    loss.write_text("\n".join(fens[:23]) + "\n")
    crit.write_text("\n".join(fens[23:]) + "\n")  # 12 criticals
    monkeypatch.setattr(ec, "morue_static_batch", lambda fs: [100] * len(fs))
    monkeypatch.setattr(ec, "sf_static_batch", lambda fs, chunk=40: [40] * len(fs))
    with pytest.raises(ToolError, match="critical FENs exceed n=10"):
        ec.main(["--positions", str(loss), str(crit), "--out", str(tmp_path / "o"),
                 "--n", "10"])
    # re-run with n >= #criticals works and keeps all 12
    ec.main(["--positions", str(loss), str(crit), "--out", str(tmp_path / "o"),
             "--n", "12"])
    data = json.loads((tmp_path / "o" / "eval_compare.json").read_text())
    assert data["n"] == 12
    assert sorted(data["critical_fens_kept"]) == sorted(fens[23:])


# ------------------------------- loss_bench raw search -------------------------------

def test_morue_search_raw_tolerates_extra_fields(uci_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "extrafield")
    r = lb.morue_search_raw(uci_stub, START, 4, 5.0)
    assert r["error"] is None
    assert r["score_cp"] == 7 and r["nodes"] == 123 and r["achieved_depth"] == 8
    assert r["move"] is not None and r["move"] != "0000"


def test_morue_search_raw_null_bestmove_flagged(uci_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "malformed")
    r = lb.morue_search_raw(uci_stub, START, 4, 5.0)
    assert r["error"] == "null_bestmove_on_nonterminal"
    assert r["move"] is None
    assert r["score_cp"] == 7  # info still parsed tolerantly


def test_morue_search_raw_bestmove_without_info(uci_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "noinfo")
    r = lb.morue_search_raw(uci_stub, START, 4, 5.0)
    assert r["error"] == "bestmove_without_parsed_info"
    assert r["move"] is not None


def test_morue_search_raw_exit_records_returncode_stderr(uci_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "exit")
    r = lb.morue_search_raw(uci_stub, START, 4, 5.0)
    assert r["error"] == "exited_without_bestmove"
    assert r["returncode"] == 3
    assert "dying" in r["stderr_tail"]


def test_morue_search_raw_hang_watchdog(uci_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "hang")
    t0 = time.perf_counter()
    r = lb.morue_search_raw(uci_stub, START, 4, 1.0, watchdog_margin_s=2)
    assert time.perf_counter() - t0 < 20
    assert r["error"] == "timeout_no_bestmove"
    assert r["capped"] is True


def test_loss_bench_static_batch_delegates_validated(eval_stub, monkeypatch):
    fens = [START, START, START]
    monkeypatch.setenv("STUB_MODE", "normal")
    assert list(lb.morue_static_batch(eval_stub, fens)) == [101, 102, 103]
    monkeypatch.setenv("STUB_MODE", "truncate")
    with pytest.raises(ToolError):
        lb.morue_static_batch(eval_stub, fens)


def test_sf_search_fresh_with_stub(uci_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "normal")
    r = lb.sf_search_fresh(uci_stub, START, 4, 5.0)
    assert r["error"] is None, r
    assert r["move"] is not None
    assert r["returncode"] == 0
    assert r["achieved_depth"] == 4
    sc = r["score_cp"]
    assert sc == 12


def test_sf_search_fresh_hang(uci_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "hang")
    t0 = time.perf_counter()
    r = lb.sf_search_fresh(uci_stub, START, 4, 1.0, watchdog_margin_s=2)
    assert time.perf_counter() - t0 < 30
    assert r["error"] is not None and "watchdog" in r["error"]
    assert r["capped"] is True


def test_loss_bench_write_outputs_atomic_schema(tmp_path):
    row = {"fen": START, "terminal": False, "side_to_move": "white", "in_check": False,
           "depth_requested": 4, "morue_move": "e2e4", "morue_score_cp": 20,
           "morue_nodes": 100, "morue_achieved_depth": 4, "morue_wall_s": 0.1,
           "morue_capped": False, "morue_deterministic": True, "morue_error": None,
           "morue_returncode": 0, "sf_move": "e2e4", "sf_score_cp": 20, "sf_nodes": 100,
           "sf_achieved_depth": 4, "sf_wall_s": 0.1, "sf_capped": False,
           "sf_deterministic": True, "sf_error": None, "sf_returncode": 0,
           "move_agree": True, "score_diff_cp": 0, "morue_static_cp": 15,
           "sf_static_cp": 14, "static_diff_cp": 1}
    agg = lb.write_outputs(tmp_path, [row], [4], {"complete": False})
    assert "per_depth" in agg and "4" in agg["per_depth"]
    csv_text = (tmp_path / "loss_bench.csv").read_text()
    assert "morue_returncode" in csv_text.splitlines()[0]
    assert "sf_error" in csv_text.splitlines()[0]
    data = json.loads((tmp_path / "loss_bench.json").read_text())
    assert set(data.keys()) == {"metadata", "aggregates", "rows"}
    assert (tmp_path / "README.md").exists()
    assert not list(tmp_path.glob(".*.tmp.*"))


# ------------------------------- static eval batches -------------------------------

def test_morue_static_batch_error_rows_mapped(eval_stub, monkeypatch, capsys):
    fens = make_fens(3)
    monkeypatch.setenv("STUB_MODE", "errorrow")
    scores = e8_common.morue_static_batch(eval_stub, fens)
    assert len(scores) == 3
    assert scores[0] == 101 and scores[1] is None and scores[2] == 103
    assert scores.errors == [fens[1]]
    assert "WARNING" in capsys.readouterr().err


def test_morue_static_batch_bad_returncode(eval_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "badrc")
    with pytest.raises(ToolError, match="exit code 5"):
        e8_common.morue_static_batch(eval_stub, [START])


def test_sf_static_batch_modes(sf_eval_stub, monkeypatch, capsys):
    monkeypatch.setenv("STUB_MODE", "normal")
    scores = e8_common.sf_static_batch(sf_eval_stub, [START, START])
    assert list(scores) == [40, 40]
    # in-check FEN: legitimate None, recorded in .in_check, NOT .errors
    check_fen = "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"
    assert chess.Board(check_fen).is_check()
    monkeypatch.setenv("STUB_MODE", "incheck")
    scores = e8_common.sf_static_batch(sf_eval_stub, [check_fen])
    assert scores[0] is None
    assert scores.in_check == [check_fen] and scores.errors == []
    # missing line on a non-check FEN: hard error, loudly warned
    monkeypatch.setenv("STUB_MODE", "short")
    scores = e8_common.sf_static_batch(sf_eval_stub, [START])
    assert scores[0] is None
    assert scores.errors == [START]
    assert "WARNING" in capsys.readouterr().err
    # bad returncode -> loud ToolError
    monkeypatch.setenv("STUB_MODE", "badrc")
    with pytest.raises(ToolError, match="exit code 6"):
        e8_common.sf_static_batch(sf_eval_stub, [START])


# ------------------------------- eval_compare main -------------------------------

def test_eval_compare_critical_first_sampling_and_loud_failures(tmp_path, monkeypatch):
    fens = make_fens(35)
    loss = tmp_path / "loss.fen"
    crit = tmp_path / "crit.fen"
    loss.write_text("\n".join(fens[:30]) + "\n")
    crit.write_text("\n".join(fens[30:]) + "\n")
    out = tmp_path / "out"

    monkeypatch.setattr(ec, "morue_static_batch", lambda fs: [100] * len(fs))
    monkeypatch.setattr(ec, "sf_static_batch", lambda fs, chunk=40: [40] * len(fs))
    ec.main(["--positions", str(loss), str(crit), "--out", str(out), "--n", "10",
             "--morue", "/x/morue", "--sf", "/y/sf"])
    data = json.loads((out / "eval_compare.json").read_text())
    assert data["n"] == 10
    assert data["n_input"] == 35
    assert sorted(data["critical_fens_kept"]) == sorted(fens[30:])  # all 5 criticals kept
    assert data["rows"][0]["diff_cp"] == 60
    assert ec.MORUE == "/x/morue" and ec.SF == "/y/sf"  # CLI path overrides
    assert not list(out.glob(".*.tmp.*"))

    # truncated batch (monkeypatched short) must fail LOUDLY, not silently drop rows
    monkeypatch.setattr(ec, "morue_static_batch", lambda fs: [100] * (len(fs) - 3))
    with pytest.raises(ToolError, match="output length"):
        ec.main(["--positions", str(loss), str(crit), "--out", str(out), "--n", "10"])

    # all-None batches -> empty diffs guarded with ToolError, not ZeroDivisionError
    monkeypatch.setattr(ec, "morue_static_batch", lambda fs: [None] * len(fs))
    monkeypatch.setattr(ec, "sf_static_batch", lambda fs, chunk=40: [None] * len(fs))
    with pytest.raises(ToolError, match="zero comparable rows"):
        ec.main(["--positions", str(loss), str(crit), "--out", str(out), "--n", "10"])


# ------------------------------- play_and_save -------------------------------

def test_play_game_ply_cap_adjudicated_not_draw(uci_stub, tmp_path, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "normal")
    r = ps.play_game(uci_stub, uci_stub, START, True, 1800, 50, 4, 0, tmp_path, "test")
    assert r["termination"] == "ply_cap_adjudicated"
    assert r["adjudicated"] is True
    assert r["morue_result"] == "adjudicated"  # NEVER "draw"
    assert r["result"] == "*"
    assert r["plies"] == 4
    pgn = Path(r["pgn"]).read_text()
    assert 'Result "*"' in pgn
    assert "ply cap" in pgn and "Termination" in pgn
    s = ps.summarize_results([r])
    assert s["adjudicated"] == 1 and s["draw"] == 0 and s["error"] == 0
    assert e8_common.active_engines() == []
    assert e8_common.active_processes() == []
    assert not list(tmp_path.glob(".*.tmp.*"))
    # engine cleanup validated and recorded
    assert r["engine_cleanup"]["morue"]["returncode"] == 0
    assert r["engine_cleanup"]["sf"]["returncode"] == 0


def test_play_game_engine_exit_error_and_cleanup(uci_stub, tmp_path, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "exit")
    r = ps.play_game(uci_stub, uci_stub, START, True, 1800, 50, 6, 0, tmp_path, "test")
    assert "error" in r
    assert r["termination"] == "engine_error"
    assert r["morue_result"] == "error"
    assert e8_common.active_engines() == []
    assert e8_common.active_processes() == []


def test_play_game_sf_configure_failure_cleanup(uci_stub, tmp_path, monkeypatch):
    """SF stub dies on setoption -> configure failure must clean up BOTH engines."""
    monkeypatch.setenv("STUB_MODE", "normal")
    bad = write_stub(tmp_path, "stub_badcfg.py",
                     STUB_UCI.replace('MODE = os.environ.get("STUB_MODE", "normal")',
                                      'MODE = "badcfg"'))
    r = ps.play_game(uci_stub, bad, START, True, 1800, 50, 6, 0, tmp_path, "test")
    assert "error" in r and "configure" in r["error"].lower()
    assert r["termination"] == "engine_error"
    assert e8_common.active_engines() == []
    assert e8_common.active_processes() == []


def test_play_and_save_main_missing_suite_warns(tmp_path, capsys):
    with pytest.raises(ToolError, match="no games planned"):
        ps.main(["--book-exits", "/nonexistent/book.fen", "--book-games", "2",
                 "--endgame-games", "0", "--out", str(tmp_path)])
    err = capsys.readouterr().err
    assert "WARNING" in err and "missing" in err


# ------------------------------- UCIEngine -------------------------------

def test_uci_engine_play_analyse_close(uci_stub, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "normal")
    eng = e8_common.UCIEngine(uci_stub, name="t", timeout=10)
    board = chess.Board()
    res = eng.play(board, chess.engine.Limit(time=1), watchdog_s=5)
    assert res.move in board.legal_moves
    info = eng.analyse(board, chess.engine.Limit(depth=4), watchdog_s=5)
    assert info.get("depth") == 4 and info.get("nodes") == 1000
    sc = info["score"].pov(chess.WHITE)
    val = sc.cp() if callable(getattr(sc, "cp", None)) else sc.cp
    assert val == 12
    cleanup = eng.close()
    assert cleanup["returncode"] == 0
    assert cleanup["stderr_tail"] == ""
    assert e8_common.active_engines() == []


def test_uci_engine_configure_failure_kills_process(uci_stub, tmp_path, monkeypatch):
    bad = write_stub(tmp_path, "stub_badcfg2.py",
                     STUB_UCI.replace('MODE = os.environ.get("STUB_MODE", "normal")',
                                      'MODE = "badcfg"'))
    eng = e8_common.UCIEngine(bad, name="t", timeout=10)
    with pytest.raises(Exception):
        eng.configure({"UCI_LimitStrength": True})
    # process group killed on configure failure (returncode future resolves to
    # the kill signal once python-chess's loop reaps the child)
    rc = eng.engine.returncode.result(timeout=10)
    assert rc is not None and rc != 0
    eng.close()
    assert e8_common.active_engines() == []


# ------------------------------- analyze_losses / make_report -------------------------------

def test_material_label_renamed_and_helper_semantics():
    src = (TOOLS / "analyze_losses.py").read_text()
    assert "material_captured_by_morue_move_cp" in src
    assert '"material_lost_immediately"' not in src  # old misleading key gone
    # helper: material removed from the board BY the move (captures), not losses
    b = chess.Board("4k3/8/8/8/8/8/p7/R3K3 w - - 0 1")  # white Ra1 can capture pawn a2
    assert al.material_captured_by_move(b, "a1a2") == 100
    assert al.material_captured_by_move(b, "e1d1") == 0


def test_endgame_definition_consistent_across_tools():
    # 4 rooks (npm 2000), 9 pieces, no queens: OLD make_report rule said NOT
    # endgame (pieces>8 and npm>1600); canonical rule (npm<=2400) says endgame.
    fen = "r3r1k1/8/8/8/8/8/PPP5/K2R3R w - - 0 1"
    b = chess.Board(fen)
    assert e8_common.non_pawn_material(b) == 2000
    assert len(b.piece_map()) == 9
    assert not (9 <= 8 or (0 == 0 and 2000 <= 1600))  # old rule disagrees (documenting the fix)
    assert e8_common.is_endgame(b) is True
    assert ec.features(b)["phase"] == "endgame"
    crit = {"fen": fen, "morue_move": "d1d2", "pieces": 9, "non_pawn_material": 2000,
            "queens": 0, "static_diff_cp": 10, "swing_cp": 150, "morue_wall_s": 0.1,
            "morue_static_cp": 20, "sf_static_cp": 10, "confirm": None}
    cls, notes, lost = mr.classify(crit, 0.15)
    assert "endgame" in cls
    # startpos is a middlegame everywhere
    sb = chess.Board()
    assert e8_common.is_endgame(sb) is False
    assert ec.features(sb)["phase"] == "middlegame"


def test_cli_path_overrides_present():
    for name in ("analyze_losses.py", "loss_bench.py", "eval_compare.py", "play_and_save.py"):
        src = (TOOLS / name).read_text()
        assert "--morue" in src, name
    assert "--sf" in (TOOLS / "analyze_losses.py").read_text()
    assert "--stockfish" in (TOOLS / "play_and_save.py").read_text()


# ------------------------------- decompose_eval -------------------------------

def test_decompose_drift_and_error_exit_codes(monkeypatch, capsys):
    class FakeRes:  # only .stdout, like the review driver's stubs
        def __init__(self, stdout):
            self.stdout = stdout

    def fake_with(stdout):
        return lambda cmd, **kw: FakeRes(stdout)

    total = dec.decompose(chess.Board(START))["total"]
    monkeypatch.setattr(dec.subprocess, "run", fake_with(f"{total}\n"))
    assert dec.main([START]) == 0  # replica matches binary
    monkeypatch.setattr(dec.subprocess, "run", fake_with(f"{total + 12345}\n"))
    assert dec.main([START]) == 1  # drift -> nonzero exit
    monkeypatch.setattr(dec.subprocess, "run", fake_with("ERROR\n"))
    assert dec.main([START]) == 2  # ERROR row mapped cleanly, no crash
    assert "ERROR row" in capsys.readouterr().out
    monkeypatch.setattr(dec.subprocess, "run", fake_with(""))  # 0 lines for 1 fen
    with pytest.raises(ToolError, match="output length"):
        dec.main([START])


# ------------------------------- make_report join -------------------------------

def _synthetic_rep(game_idx):
    return {"game_idx": game_idx, "suite": "book", "sf_elo": 1800, "morue_white": True,
            "result": "0-1", "plies": 40, "pgn": "x.pgn", "start_fen": START,
            "max_swing_cp": 150, "n_morue_plies_scanned": 3,
            "critical": None, "critical_is_max_swing_fallback": False}


def test_make_report_missing_game_idx_toolerror(tmp_path):
    """Re-review fix: raw KeyError on the results.json join is wrapped in a
    clear ToolError (report idx absent, report missing key, results missing key)."""
    games = tmp_path / "games"
    ana = tmp_path / "analysis"
    games.mkdir()
    ana.mkdir()
    results = [{"game_idx": 0, "suite": "book", "sf_elo": 1800, "morue_white": True,
                "result": "0-1", "fen": START, "plies": 40, "pgn": "x.pgn"}]
    (games / "results.json").write_text(json.dumps(results))

    # 1) report references a game_idx absent from results.json
    (ana / "analysis.json").write_text(json.dumps([_synthetic_rep(99)]))
    with pytest.raises(ToolError, match="game_idx 99 not found"):
        mr.main(["--games", str(games), "--analysis", str(ana)])

    # 2) report entry missing the game_idx key entirely
    bad = _synthetic_rep(0)
    del bad["game_idx"]
    (ana / "analysis.json").write_text(json.dumps([bad]))
    with pytest.raises(ToolError, match="report entry.*missing 'game_idx'"):
        mr.main(["--games", str(games), "--analysis", str(ana)])

    # 3) results.json entry missing game_idx
    (games / "results.json").write_text(json.dumps([{"suite": "book"}]))
    (ana / "analysis.json").write_text(json.dumps([_synthetic_rep(0)]))
    with pytest.raises(ToolError, match="results.json is missing 'game_idx'"):
        mr.main(["--games", str(games), "--analysis", str(ana)])

    # 4) matching join still works end-to-end (critical=None -> skipped row)
    (games / "results.json").write_text(json.dumps(results))
    (ana / "analysis.json").write_text(json.dumps([_synthetic_rep(0)]))
    mr.main(["--games", str(games), "--analysis", str(ana)])
    assert (ana / "losses.md").exists()
    assert (ana / "analysis_classified.json").exists()
    assert not list(ana.glob(".*.tmp.*"))  # atomic writes preserved
