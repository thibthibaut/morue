#!/usr/bin/env python3
"""Build the morue sealed-panel exclusion list (v2) reproducibly.

Inputs
------
1. The existing public v1 exclusion list (default /tmp/morue-panel-exclusions.fen):
   normalized four-field FENs, one per line.
2. FEN-like quoted/backtick strings harvested from the public worktrees'
   ``src/``, ``tools/`` and experiment docs (root ``*.md``, ``experiments.jsonl``,
   ``experiments/**``).  Working-tree files are read as they exist on disk, so
   dirty/uncommitted candidate state is included deliberately.

Pipeline
--------
extract quoted/backtick strings -> pre-filter FEN-like candidates ->
strictly validate FEN board syntax -> normalize to four fields ->
deduplicate -> sort (codepoint order) -> enforce true-superset-of-v1
(missing_v1 == 0, hard failure otherwise) -> write output + JSON manifest.

v1 keys are preserved verbatim (only line terminators removed); harvested
candidates that require canonicalization emit both the original and the
canonical form.

No sealed/heldout data is read or emitted; only the public inputs above.

Usage
-----
    uv run --no-project python tools/make_panel_exclusions.py \
        --v1 /tmp/morue-panel-exclusions.fen \
        --out /tmp/morue-panel-exclusions-v3.fen \
        --manifest /tmp/morue-panel-exclusions-v3.manifest.json \
        --expect-v1-sha256 8ec76c6221bd89a6bc8031f1199ae29b45e016cc3c9c6022748ce1c8474cfca1

The output is enforced to be a true superset of v1 (missing_v1 == 0); the
generator exits non-zero if any v1 key would be lost. v1 keys are preserved
verbatim; canonicalization of harvested candidates emits both the original
and the canonical form.

The module is importable so tests can drive the individual stages on
synthetic fixtures (see tests/test_make_panel_exclusions.py).
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

GENERATOR_NAME = "tools/make_panel_exclusions.py"
GENERATOR_VERSION = "1.1.0"
RULES_VERSION = "panel-exclusions-v3-rules-1"

DEFAULT_V1_PATH = "/tmp/morue-panel-exclusions.fen"
DEFAULT_OUT_PATH = "/tmp/morue-panel-exclusions-v3.fen"
DEFAULT_MANIFEST_PATH = "/tmp/morue-panel-exclusions-v3.manifest.json"
DEFAULT_WORKTREES: Tuple[str, ...] = (
    "/Users/thibaut/ws/morue-main-merge",
    "/Users/thibaut/ws/morue-e2cr",
    "/Users/thibaut/ws/morue-e6b2",
    "/Users/thibaut/ws/morue-e7",
    "/Users/thibaut/ws/morue-e7-t2",
    "/Users/thibaut/ws/morue-e7b",
    "/Users/thibaut/ws/morue-e6c",
    "/Users/thibaut/ws/morue-e6a",
)

# ---------------------------------------------------------------------------
# Validation primitives (strict FEN syntax)
# ---------------------------------------------------------------------------

PIECE_CHARS = frozenset("prnbqkPRNBQK")
DIGIT_CHARS = frozenset("12345678")
CASTLING_CHARS = frozenset("KQkq")
CASTLING_ORDER = "KQkq"

# Loose pre-filter: a whitespace token shaped like an 8-rank board field.
BOARD_TOKEN_RE = re.compile(r"^[prnbqkPRNBQK1-8]+(/[prnbqkPRNBQK1-8]+){7}$")
# {turn}-style format placeholder in the side-to-move field.
TURN_PLACEHOLDER_RE = re.compile(r"^\{[A-Za-z_][A-Za-z0-9_]*\}$")
EP_SQUARE_RE = re.compile(r"^[a-h][1-8]$")
COUNTER_RE = re.compile(r"^\d+$")
IDENT_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
)

SKIP_DIR_NAMES = frozenset({".git", "target"})
BINARY_EXTENSIONS = frozenset(
    {
        ".rtbw", ".rtbz", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico",
        ".gz", ".zip", ".tar", ".bz2", ".xz", ".7z", ".bin", ".o", ".a",
        ".so", ".dylib", ".dll", ".exe", ".pyc", ".woff", ".woff2", ".ttf",
    }
)
# Single-quoted spans are capped so apostrophes in prose cannot swallow
# large regions of a file.
SQUOTE_SPAN_CAP = 500

AUDIT_EXAMPLE_CAP = 25


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_newlines(text: str) -> str:
    """Strip CRLF/CR line endings down to LF (CRLF stripping)."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def collapse_whitespace(s: str) -> str:
    """Collapse all runs of whitespace (incl. CR/LF/TAB) to single spaces."""
    return " ".join(s.split())


def valid_board(board: str) -> bool:
    """Strict FEN board syntax: 8 ranks, valid chars, each rank sums to 8."""
    ranks = board.split("/")
    if len(ranks) != 8:
        return False
    for rank in ranks:
        if not rank:
            return False
        squares = 0
        for ch in rank:
            if ch in PIECE_CHARS:
                squares += 1
            elif ch in DIGIT_CHARS:
                squares += int(ch)
            else:
                return False
        if squares != 8:
            return False
    return True


def valid_side(side: str) -> bool:
    return side in ("w", "b")


def valid_castling(castling: str) -> bool:
    if castling == "-":
        return True
    if not castling:
        return False
    if any(ch not in CASTLING_CHARS for ch in castling):
        return False
    return len(set(castling)) == len(castling)  # no duplicate rights


def canonical_castling(castling: str) -> str:
    """Canonical KQkq order ('-' stays '-')."""
    if castling == "-":
        return "-"
    return "".join(ch for ch in CASTLING_ORDER if ch in castling)


def valid_ep(ep: str) -> bool:
    if ep == "-":
        return True
    return bool(EP_SQUARE_RE.match(ep))


def valid_counters(halfmove: str, fullmove: str) -> bool:
    return bool(COUNTER_RE.match(halfmove)) and bool(COUNTER_RE.match(fullmove))


def validate_token_window(tokens: Sequence[str]) -> Optional[str]:
    """Validate a 4- or 6-token FEN window; return normalized 4-field FEN.

    Six-token windows additionally require numeric halfmove/fullmove
    counters, which are dropped by the four-field normalization.
    """
    if len(tokens) == 6:
        if not valid_counters(tokens[4], tokens[5]):
            return None
    elif len(tokens) != 4:
        return None
    board, side, castling, ep = tokens[0], tokens[1], tokens[2], tokens[3]
    if not (valid_board(board) and valid_side(side)
            and valid_castling(castling) and valid_ep(ep)):
        return None
    return "%s %s %s %s" % (board, side, canonical_castling(castling), ep)


# ---------------------------------------------------------------------------
# String extraction (quoted / backtick / raw strings)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExtractedString:
    kind: str   # "dquote" | "squote" | "backtick" | "raw"
    value: str
    line: int   # 1-based line where the string starts


def iter_extracted_strings(text: str) -> Iterator[ExtractedString]:
    """Yield quoted/backtick strings from source text.

    Each string kind is extracted in an independent pass over the text, so a
    span of one kind (e.g. a prose apostrophe pair) can never swallow spans
    of another kind (e.g. a backticked FEN).  Overlapping spans are yielded
    independently; FEN deduplication happens downstream.

    Kinds:
      raw      Rust raw strings r"..." / r#"..."# / r##"..."## (token boundary);
               other passes skip positions inside raw spans
      dquote   double-quoted strings, backslash-escape aware, may span lines
      backtick markdown inline code spans (backtick runs paired by length)
      fence    fenced code blocks (``` ... ```), content yielded as one string
      squote   single-quoted strings, backslash-escape aware, span-capped
    """
    n = len(text)
    line_starts = [0]
    for m in re.finditer("\n", text):
        line_starts.append(m.end())

    def line_of(offset: int) -> int:
        return bisect.bisect_right(line_starts, offset)

    spans: List[Tuple[int, int, str, str]] = []  # (start, end, kind, value)

    # --- raw string pass (first: other passes skip inside raw spans) --------
    raw_spans: List[Tuple[int, int]] = []
    i = 0
    while i < n:
        if text[i] == "r" and (i == 0 or text[i - 1] not in IDENT_CHARS):
            j = i + 1
            hashes = 0
            while j < n and text[j] == "#":
                hashes += 1
                j += 1
            if j < n and text[j] == '"':
                terminator = '"' + "#" * hashes
                k = text.find(terminator, j + 1)
                if k != -1:
                    end = k + len(terminator)
                    spans.append((i, end, "raw", text[j + 1:k]))
                    raw_spans.append((i, end))
                    i = end
                    continue
        i += 1
    raw_starts = [s for s, _ in raw_spans]

    def inside_raw(pos: int) -> Optional[int]:
        """Return the end offset of the raw span containing pos, if any."""
        idx = bisect.bisect_right(raw_starts, pos) - 1
        if idx >= 0 and raw_spans[idx][0] <= pos < raw_spans[idx][1]:
            return raw_spans[idx][1]
        return None

    # --- dquote pass ---------------------------------------------------------
    i = 0
    while i < n:
        skip = inside_raw(i)
        if skip is not None:
            i = skip
            continue
        if text[i] == '"':
            j = i + 1
            buf: List[str] = []
            closed = False
            while j < n:
                c = text[j]
                if c == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                    continue
                if c == '"':
                    closed = True
                    break
                buf.append(c)
                j += 1
            if closed:
                spans.append((i, j + 1, "dquote", "".join(buf)))
                i = j + 1
            else:
                i += 1
        else:
            i += 1

    # --- backtick pass (fence-aware) ----------------------------------------
    i = 0
    while i < n:
        skip = inside_raw(i)
        if skip is not None:
            i = skip
            continue
        if text[i] == "`":
            run = 1
            while i + run < n and text[i + run] == "`":
                run += 1
            min_close = 3 if run >= 3 else run
            kind = "fence" if run >= 3 else "backtick"
            k = i + run
            close = -1
            close_run = 0
            while k < n:
                if text[k] == "`":
                    r2 = 1
                    while k + r2 < n and text[k + r2] == "`":
                        r2 += 1
                    if r2 >= min_close:
                        close = k
                        close_run = r2
                        break
                    k += r2
                else:
                    k += 1
            if close != -1:
                spans.append((i, close + close_run, kind, text[i + run:close]))
                i = close + close_run
            else:
                i += run
        else:
            i += 1

    # --- squote pass (escape-aware, span-capped) -----------------------------
    i = 0
    while i < n:
        skip = inside_raw(i)
        if skip is not None:
            i = skip
            continue
        if text[i] == "'":
            j = i + 1
            buf: List[str] = []
            closed = False
            while j < n and (j - i) <= SQUOTE_SPAN_CAP:
                c = text[j]
                if c == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                    continue
                if c == "'":
                    closed = True
                    break
                buf.append(c)
                j += 1
            if closed:
                spans.append((i, j + 1, "squote", "".join(buf)))
                i = j + 1
            else:
                i += 1
        else:
            i += 1

    spans.sort(key=lambda s: (s[0], s[1], s[2]))
    for start, _end, kind, value in spans:
        yield ExtractedString(kind, value, line_of(start))


# ---------------------------------------------------------------------------
# Candidate processing
# ---------------------------------------------------------------------------

@dataclass
class CandidateResult:
    fens: List[Tuple[str, str]] = field(default_factory=list)  # (fen, route)
    rejection: Optional[str] = None
    events: List[str] = field(default_factory=list)           # audit events


def is_fen_like(tokens: Sequence[str]) -> bool:
    """Loose pre-filter: some token is shaped like an 8-rank board field."""
    return any(BOARD_TOKEN_RE.match(t) for t in tokens)


def rejection_category(tokens: Sequence[str]) -> str:
    """Classify why a FEN-like candidate string was rejected (audit only)."""
    if not tokens:
        return "empty"
    first = tokens[0]
    if BOARD_TOKEN_RE.match(first) and not valid_board(first):
        return "invalid_board"
    n = len(tokens)
    if n == 1:
        return "board_only_no_side" if valid_board(first) else "invalid_board"
    if n == 2:
        if not valid_board(first):
            return "invalid_board"
        return "invalid_side" if not valid_side(tokens[1]) else "two_field_unexpected"
    if n == 3:
        return "unsupported_field_count_3"
    if n == 5:
        return "unsupported_field_count_5"
    if n > 6:
        return "unsupported_field_count_gt6"
    # n in (4, 6)
    if not valid_board(first):
        return "board_not_first_token"
    if not valid_side(tokens[1]):
        return "invalid_side"
    if not valid_castling(tokens[2]):
        return "invalid_castling"
    if not valid_ep(tokens[3]):
        return "invalid_ep"
    if n == 6 and not valid_counters(tokens[4], tokens[5]):
        return "invalid_counters"
    return "no_valid_window"


def candidate_fens(value: str) -> CandidateResult:
    """Turn one extracted string into normalized four-field FENs.

    Accepted shapes (whole string, whitespace-collapsed):
      * 2 tokens  board + side            -> padded with "- -"
      * 4 tokens  board side castling ep  -> as-is (castling canonicalized)
      * 6 tokens  full FEN                -> counters dropped
      * side field a {placeholder}        -> expanded over "w" and "b"
    If no whole-string shape validates, token windows of size 6 then 4 are
    scanned (each window must fully validate) so FENs embedded in longer
    strings (e.g. UCI "position fen ... moves ..." commands) are harvested.
    Everything else is rejected with a category for the manifest audit.
    """
    result = CandidateResult()
    s = collapse_whitespace(value)
    if "/" not in s:
        return result  # not FEN-like at all; caller pre-filters these out
    tokens = s.split(" ") if s else []
    if not is_fen_like(tokens):
        return result

    def note_events(fen: str, castling_token: str, ep_token: str) -> None:
        if castling_token != "-" and castling_token != canonical_castling(castling_token):
            result.events.append(
                "castling_canonicalized:%s->%s" % (castling_token, canonical_castling(castling_token)))
        if ep_token != "-" and not ep_token.endswith(("3", "6")):
            result.events.append("ep_outside_rank_3_6:%s" % ep_token)

    def emit(window, route):
        """Emit the canonical form and, when castling was non-canonical,
        also the original form (both are kept; nothing is substituted)."""
        fen = validate_token_window(window)
        if not fen:
            return
        result.fens.append((fen, route))
        note_events(fen, window[2], window[3])
        original_castling = window[2]
        if original_castling != "-" and original_castling != canonical_castling(original_castling):
            original = "%s %s %s %s" % (window[0], window[1], original_castling, window[3])
            if original != fen:
                result.fens.append((original, route))
                result.events.append("castling_original_form_kept:%s" % original_castling)

    # --- whole-string shapes -------------------------------------------------
    if len(tokens) == 2 and valid_board(tokens[0]) and valid_side(tokens[1]):
        fen = "%s %s - -" % (tokens[0], tokens[1])
        result.fens.append((fen, "whole-2field-padded"))
        note_events(fen, "-", "-")
    elif len(tokens) in (4, 6):
        counters_ok = len(tokens) == 4 or valid_counters(tokens[4], tokens[5])
        if counters_ok:
            side = tokens[1]
            if TURN_PLACEHOLDER_RE.match(side):
                # Both expansions are emitted; the placeholder form itself is
                # not a valid four-field key, so it is audited, not emitted.
                for turn in ("w", "b"):
                    window = [tokens[0], turn, tokens[2], tokens[3]] + list(tokens[4:])
                    emit(window, "whole-placeholder-turn")
                result.events.append("turn_placeholder_expanded:%s" % side)
            else:
                emit(tokens, "whole-4field" if len(tokens) == 4 else "whole-6field")
    if result.fens:
        return result

    # --- window fallback (FEN embedded in a longer string) -------------------
    for size, route in ((6, "window-6"), (4, "window-4")):
        for i in range(0, len(tokens) - size + 1):
            emit(tokens[i:i + size], route)
    if result.fens:
        seen = set()
        deduped: List[Tuple[str, str]] = []
        for fen, route in result.fens:
            if fen not in seen:
                seen.add(fen)
                deduped.append((fen, route))
        result.fens = deduped
        return result

    result.rejection = rejection_category(tokens)
    return result


def two_window_scan(value: str) -> List[str]:
    """Audit helper: FENs a board+side (2-token) window scan would add.

    Not used for harvesting (2-field padding applies to whole-string
    candidates only); reported in the manifest so the boundary is explicit.
    """
    s = collapse_whitespace(value)
    tokens = s.split(" ") if s else []
    out = []
    for i in range(0, len(tokens) - 1):
        if valid_board(tokens[i]) and valid_side(tokens[i + 1]):
            out.append("%s %s - -" % (tokens[i], tokens[i + 1]))
    return out


# ---------------------------------------------------------------------------
# Source tree walking
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SourceFile:
    abspath: str
    relpath: str
    category: str  # "src" | "tools" | "docs" | "experiments"


def iter_source_files(worktree: str) -> Iterator[SourceFile]:
    """Yield in-scope files of a worktree in deterministic (sorted) order.

    Scope: src/**, tools/**, root *.md + experiments.jsonl, experiments/**.
    Binary extensions and .git/target directories are skipped.
    """
    for root, dirs, files in os.walk(worktree):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIR_NAMES)
        rel_root = os.path.relpath(root, worktree)
        for fname in sorted(files):
            ext = os.path.splitext(fname)[1].lower()
            if ext in BINARY_EXTENSIONS:
                continue
            abspath = os.path.join(root, fname)
            rel = os.path.relpath(abspath, worktree)
            if rel_root == ".":
                if fname.endswith(".md") or fname == "experiments.jsonl":
                    category = "docs"
                else:
                    continue
            elif rel_root == "src" or rel_root.startswith("src" + os.sep):
                category = "src"
            elif rel_root == "tools" or rel_root.startswith("tools" + os.sep):
                category = "tools"
            elif rel_root == "experiments" or rel_root.startswith("experiments" + os.sep):
                category = "experiments"
            else:
                continue
            yield SourceFile(abspath, rel, category)


# ---------------------------------------------------------------------------
# Harvest
# ---------------------------------------------------------------------------

@dataclass
class SourceRef:
    worktree: str
    path: str
    kind: str
    first_line: int
    occurrences: int = 1

    def key(self) -> Tuple[str, str, str]:
        return (self.worktree, self.path, self.kind)


@dataclass
class HarvestResult:
    fens: Dict[str, List[SourceRef]] = field(default_factory=dict)  # fen -> refs
    routes: Dict[str, set] = field(default_factory=dict)             # fen -> routes
    strings_by_kind: Dict[str, int] = field(default_factory=dict)
    candidates: int = 0
    accepted_strings: int = 0
    rejections: Dict[str, int] = field(default_factory=dict)
    rejection_examples: Dict[str, List[dict]] = field(default_factory=dict)
    routes_count: Dict[str, int] = field(default_factory=dict)
    events: Dict[str, int] = field(default_factory=dict)
    window_examples: Dict[str, List[dict]] = field(default_factory=dict)
    placeholder_examples: List[dict] = field(default_factory=list)
    padded_examples: List[dict] = field(default_factory=list)
    board_only: Dict[str, int] = field(default_factory=dict)  # board -> count
    two_window_extra: Dict[str, List[dict]] = field(default_factory=dict)
    files_scanned: int = 0
    files_unreadable: int = 0
    files_skipped_binary: int = 0
    per_category_files: Dict[str, int] = field(default_factory=dict)
    input_digest: str = ""


def _add_rejection_example(harvest: HarvestResult, category: str, example: dict) -> None:
    harvest.rejections[category] = harvest.rejections.get(category, 0) + 1
    examples = harvest.rejection_examples.setdefault(category, [])
    if len(examples) < AUDIT_EXAMPLE_CAP:
        examples.append(example)


def harvest_file(harvest: HarvestResult, worktree_name: str, src: SourceFile,
                 text: str) -> None:
    text = normalize_newlines(text)
    for extracted in iter_extracted_strings(text):
        harvest.strings_by_kind[extracted.kind] = \
            harvest.strings_by_kind.get(extracted.kind, 0) + 1
        value = extracted.value
        if "/" not in value:
            continue
        tokens = collapse_whitespace(value).split(" ")
        if not tokens or not is_fen_like(tokens):
            continue
        harvest.candidates += 1
        result = candidate_fens(value)
        base_example = {
            "worktree": worktree_name,
            "path": src.relpath,
            "kind": extracted.kind,
            "line": extracted.line,
        }
        if not result.fens:
            category = result.rejection or "unknown"
            example = dict(base_example)
            example["string"] = collapse_whitespace(value)[:160]
            _add_rejection_example(harvest, category, example)
            if category == "board_only_no_side":
                board = tokens[0]
                harvest.board_only[board] = harvest.board_only.get(board, 0) + 1
            # audit: what a 2-token window scan would have added
            for fen in two_window_scan(value):
                entry = harvest.two_window_extra.setdefault(fen, [])
                if len(entry) < 5:
                    entry.append(dict(base_example, string=collapse_whitespace(value)[:160]))
            continue
        harvest.accepted_strings += 1
        for fen, route in result.fens:
            harvest.routes_count[route] = harvest.routes_count.get(route, 0) + 1
            refs = harvest.fens.setdefault(fen, [])
            routes = harvest.routes.setdefault(fen, set())
            routes.add(route)
            key = (worktree_name, src.relpath, extracted.kind)
            for ref in refs:
                if ref.key() == key:
                    ref.occurrences += 1
                    ref.first_line = min(ref.first_line, extracted.line)
                    break
            else:
                refs.append(SourceRef(worktree_name, src.relpath,
                                      extracted.kind, extracted.line))
            if route in ("window-6", "window-4"):
                examples = harvest.window_examples.setdefault(fen, [])
                if len(examples) < 5:
                    examples.append(dict(base_example,
                                         string=collapse_whitespace(value)[:160]))
            elif route == "whole-placeholder-turn":
                if len(harvest.placeholder_examples) < AUDIT_EXAMPLE_CAP:
                    harvest.placeholder_examples.append(
                        dict(base_example, fen=fen,
                             string=collapse_whitespace(value)[:160]))
            elif route == "whole-2field-padded":
                if len(harvest.padded_examples) < AUDIT_EXAMPLE_CAP:
                    harvest.padded_examples.append(
                        dict(base_example, fen=fen,
                             string=collapse_whitespace(value)[:160]))
        for event in result.events:
            harvest.events[event] = harvest.events.get(event, 0) + 1


def git_info(worktree: str) -> dict:
    """Best-effort git ref/dirty state for the manifest (read-only)."""
    def run(args: Sequence[str]) -> Optional[str]:
        try:
            proc = subprocess.run(
                ["git", "-C", worktree] + list(args),
                capture_output=True, text=True, timeout=60,
            )
            if proc.returncode == 0:
                return proc.stdout
            return None
        except Exception:
            return None

    branch = run(["branch", "--show-current"])
    branch = branch.strip() if branch else None
    if not branch:
        alt = run(["rev-parse", "--abbrev-ref", "HEAD"])
        branch = alt.strip() if alt else None
    head = run(["rev-parse", "HEAD"])
    head = head.strip() if head else None
    status = run(["status", "--porcelain"])
    dirty = sorted(line for line in (status.splitlines() if status else []) if line.strip())
    return {"branch": branch, "head": head, "dirty_porcelain": dirty}


def harvest_worktree(worktree: str, harvest: HarvestResult) -> dict:
    """Harvest one worktree; returns per-worktree manifest info."""
    name = os.path.basename(os.path.normpath(worktree))
    digest = hashlib.sha256()
    files_scanned = 0
    per_category: Dict[str, int] = {}
    for src in iter_source_files(worktree):
        try:
            with open(src.abspath, "rb") as fh:
                raw = fh.read()
        except OSError:
            harvest.files_unreadable += 1
            continue
        digest.update(src.relpath.encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha256_bytes(raw).encode("ascii"))
        digest.update(b"\n")
        files_scanned += 1
        per_category[src.category] = per_category.get(src.category, 0) + 1
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            harvest.files_unreadable += 1
            continue
        harvest_file(harvest, name, src, text)
    harvest.files_scanned += files_scanned
    for cat, count in per_category.items():
        harvest.per_category_files[cat] = harvest.per_category_files.get(cat, 0) + count
    harvest.input_digest = digest.hexdigest()
    info = {
        "path": worktree,
        "name": name,
        "git": git_info(worktree),
        "files_scanned": files_scanned,
        "files_by_category": per_category,
        "input_digest_sha256": digest.hexdigest(),
    }
    return info


# ---------------------------------------------------------------------------
# v1 loading
# ---------------------------------------------------------------------------

@dataclass
class V1Data:
    path: str
    sha256: str
    lines: int
    unique: List[str]
    duplicate_lines: int
    crlf_lines_stripped: int
    empty_lines_dropped: int
    whitespace_identity_risk: List[str]
    strict_validation_failures: List[str]
    noncanonical_castling: List[str]
    ep_outside_rank_3_6: List[str]


def load_v1(path: str) -> V1Data:
    """Load the v1 list preserving every key VERBATIM.

    Only the line terminator is removed (LF, or CRLF as a unit); no
    whitespace collapsing, no trimming, no canonicalization is applied to
    v1 keys, so key identity is never altered.  Non-UTF-8 bytes round-trip
    via surrogateescape.  Empty/whitespace-only lines are not FEN keys:
    they are dropped and counted in the audit.
    """
    with open(path, "rb") as fh:
        raw = fh.read()
    pieces = raw.split(b"\n")
    if pieces and pieces[-1] == b"":
        pieces.pop()  # trailing newline is a terminator, not a line
    lines: List[str] = []
    crlf_stripped = 0
    empty_dropped = 0
    for piece in pieces:
        if piece.endswith(b"\r"):
            piece = piece[:-1]
            crlf_stripped += 1
        line = piece.decode("utf-8", errors="surrogateescape")
        if not line.strip():
            empty_dropped += 1
            continue
        lines.append(line)  # verbatim
    unique = sorted(set(lines))
    whitespace_risk = [l for l in unique if collapse_whitespace(l) != l]
    failures = []
    noncanonical = []
    ep_outside = []
    for line in unique:
        tokens = line.split(" ")
        if validate_token_window(tokens) is None:
            failures.append(line)
            continue
        if tokens[2] != "-" and tokens[2] != canonical_castling(tokens[2]):
            noncanonical.append(line)
        if tokens[3] != "-" and not tokens[3].endswith(("3", "6")):
            ep_outside.append(line)
    return V1Data(
        path=path,
        sha256=sha256_bytes(raw),
        lines=len(lines),
        unique=unique,
        duplicate_lines=len(lines) - len(unique),
        crlf_lines_stripped=crlf_stripped,
        empty_lines_dropped=empty_dropped,
        whitespace_identity_risk=whitespace_risk,
        strict_validation_failures=failures,
        noncanonical_castling=noncanonical,
        ep_outside_rank_3_6=ep_outside,
    )


def check_superset(v1_keys, out_keys) -> List[str]:
    """Return the sorted list of v1 keys missing from the output keys.

    The exclusion list must be a true superset of v1: this must be empty.
    """
    return sorted(set(v1_keys) - set(out_keys))


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

EXTRACTION_RULES = {
    "scope": (
        "Per worktree, working-tree files as on disk (dirty state included): "
        "src/**, tools/**, root-level *.md, experiments.jsonl, experiments/**. "
        "Binary extensions and .git/target directories are skipped."
    ),
    "string_kinds": [
        "each kind is extracted in an independent pass, so one kind's span never swallows another kind's span",
        "dquote: double-quoted strings, backslash-escape aware, may span lines",
        "squote: single-quoted strings, backslash-escape aware, span capped at %d chars" % SQUOTE_SPAN_CAP,
        "backtick: markdown inline code spans (backtick runs paired by equal length)",
        "fence: fenced code blocks (``` ... ```), content yielded as one candidate string",
        "raw: Rust raw strings r\"...\" / r#\"...\"# / r##\"...\"##; other passes skip inside raw spans",
    ],
    "pre_filter": (
        "Candidate strings must contain '/' and at least one whitespace token "
        "matching ^[prnbqkPRNBQK1-8]+(/[prnbqkPRNBQK1-8]+){7}$ (loose board shape)."
    ),
    "accepted_shapes": [
        "whole string of 2 tokens (board + side): padded to four fields with '- -'",
        "whole string of 4 tokens (board side castling ep): kept, castling canonicalized to KQkq order",
        "whole string of 6 tokens (full FEN): halfmove/fullmove counters dropped",
        "side-to-move field that is a {placeholder}: expanded over both 'w' and 'b'",
        "fallback: token windows of size 6 then 4 inside longer strings, each window fully validated "
        "(harvests FENs embedded in e.g. UCI 'position fen ... moves ...' commands)",
    ],
    "validation": {
        "board": "exactly 8 '/'-separated ranks; chars in prnbqkPRNBQK or digits 1-8; each rank sums to exactly 8 squares",
        "side": "exactly 'w' or 'b'",
        "castling": "'-' or a duplicate-free subset of KQkq (emitted in canonical KQkq order)",
        "en_passant": "'-' or a square matching ^[a-h][1-8]$",
        "counters": "6-token windows only: halfmove and fullmove must match ^\\d+$ (then dropped)",
        "legality": "not checked (syntax only): king counts, pawn ranks etc. are not validated",
    },
    "normalization": [
        "CRLF/CR line endings stripped to LF before extraction (source files only)",
        "all whitespace runs collapsed to single spaces (harvested candidates only)",
        "six-field FENs truncated to the first four fields",
        "two-field board+side fragments padded with '- -'",
        "castling field emitted in canonical KQkq order AND the original non-canonical form is also emitted when they differ (both forms kept, nothing substituted)",
        "v1 keys are NEVER normalized: preserved verbatim (only the line terminator is removed)",
    ],
    "dedup_sort": (
        "deduplicated as exact four-field strings; sorted by Python string "
        "codepoint order (identical to C-locale byte order for ASCII); "
        "one FEN per line, LF endings, trailing newline."
    ),
    "v1_handling": (
        "v1 keys are preserved VERBATIM: only the line terminator (LF or CRLF) "
        "is removed; no whitespace collapsing, trimming, or canonicalization is "
        "applied, so key identity is never altered. Empty/whitespace-only lines "
        "are not FEN keys and are dropped (counted in the manifest audit). "
        "Strict validation of v1 rows is audit-only; every non-empty v1 line is "
        "included as-is."
    ),
    "superset_enforcement": (
        "The output must be a true superset of v1. The generator computes "
        "missing_v1 = |v1 keys - output keys| on verbatim keys and FAILS "
        "(non-zero exit) if it is not exactly 0; the manifest records "
        "missing_v1, added_beyond_v1, and v1_subset_verified. "
        "Reviewers should compare with a locale-consistent method, e.g. "
        "'export LC_ALL=C; comm -23 <(sort v1) <(sort v2)' or a byte-exact set "
        "comparison; running comm under a different locale than the sort "
        "produces false missing/added counts."
    ),
    "exclusions": (
        "No sealed/heldout data is read or emitted. Plain-list files "
        "(e.g. tools/*.fen, tools/*.txt) are not harvested line-by-line; only "
        "quoted/backtick strings are. FENs constructed programmatically at "
        "runtime are not statically harvestable."
    ),
}


def build(v1_path: str, worktrees: Sequence[str], out_path: str,
          manifest_path: str, expect_v1_sha256: Optional[str] = None) -> dict:
    v1 = load_v1(v1_path)
    if expect_v1_sha256 and v1.sha256 != expect_v1_sha256.lower():
        raise SystemExit(
            "v1 sha256 mismatch: expected %s, got %s (%s)"
            % (expect_v1_sha256, v1.sha256, v1_path)
        )

    harvest = HarvestResult()
    worktree_infos = []
    for worktree in worktrees:
        worktree_infos.append(harvest_worktree(worktree, harvest))

    v1_set = set(v1.unique)
    harvested_set = set(harvest.fens)
    all_fens = v1_set | harvested_set
    ordered = sorted(all_fens)

    # Hard superset enforcement: every v1 key must survive verbatim.
    missing_v1 = check_superset(v1.unique, ordered)
    if missing_v1:
        raise SystemExit(
            "SUPERSET VIOLATION: %d v1 key(s) missing from output; first examples:\n%s"
            % (len(missing_v1), "\n".join("  " + k for k in missing_v1[:20]))
        )

    with open(out_path, "w", encoding="utf-8", errors="surrogateescape",
              newline="\n") as fh:
        for fen in ordered:
            fh.write(fen + "\n")
    out_sha = sha256_file(out_path)

    added_beyond_v1 = len(all_fens - v1_set)
    overlap = len(harvested_set & v1_set)

    # --- audits -------------------------------------------------------------
    # Index every attested four-field form by (board, side) and by board so
    # the padding/board-only conflict audits are O(1) lookups.
    forms_by_board_side: Dict[Tuple[str, str], set] = {}
    forms_by_board: Dict[str, set] = {}
    for other in list(harvested_set) + v1.unique:
        parts = other.split(" ")
        forms_by_board_side.setdefault((parts[0], parts[1]), set()).add(other)
        forms_by_board.setdefault(parts[0], set()).add(other)

    # two-field padding conflicts: a padded (board, side) whose attested full
    # forms include a non-padded castling/ep variant.
    padding_conflicts = []
    for fen in sorted(harvested_set):
        if "whole-2field-padded" not in harvest.routes.get(fen, set()):
            continue
        board, side = fen.split(" ")[0], fen.split(" ")[1]
        attested = forms_by_board_side.get((board, side), set()) - {fen}
        if attested:
            padding_conflicts.append({"fen": fen, "attested_full_forms": sorted(attested)})

    board_only_audit = []
    for board, count in sorted(harvest.board_only.items()):
        board_only_audit.append({
            "board": board,
            "occurrences": count,
            "board_attested_elsewhere_with_full_fields": board in forms_by_board,
        })

    two_window_extra_audit = [
        {"fen": fen, "examples": examples[:5]}
        for fen, examples in sorted(harvest.two_window_extra.items())
        if fen not in harvested_set
    ]

    manifest = {
        "generator": {
            "name": GENERATOR_NAME,
            "version": GENERATOR_VERSION,
            "rules_version": RULES_VERSION,
        },
        "inputs": {
            "v1": {
                "path": v1.path,
                "sha256": v1.sha256,
                "lines": v1.lines,
                "unique_lines": len(v1.unique),
                "duplicate_lines": v1.duplicate_lines,
                "preservation": {
                    "mode": "verbatim (only the line terminator is removed; no whitespace collapsing, trimming, or canonicalization)",
                    "crlf_lines_stripped": v1.crlf_lines_stripped,
                    "empty_lines_dropped": v1.empty_lines_dropped,
                    "whitespace_identity_risk_lines": len(v1.whitespace_identity_risk),
                    "whitespace_identity_risk_examples": v1.whitespace_identity_risk[:AUDIT_EXAMPLE_CAP],
                },
                "audit": {
                    "strict_validation_failures": len(v1.strict_validation_failures),
                    "strict_validation_failure_examples": v1.strict_validation_failures[:AUDIT_EXAMPLE_CAP],
                    "noncanonical_castling": len(v1.noncanonical_castling),
                    "noncanonical_castling_examples": v1.noncanonical_castling[:AUDIT_EXAMPLE_CAP],
                    "ep_outside_rank_3_6": len(v1.ep_outside_rank_3_6),
                },
            },
            "worktrees": worktree_infos,
        },
        "extraction_rules": EXTRACTION_RULES,
        "harvest_stats": {
            "strings_extracted_by_kind": dict(sorted(harvest.strings_by_kind.items())),
            "fen_like_candidate_strings": harvest.candidates,
            "accepted_candidate_strings": harvest.accepted_strings,
            "unique_fens_harvested": len(harvested_set),
            "acceptance_routes": dict(sorted(harvest.routes_count.items())),
            "rejections_by_category": dict(sorted(harvest.rejections.items())),
            "rejection_examples": {
                cat: examples for cat, examples in sorted(harvest.rejection_examples.items())
            },
            "files_scanned": harvest.files_scanned,
            "files_unreadable": harvest.files_unreadable,
            "files_by_category": dict(sorted(harvest.per_category_files.items())),
        },
        "audit": {
            "window_scan_acceptances": [
                {"fen": fen, "examples": examples}
                for fen, examples in sorted(harvest.window_examples.items())
            ],
            "turn_placeholder_expansions": harvest.placeholder_examples,
            "two_field_padding": {
                "accepted": harvest.routes_count.get("whole-2field-padded", 0),
                "examples": harvest.padded_examples,
                "conflicts_with_attested_full_forms": padding_conflicts,
            },
            "board_only_rejections": board_only_audit,
            "castling_canonicalization_events": {
                k: v for k, v in sorted(harvest.events.items())
                if k.startswith("castling_canonicalized:")
            },
            "castling_original_forms_kept": {
                k: v for k, v in sorted(harvest.events.items())
                if k.startswith("castling_original_form_kept:")
            },
            "turn_placeholder_expansions_count": {
                k: v for k, v in sorted(harvest.events.items())
                if k.startswith("turn_placeholder_expanded:")
            },
            "ep_outside_rank_3_6_events": {
                k: v for k, v in sorted(harvest.events.items())
                if k.startswith("ep_outside_rank_3_6:")
            },
            "two_token_window_scan_would_add": two_window_extra_audit,
        },
        "output": {
            "path": out_path,
            "count": len(ordered),
            "sha256": out_sha,
            "added_beyond_v1": added_beyond_v1,
            "missing_v1": len(missing_v1),
            "missing_v1_examples": missing_v1[:AUDIT_EXAMPLE_CAP],
            "v1_subset_verified": not missing_v1,
            "harvested_unique": len(harvested_set),
            "harvested_already_in_v1": overlap,
            "v1_unique": len(v1.unique),
            "sort_order": "codepoint (C-locale byte order for ASCII)",
            "line_ending": "LF",
        },
        "harvested_fens": [
            {
                "fen": fen,
                "in_v1": fen in v1_set,
                "routes": sorted(harvest.routes.get(fen, set())),
                "sources": [
                    {
                        "worktree": ref.worktree,
                        "path": ref.path,
                        "kind": ref.kind,
                        "first_line": ref.first_line,
                        "occurrences": ref.occurrences,
                    }
                    for ref in sorted(harvest.fens[fen], key=lambda r: r.key())
                ],
            }
            for fen in sorted(harvested_set)
        ],
    }

    with open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
        fh.write("\n")

    return {
        "v1_path": v1.path,
        "v1_sha256": v1.sha256,
        "v1_lines": v1.lines,
        "v1_unique": len(v1.unique),
        "worktrees": [info["path"] for info in worktree_infos],
        "files_scanned": harvest.files_scanned,
        "harvested_unique": len(harvested_set),
        "harvested_already_in_v1": overlap,
        "added_beyond_v1": added_beyond_v1,
        "missing_v1": len(missing_v1),
        "out_path": out_path,
        "out_count": len(ordered),
        "out_sha256": out_sha,
        "manifest_path": manifest_path,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the morue sealed-panel exclusion list (v2).")
    parser.add_argument("--v1", default=DEFAULT_V1_PATH,
                        help="existing v1 exclusion list (four-field FENs, one per line)")
    parser.add_argument("--out", default=DEFAULT_OUT_PATH,
                        help="output path for the v2 exclusion list")
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST_PATH,
                        help="output path for the JSON source manifest")
    parser.add_argument("--worktree", action="append", default=None,
                        help="source worktree (repeatable); defaults to the 8 public candidate worktrees")
    parser.add_argument("--expect-v1-sha256", default=None,
                        help="fail if the v1 file's sha256 differs from this value")
    args = parser.parse_args(argv)

    worktrees = tuple(args.worktree) if args.worktree else DEFAULT_WORKTREES
    summary = build(
        v1_path=args.v1,
        worktrees=worktrees,
        out_path=args.out,
        manifest_path=args.manifest,
        expect_v1_sha256=args.expect_v1_sha256,
    )

    print("v1:            %s" % summary["v1_path"])
    print("v1 sha256:     %s" % summary["v1_sha256"])
    print("v1 lines:      %d (unique %d)" % (summary["v1_lines"], summary["v1_unique"]))
    print("worktrees:     %d scanned, %d files" % (len(summary["worktrees"]), summary["files_scanned"]))
    print("harvested:     %d unique FENs (%d already in v1)"
          % (summary["harvested_unique"], summary["harvested_already_in_v1"]))
    print("output:        %s" % summary["out_path"])
    print("output count:  %d" % summary["out_count"])
    print("output sha256: %s" % summary["out_sha256"])
    print("added beyond v1: %d" % summary["added_beyond_v1"])
    print("missing v1 keys: %d (must be 0; superset enforced)" % summary["missing_v1"])
    print("manifest:      %s" % summary["manifest_path"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
