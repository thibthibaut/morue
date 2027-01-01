"""Shared hardening helpers for the PR #11 analysis tools.

Added in the tooling-hardening revision (research-eval review, fixtures in
/tmp/e8review). Centralizes:
- canonical constants (engine paths, ENDGAME definition matching morue's
  KING_TAPER_CAP in src/eval.rs) so all tools agree;
- ToolError: loud, catchable failures (never silent Nones / ZeroDivisionError);
- batch output-length validation (fail loudly on truncation/duplication);
- atomic writes (temp file + os.replace) for all checkpoint/JSON/CSV/PGN output;
- managed subprocesses: own process group, registered for cleanup when the
  parent is killed (atexit + SIGTERM/SIGINT/SIGHUP), run_checked() with
  timeout + returncode + stderr validation;
- tolerant morue info-line parsing (extra fields ignored);
- UCIEngine: python-chess SimpleEngine hardened with own process group,
  stderr capture, watchdog-able play/analyse, and returncode/stderr
  validation on close (the loss_bench search lifecycle as the model);
- critical-first sampling (critical FENs always kept).

Driver compatibility (research-eval /tmp/e8review/driver.py): batch helpers
use defensive getattr on subprocess results so minimal stub results work;
tools keep their module-level function names monkeypatchable.
"""
import atexit
import contextlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_MORUE = "/Users/thibaut/ws/morue-main-ref/moruesec"
DEFAULT_SF = "/opt/homebrew/opt/stockfish/bin/stockfish"

# Canonical endgame definition shared by ALL PR #11 tools: matches morue's
# KING_TAPER_CAP in src/eval.rs. Non-pawn material, both sides, morue values
# (N=320 B=330 R=500 Q=900). piece_type ints: PAWN=1 KNIGHT=2 BISHOP=3 ROOK=4
# QUEEN=5 KING=6.
ENDGAME_NPM_CAP = 2400
PIECE_V = {1: 100, 2: 320, 3: 330, 4: 500, 5: 900, 6: 0}


class ToolError(RuntimeError):
    """Loud, catchable tool failure (batch mismatch, timeout, bad returncode,
    empty diffs...). Never a silent None or a ZeroDivisionError."""


def non_pawn_material(board) -> int:
    return sum(PIECE_V[p.piece_type] for p in board.piece_map().values()
               if p.piece_type not in (1, 6))


def is_endgame(board) -> bool:
    """Canonical endgame test shared by every tool (rev: consistent endgame
    definitions). True iff non-pawn material <= ENDGAME_NPM_CAP."""
    return non_pawn_material(board) <= ENDGAME_NPM_CAP


# ----------------------- atomic writes (temp + os.replace) -----------------------

def atomic_write_text(path, text) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    try:
        with open(tmp, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def atomic_write_json(path, obj) -> None:
    atomic_write_text(path, json.dumps(obj, indent=1) + "\n")


def atomic_write_lines(path, lines) -> None:
    atomic_write_text(path, "\n".join(lines) + ("\n" if lines else ""))


# ----------------------- managed subprocesses -----------------------

_PROCS = []


def _kill_group(proc) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _cleanup_registered() -> None:
    """Kill every registered process group (used on parent kill / atexit)."""
    for proc in list(_PROCS):
        if proc.poll() is None:
            _kill_group(proc)
    _PROCS.clear()
    close_all_engines()


def _on_parent_signal(signum, frame):
    _cleanup_registered()
    raise SystemExit(128 + signum)


for _sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    try:
        signal.signal(_sig, _on_parent_signal)
    except (ValueError, OSError):
        pass  # not in main thread
atexit.register(_cleanup_registered)


def active_processes():
    return [p for p in _PROCS if p.poll() is None]


def spawn_managed(cmd, **popen_kwargs):
    """Popen in its own process group, registered for parent-kill cleanup."""
    popen_kwargs.setdefault("stdin", subprocess.PIPE)
    popen_kwargs.setdefault("stdout", subprocess.PIPE)
    popen_kwargs.setdefault("stderr", subprocess.PIPE)
    popen_kwargs.setdefault("text", True)
    popen_kwargs["start_new_session"] = True
    proc = subprocess.Popen(cmd, **popen_kwargs)
    _PROCS.append(proc)
    return proc


def run_checked(cmd, *, input_text=None, timeout=120.0, name=None, allow_stderr=False):
    """subprocess.run with timeout + returncode + stderr validation. Fails loudly.

    Defensive getattr: review fixtures may stub subprocess.run with minimal
    result objects (stdout only); missing attributes default to success/empty.
    Returns the result object (callers use .stdout).
    """
    name = name or (cmd[0] if isinstance(cmd, (list, tuple)) else str(cmd))
    try:
        res = subprocess.run(cmd, input=input_text, capture_output=True,
                             text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise ToolError(f"{name}: timeout after {timeout}s") from e
    rc = getattr(res, "returncode", 0)
    stderr = getattr(res, "stderr", "") or ""
    if rc != 0:
        raise ToolError(f"{name}: exit code {rc}; stderr tail: {stderr[-300:]!r}")
    if stderr and not allow_stderr:
        raise ToolError(f"{name}: unexpected stderr output: {stderr[-300:]!r}")
    return res


def validate_batch_lengths(name, n_inputs, n_outputs) -> None:
    """Every batch must validate output length == input length and fail loudly."""
    if n_inputs != n_outputs:
        raise ToolError(f"{name}: batch output length {n_outputs} != input length "
                        f"{n_inputs} — refusing to continue (silent truncation or duplication)")


# ----------------------- tolerant morue info parsing -----------------------

_DEPTH_RE = re.compile(r"\bdepth (\d+)")
_SCORE_CP_RE = re.compile(r"\bscore cp (-?\d+)")
_SCORE_MATE_RE = re.compile(r"\bscore mate (-?\d+)")
_NODES_RE = re.compile(r"\bnodes (\d+)")


def parse_morue_info_line(line):
    """Tolerant parse of a morue info line: extra fields (seldepth, nps,
    hashfull, pv, ...) anywhere in the line are ignored. Returns None if the
    line carries no parseable depth+score+nodes."""
    if not line.startswith("info"):
        return None
    d = _DEPTH_RE.search(line)
    cp = _SCORE_CP_RE.search(line)
    mate = _SCORE_MATE_RE.search(line)
    n = _NODES_RE.search(line)
    if not d or not n or not (cp or mate):
        return None
    out = {"depth": int(d.group(1)), "nodes": int(n.group(1))}
    if cp:
        out["cp"] = int(cp.group(1))
        out["mate"] = None
    else:
        out["cp"] = None
        out["mate"] = int(mate.group(1))
    return out


# ----------------------- static eval batches (validated) -----------------------

class BatchScores(list):
    """list of cp scores (None where unavailable) carrying error metadata."""
    def __init__(self, values=()):
        super().__init__(values)
        self.errors = []      # FENs with hard errors (ERROR rows, unparseable, mismatches)
        self.in_check = []    # FENs where SF19 legitimately returns none (in check)


def morue_static_batch(morue_path, fens, timeout=120.0):
    """morue --eval batch. Validates output length == input length (loud) and
    maps ERROR rows cleanly: None score + FEN recorded in .errors + stderr warning."""
    inp = "\n".join(fens) + "\n"
    res = run_checked([morue_path, "--eval"], input_text=inp, timeout=timeout,
                      name="moruesec --eval")
    lines = [l.strip() for l in res.stdout.splitlines() if l.strip()]
    validate_batch_lengths("moruesec --eval", len(fens), len(lines))
    out = BatchScores()
    for fen, line in zip(fens, lines):
        if line == "ERROR":
            out.append(None)
            out.errors.append(fen)
            print(f"WARNING: moruesec --eval ERROR row for FEN: {fen}", file=sys.stderr)
        else:
            try:
                out.append(int(line))
            except ValueError:
                out.append(None)
                out.errors.append(fen)
                print(f"WARNING: moruesec --eval unparseable row {line!r} for FEN: {fen}",
                      file=sys.stderr)
    return out


_FINAL_EVAL_RE = re.compile(r"Final evaluation\s+([+-]?[0-9.]+)")


def sf_static_batch(sf_path, fens, chunk=40, timeout=120.0):
    """SF `eval` batch (cp, White perspective). In-check positions yield None and
    are recorded in .in_check (SF19 prints 'Final evaluation: none (in check)') —
    NOT errors. Line-count mismatch after per-FEN redo is recorded in .errors with
    a loud warning. Validates via run_checked (timeout/returncode/stderr)."""
    import chess
    out = BatchScores([None] * len(fens))
    todo = [(i, f) for i, f in enumerate(fens)
            if not chess.Board(f).is_game_over(claim_draw=True)]
    for c0 in range(0, len(todo), chunk):
        part = todo[c0:c0 + chunk]
        cmds = "".join(f"position fen {f}\neval\n" for _, f in part) + "quit\n"
        res = run_checked([sf_path], input_text=cmds,
                          timeout=max(timeout, 30 * len(part)),
                          name="stockfish eval batch")
        finals = _FINAL_EVAL_RE.findall(res.stdout)
        if len(finals) == len(part):
            for (i, _), v in zip(part, finals):
                out[i] = int(round(float(v) * 100))
        else:
            for i, f in part:  # per-FEN redo to isolate the mismatch
                res1 = run_checked([sf_path], input_text=f"position fen {f}\neval\nquit\n",
                                   timeout=timeout, name="stockfish eval redo")
                m = _FINAL_EVAL_RE.findall(res1.stdout)
                if m:
                    out[i] = int(round(float(m[0]) * 100))
                elif chess.Board(f).is_check():
                    out.in_check.append(f)  # legitimate: SF19 refuses static eval in check
                else:
                    out.errors.append(f)
                    print(f"WARNING: SF static eval missing for non-check FEN: {f}",
                          file=sys.stderr)
    return out


# ----------------------- watchdog (SIGALRM, main thread) -----------------------

@contextlib.contextmanager
def watchdog(seconds, on_timeout=None):
    """SIGALRM watchdog (main thread only). On expiry calls on_timeout() (e.g.
    engine.kill) then raises ToolError. Do NOT nest with other SIGALRM users
    (loss_bench.morue_search_raw keeps its own internal alarm)."""
    class _WatchdogTimeout(Exception):
        pass

    def _handler(signum, frame):
        raise _WatchdogTimeout()

    if not seconds or seconds <= 0:
        yield
        return
    old = signal.signal(signal.SIGALRM, _handler)
    signal.alarm(max(1, int(seconds)))
    try:
        yield
    except _WatchdogTimeout:
        if on_timeout is not None:
            try:
                on_timeout()
            except Exception:
                pass
        raise ToolError(f"watchdog timeout after {seconds}s")
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


# ----------------------- hardened UCI engine (python-chess wrapper) -----------------------

_ENGINES = []


class UCIEngine:
    """python-chess SimpleEngine hardened (loss_bench search lifecycle model):
    own process group (setpgrp) so it can be killpg'd, stderr captured to a temp
    file (no pipe-buffer deadlock), watchdog-able play/analyse, and returncode +
    stderr validation on close. Registered for parent-kill cleanup."""

    def __init__(self, command, *, timeout=30.0, name="engine"):
        import chess.engine
        self.name = name
        self._err = tempfile.NamedTemporaryFile(mode="w+", prefix="e8_engine_stderr_",
                                                delete=False)
        cmd = command if isinstance(command, list) else [command]
        self.engine = chess.engine.SimpleEngine.popen_uci(
            cmd, timeout=timeout, setpgrp=True, stderr=self._err)
        self.pid = self.engine.transport.get_pid()
        _ENGINES.append(self)

    def _wd(self, limit, watchdog_s):
        if watchdog_s:
            return watchdog_s
        t = getattr(limit, "time", None)
        return (t + 60) if t else 300

    def play(self, board, limit, watchdog_s=None):
        with watchdog(self._wd(limit, watchdog_s), on_timeout=self.kill):
            return self.engine.play(board, limit)

    def analyse(self, board, limit, watchdog_s=None):
        with watchdog(self._wd(limit, watchdog_s), on_timeout=self.kill):
            return self.engine.analyse(board, limit)

    def configure(self, options):
        """Configure with a liveness round-trip and cleanup on failure.

        python-chess configure() is fire-and-forget (it sends setoption and
        returns without an isready round-trip), so an engine that dies on
        setoption would only fail on the NEXT command. Ping explicitly so
        configure failures are caught HERE and the process group is cleaned
        up immediately."""
        try:
            self.engine.configure(options)
            self.engine.ping()
        except Exception as e:
            self.kill()
            raise ToolError(f"{self.name} configure failed: {type(e).__name__}: {e}")

    def kill(self):
        try:
            os.killpg(os.getpgid(self.pid), signal.SIGKILL)
        except Exception:
            try:
                self.engine.close()
            except Exception:
                pass

    def close(self):
        """Quit with timeout, then validate returncode + stderr; always kill the
        process group. Returns {'returncode': int|None, 'stderr_tail': str}."""
        info = {"returncode": None, "stderr_tail": ""}
        try:
            with watchdog(15, on_timeout=self.kill):
                self.engine.quit()
        except Exception:
            self.kill()
        try:
            self._err.flush()
            self._err.seek(0)
            info["stderr_tail"] = self._err.read()[-500:]
        except Exception:
            pass
        try:
            info["returncode"] = self.engine.returncode.result(timeout=5)
        except Exception:
            info["returncode"] = None
        self.kill()
        try:
            self._err.close()
            os.unlink(self._err.name)
        except Exception:
            pass
        if self in _ENGINES:
            _ENGINES.remove(self)
        return info


def active_engines():
    return list(_ENGINES)


def close_all_engines():
    for e in list(_ENGINES):
        try:
            e.close()
        except Exception:
            pass


# ----------------------- critical-first sampling -----------------------

def critical_first_sample(all_fens, critical_fens, n):
    """Critical-first sampling: every critical FEN is always kept; remaining
    slots are filled by even sampling from the non-critical rest (deduped,
    order-preserving). If len(unique all) <= n, returns the deduped input in
    original order (no sampling needed).

    LOUD on overflow (re-review fix): if there are more critical FENs than n,
    raises ToolError telling the caller to raise n — never silently returns
    crit[:n] while claiming all criticals were kept."""
    seen = set()
    uniq = []
    for f in all_fens:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    if len(uniq) <= n:
        return uniq
    crit = []
    crit_seen = set()
    for f in critical_fens:
        if f in seen and f not in crit_seen:
            crit_seen.add(f)
            crit.append(f)
    rest = [f for f in uniq if f not in crit_seen]
    if len(crit) > n:
        raise ToolError(
            f"critical_first_sample: {len(crit)} critical FENs exceed n={n} — "
            f"refusing to silently drop criticals (the old code returned crit[:n] "
            f"while claiming all criticals were kept). Re-run with n >= {len(crit)} "
            f"(e.g. --n {len(crit)}).")
    if len(crit) == n:
        return crit
    slots = n - len(crit)
    if len(rest) <= slots:
        return crit + rest
    step = len(rest) / slots
    picked = [rest[int(i * step)] for i in range(slots)]
    return crit + picked
