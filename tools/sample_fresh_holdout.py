#!/usr/bin/env python3
"""Sample the pre-registered, sealed fresh holdout for the morue HL paper.

The production input is the nested lichess eval JSONL dump, streamed through
``zstd -dc``.  A non-.zst ``--input`` is deliberately supported as plain JSONL
so tests can use small synthetic fixtures.  This program only samples data; it
never invokes morue or any other engine.

Only aggregate counts are written to progress logs.  The output TSV contains
newly sampled rows, but exclusion files (including the old sealed holdout) are
read only as normalized keys and are never logged or copied to output.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time
from typing import Any


# These values are part of the pre-registration, not tunable parameters.
SEED = 20_270_101
PRODUCTION_N = 232_000
REQUESTED_N = PRODUCTION_N
MIN_DEPTH = 30
MAX_ABS_CP = 2_000

DEFAULT_INPUT = "~/data/lichess_db_eval.jsonl.zst"
DEFAULT_OUTPUT = "~/data/fresh_holdout_232k.tsv"
DEFAULT_PUBLIC_EXCLUSIONS = "~/data/panel_exclusions.fen"
DEFAULT_OLD_HELDOUT = "~/data/sample_heldout.tsv"

# The approved v3 exclusion manifest supplies the expected SHA-256 and count
# at run time.  No stale audit values are embedded in the production tool.

PROGRESS_INTERVAL = 1_000_000


class ProtocolError(RuntimeError):
    """An error whose message is safe to show without emitting row data."""


@dataclass(frozen=True)
class Candidate:
    """One qualified, unique, nonexcluded position."""

    fen: str
    cp: int
    depth: int


def normalize_fen(fen: str) -> str:
    """Return the identity key: board, turn, castling, and en-passant fields.

    Halfmove and fullmove counters are intentionally discarded.  No chess
    legality or material filter is applied here; those would be additional
    protocol changes and are not part of this pre-registration.
    """

    if not isinstance(fen, str):
        raise ValueError("FEN is not text")
    fields = fen.split()
    if len(fields) < 4:
        raise ValueError("FEN has fewer than four fields")
    return " ".join(fields[:4])


def _integer(value: Any) -> int | None:
    """Accept JSON integers, but not booleans or lossy numeric coercions."""

    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _primary_pv(evaluation: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Get the primary (first) PV from a nested lichess eval entry.

    Secondary PVs are not labels and are never mined for a more convenient
    score.  The production schema has ``pvs`` on every eval entry.
    """

    pvs = evaluation.get("pvs")
    if not isinstance(pvs, list) or not pvs:
        return None
    primary = pvs[0]
    return primary if isinstance(primary, Mapping) else None


def extract_label(record: Mapping[str, Any]) -> tuple[int, int] | None:
    """Return ``(depth, cp)`` using canonical ``hl_measure.py`` semantics.

    Each entry is filtered **before** selection: depth must be at least 30,
    the primary PV must be nonempty and contain an integer ``cp``, and that cp
    must satisfy ``abs(cp) <= 2000``.  The deepest qualifying entry wins;
    ties retain the first source entry.  Consequently, a deeper invalid or
    out-of-range entry falls back to a shallower qualifying entry.  A valid cp
    remains valid when a ``mate`` key coexists on the same PV; mate-only PVs
    simply fail the cp-present filter.
    """

    if not isinstance(record, Mapping):
        return None
    evaluations = record.get("evals")
    if not isinstance(evaluations, list):
        return None

    selected: tuple[int, int] | None = None
    for evaluation in evaluations:
        if not isinstance(evaluation, Mapping):
            continue
        depth = _integer(evaluation.get("depth"))
        if depth is None or depth < MIN_DEPTH:
            continue
        primary = _primary_pv(evaluation)
        if primary is None or "cp" not in primary:
            continue
        cp = _integer(primary.get("cp"))
        if cp is None or abs(cp) > MAX_ABS_CP:
            continue
        # All canonical filters have passed for this entry.  Strictly greater
        # preserves the first entry when depths tie.
        if selected is None or depth > selected[0]:
            selected = (depth, cp)

    return selected


@contextmanager
def open_input(path: Path, input_format: str = "auto") -> Iterator[Iterator[str]]:
    """Yield lines from plain JSONL or from ``zstd -dc`` for compressed input."""

    selected_format = input_format
    if selected_format == "auto":
        selected_format = "zstd" if path.suffix.lower() == ".zst" else "plain"
    if selected_format == "plain":
        with path.open("r", encoding="utf-8") as handle:
            yield handle
        return
    if selected_format != "zstd":
        raise ProtocolError(f"unknown input format: {selected_format}")

    # Do not use a shell: the required decompressor is exactly zstd -dc.
    # stderr is discarded so a decompressor diagnostic can never become a
    # row-data log.  The exit status is checked after the stream is consumed.
    process = subprocess.Popen(
        ["zstd", "-dc", str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        bufsize=1024 * 1024,
    )
    assert process.stdout is not None
    try:
        yield process.stdout
        return_code = process.wait()
        if return_code != 0:
            raise ProtocolError(f"zstd -dc failed with exit status {return_code}")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()


def sha256_file(path: Path) -> str:
    """Hash a file without printing any of its contents."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _key_from_exclusion_line(line: str, line_number: int, path: Path, tsv: bool) -> str | None:
    """Parse one exclusion key, never including the source line in errors."""

    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    # Public files are normally one FEN per line.  Accepting a TSV first
    # column as well makes the key reader unambiguous for either fixture kind.
    field = line.rstrip("\r\n").split("\t", 1)[0]
    if tsv and field.strip().lower() == "fen":
        return None
    try:
        return normalize_fen(field)
    except ValueError:
        raise ProtocolError(f"invalid exclusion key at {path} line {line_number}") from None


def load_exclusion_keys(path: Path, *, tsv: bool = False) -> tuple[set[str], int]:
    """Load normalized keys and return ``(keys, nonblank_key_rows)``."""

    keys: set[str] = set()
    rows = 0
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            key = _key_from_exclusion_line(line, line_number, path, tsv)
            if key is None:
                continue
            rows += 1
            keys.add(key)
    return keys, rows


def load_exclusions(
    public_path: Path | None,
    old_heldout_path: Path | None,
    *,
    expected_public_sha256: str | None = None,
    expected_public_count: int | None = None,
) -> dict[str, Any]:
    """Load public and old-sealed keys, exposing only aggregate metadata."""

    public_keys: set[str] = set()
    old_keys: set[str] = set()
    public_rows = 0
    old_rows = 0
    public_sha256: str | None = None
    public_hash_verified = False
    public_count_verified = False

    if public_path is not None:
        public_sha256 = sha256_file(public_path)
        if expected_public_sha256 is not None:
            if public_sha256 != expected_public_sha256:
                raise ProtocolError("public exclusion SHA-256 mismatch")
            public_hash_verified = True
        public_keys, public_rows = load_exclusion_keys(public_path)
        if expected_public_count is not None:
            if len(public_keys) != expected_public_count:
                raise ProtocolError(
                    "public exclusion key count mismatch: "
                    f"expected {expected_public_count}, got {len(public_keys)}"
                )
            public_count_verified = True

    if old_heldout_path is not None:
        # This is the only operation performed on the old sealed file.  Only
        # its first-column FEN keys enter this set; rows and labels are never
        # printed, included in errors, or copied to the fresh output.
        old_keys, old_rows = load_exclusion_keys(old_heldout_path, tsv=True)

    return {
        "public_keys": public_keys,
        "old_keys": old_keys,
        "all_keys": public_keys | old_keys,
        "public_rows": public_rows,
        "old_rows": old_rows,
        "public_sha256": public_sha256,
        "public_hash_verified": public_hash_verified,
        "public_count_verified": public_count_verified,
    }


class AlgorithmR:
    """Algorithm R with exactly one randrange call per post-initial offer."""

    def __init__(self, n: int, seed: int = SEED, *, rng: Any | None = None) -> None:
        if n <= 0:
            raise ValueError("reservoir size must be positive")
        self.n = n
        self.rng = rng if rng is not None else random.Random(seed)
        self.reservoir: list[Any] = []
        self.rows_seen = 0
        self.randrange_calls = 0

    def offer(self, item: Any) -> None:
        """Offer one eligible row; initial fill uses no random calls."""

        self.rows_seen += 1
        if len(self.reservoir) < self.n:
            self.reservoir.append(item)
            return

        # rows_seen is the 1-based index of this post-initial row.  There is
        # intentionally exactly one call here, whether or not it replaces.
        slot = self.rng.randrange(self.rows_seen)
        self.randrange_calls += 1
        if slot < self.n:
            self.reservoir[slot] = item

    def finish(self) -> list[Any]:
        if len(self.reservoir) != self.n:
            raise ProtocolError(
                f"insufficient eligible rows: requested {self.n}, got {len(self.reservoir)}"
            )
        return self.reservoir


def reservoir_sample(items: Sequence[Any] | Iterator[Any], n: int, seed: int = SEED) -> list[Any]:
    """Convenience wrapper used by tiny synthetic Algorithm R tests."""

    sampler = AlgorithmR(n, seed)
    for item in items:
        sampler.offer(item)
    return sampler.finish()


def sample_records(
    lines: Iterator[str] | Sequence[str],
    *,
    n: int,
    seed: int = SEED,
    exclusion_keys: set[str] | frozenset[str] = frozenset(),
    progress_interval: int = PROGRESS_INTERVAL,
    progress_logger: Any | None = None,
) -> tuple[list[Candidate], dict[str, int]]:
    """Stream JSONL records through filtering, pre-dedup, exclusion, and R."""

    sampler = AlgorithmR(n, seed)
    seen: set[str] = set()
    counts = {
        "input_rows": 0,
        "qualified_rows": 0,
        "unique_qualified_rows": 0,
        "duplicate_count": 0,
        "exclusion_count": 0,
        "eligible_rows": 0,
        "invalid_rows": 0,
        "final_n": 0,
        "randrange_calls": 0,
    }

    for line in lines:
        if not line.strip():
            continue
        counts["input_rows"] += 1
        try:
            try:
                record = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise ProtocolError(f"invalid JSON at input row {counts['input_rows']}") from None
            if not isinstance(record, Mapping):
                counts["invalid_rows"] += 1
                continue

            label = extract_label(record)
            if label is None:
                continue
            try:
                fen = normalize_fen(record.get("fen"))
            except ValueError:
                counts["invalid_rows"] += 1
                continue

            # qualified_rows is measured after label and four-field FEN validity,
            # but before deduplication and exclusions.
            counts["qualified_rows"] += 1
            if fen in seen:
                counts["duplicate_count"] += 1
                continue
            seen.add(fen)

            # Exclusion is also before reservoir sampling.  Since seen is updated
            # first, exclusion_count counts unique qualified keys, not repeated
            # source rows; duplicate_count separately counts repeated rows.
            if fen in exclusion_keys:
                counts["exclusion_count"] += 1
                continue

            depth, cp = label
            sampler.offer(Candidate(fen=fen, cp=cp, depth=depth))
            counts["eligible_rows"] += 1
        finally:
            # This is outside the filtering branches so progress advances even
            # when a long run of rows is unqualified or duplicate.
            if (
                progress_logger is not None
                and progress_interval > 0
                and counts["input_rows"] % progress_interval == 0
            ):
                progress_logger(counts)

    reservoir = sampler.finish()
    counts["unique_qualified_rows"] = len(seen)
    counts["final_n"] = len(reservoir)
    counts["randrange_calls"] = sampler.randrange_calls
    expected_calls = max(0, counts["eligible_rows"] - n)
    if counts["randrange_calls"] != expected_calls:
        raise ProtocolError("Algorithm R randrange call-count verification failed")
    return reservoir, counts


def verify_output(
    path: Path,
    *,
    public_keys: set[str] | frozenset[str],
    old_keys: set[str] | frozenset[str],
    expected_n: int,
) -> dict[str, int]:
    """Re-read only the newly written output and verify count/uniqueness/overlap."""

    rows = 0
    seen: set[str] = set()
    public_overlap = 0
    old_overlap = 0
    overlap = 0
    all_exclusions = public_keys | old_keys
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            fields = line.rstrip("\r\n").split("\t")
            if len(fields) != 2 or len(fields[0].split()) != 4:
                raise ProtocolError(f"output verification failed at row {line_number}")
            try:
                key = normalize_fen(fields[0])
                cp = int(fields[1])
            except ValueError:
                raise ProtocolError(f"output verification failed at row {line_number}") from None
            if abs(cp) > MAX_ABS_CP:
                raise ProtocolError(f"output verification failed at row {line_number}")
            if key in seen:
                raise ProtocolError("output verification found duplicate keys")
            seen.add(key)
            rows += 1
            if key in public_keys:
                public_overlap += 1
            if key in old_keys:
                old_overlap += 1
            if key in all_exclusions:
                overlap += 1
    if rows != expected_n:
        raise ProtocolError(f"output verification row count mismatch: expected {expected_n}, got {rows}")
    if overlap != 0:
        raise ProtocolError(f"output verification overlap is nonzero: {overlap}")
    return {
        "rows": rows,
        "unique_keys": len(seen),
        "public_overlap": public_overlap,
        "old_overlap": old_overlap,
        "overlap": overlap,
    }


def _atomic_tsv_write(path: Path, reservoir: Sequence[Candidate]) -> Path:
    """Write a temporary TSV beside the destination and return its path."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            for candidate in reservoir:
                handle.write(f"{candidate.fen}\t{candidate.cp}\n")
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return temporary


def _atomic_text_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _sidecar(path: Path, suffix: str) -> Path:
    return path.with_name(path.name + suffix)


def _absolute(path: Path) -> str:
    """Canonicalize a path for alias checks without reading its contents."""

    return os.path.realpath(os.path.abspath(os.path.expanduser(str(path))))


def _optional_path(value: str | None) -> Path | None:
    if value is None or value == "":
        return None
    return Path(value).expanduser()


def _default_production_destinations() -> tuple[Path, Path, Path]:
    output = Path(DEFAULT_OUTPUT).expanduser()
    return output, _sidecar(output, ".sha256"), _sidecar(output, ".meta.json")


def _production_destination_requested(destinations: Sequence[Path]) -> bool:
    """Return whether any resolved destination is a production filename."""

    production = {_absolute(path) for path in _default_production_destinations()}
    return any(_absolute(path) in production for path in destinations)


def _validate_production_request(
    args: argparse.Namespace,
    public_path: Path | None,
    old_path: Path | None,
    destinations: Sequence[Path],
) -> bool:
    """Apply the output-keyed guard; return whether it is production-keyed."""

    if not _production_destination_requested(destinations):
        return False
    if args.force:
        raise ProtocolError("--force is refused for production destinations")
    if args.n != PRODUCTION_N:
        raise ProtocolError(f"production destination requires n={PRODUCTION_N}")
    if public_path is None or _absolute(public_path) != _absolute(
        Path(DEFAULT_PUBLIC_EXCLUSIONS)
    ):
        raise ProtocolError(
            "production destination requires the exact default public exclusions path"
        )
    if old_path is None or _absolute(old_path) != _absolute(
        Path(DEFAULT_OLD_HELDOUT)
    ):
        raise ProtocolError(
            "production destination requires the exact default old heldout path"
        )
    if args.exclusions_sha256 is None or args.exclusions_count is None:
        raise ProtocolError(
            "production destination requires explicit expected exclusion SHA/count"
        )
    if not public_path.is_file():
        raise ProtocolError("production public exclusions file is missing")
    if not old_path.is_file():
        raise ProtocolError("production old heldout is missing")
    return True


def run(args: argparse.Namespace) -> dict[str, Any]:
    """Execute one sampling run and return aggregate-only metadata."""

    started = time.monotonic()
    input_path = Path(args.input).expanduser()
    output_path = Path(args.output).expanduser()
    public_path = _optional_path(args.exclusions)
    old_path = _optional_path(args.old_heldout)
    metadata_path = (
        Path(args.metadata).expanduser()
        if args.metadata
        else _sidecar(output_path, ".meta.json")
    )
    sha_path = (
        Path(args.sha256).expanduser()
        if args.sha256
        else _sidecar(output_path, ".sha256")
    )
    if args.n <= 0:
        raise ProtocolError("requested n must be positive")
    if args.progress_interval < 0:
        raise ProtocolError("progress interval cannot be negative")
    if args.exclusions_count is not None and args.exclusions_count < 0:
        raise ProtocolError("expected exclusion count cannot be negative")

    destinations = [output_path, metadata_path, sha_path]
    production_destination = _validate_production_request(
        args, public_path, old_path, destinations
    )

    # Check all destination aliases before the expensive scan.  Protected-path
    # and distinctness checks come first so an existing file cannot mask them.
    protected = [input_path, public_path, old_path]
    for destination in destinations:
        for path in protected:
            if path is not None and _absolute(destination) == _absolute(path):
                raise ProtocolError(
                    "every destination must differ from every input and exclusion path"
                )
    if len({_absolute(path) for path in destinations}) != len(destinations):
        raise ProtocolError("output, metadata, and SHA-256 destinations must be distinct")
    if not args.force:
        for path in destinations:
            if path.exists():
                raise ProtocolError(f"destination already exists: {path}")

    # Expected audit values are never implicit: there is no hardcoded audit hash
    # or count for either a production destination or a synthetic fixture.
    exclusions = load_exclusions(
        public_path,
        old_path,
        expected_public_sha256=args.exclusions_sha256,
        expected_public_count=args.exclusions_count,
    )
    if production_destination:
        # Defense in depth after the actual file audit: production can never
        # proceed with hash_verified=false, an unverified count, or empty sets
        # that would make the later zero-overlap check vacuous.
        if (
            not exclusions["public_hash_verified"]
            or not exclusions["public_count_verified"]
        ):
            raise ProtocolError("production exclusion SHA/count verification failed")
        if not exclusions["public_keys"] or not exclusions["old_keys"]:
            raise ProtocolError("production exclusion sets must be nonempty")
    print(
        "exclusions "
        f"public_keys={len(exclusions['public_keys'])} "
        f"old_keys={len(exclusions['old_keys'])} "
        f"union_keys={len(exclusions['all_keys'])}",
        file=sys.stderr,
    )

    def progress(counts: dict[str, int]) -> None:
        print(
            "progress "
            f"input_rows={counts['input_rows']} "
            f"qualified_rows={counts['qualified_rows']} "
            f"duplicate_count={counts['duplicate_count']} "
            f"exclusion_count={counts['exclusion_count']} "
            f"eligible_rows={counts['eligible_rows']}",
            file=sys.stderr,
        )

    with open_input(input_path, args.input_format) as lines:
        reservoir, counts = sample_records(
            lines,
            n=args.n,
            seed=SEED,
            exclusion_keys=exclusions["all_keys"],
            progress_interval=args.progress_interval,
            progress_logger=progress,
        )

    temporary = _atomic_tsv_write(output_path, reservoir)
    try:
        verification = verify_output(
            temporary,
            public_keys=exclusions["public_keys"],
            old_keys=exclusions["old_keys"],
            expected_n=args.n,
        )
        output_sha256 = sha256_file(temporary)
        os.replace(temporary, output_path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    elapsed = time.monotonic() - started
    metadata: dict[str, Any] = {
        "source_path": str(input_path),
        "input_format": args.input_format,
        "seed": SEED,
        "algorithm": "R",
        "requested_n": args.n,
        "qualified_rows": counts["qualified_rows"],
        "unique_qualified_rows": counts["unique_qualified_rows"],
        "duplicate_count": counts["duplicate_count"],
        "exclusion_count": counts["exclusion_count"],
        "eligible_rows": counts["eligible_rows"],
        "input_rows": counts["input_rows"],
        "invalid_rows": counts["invalid_rows"],
        "randrange_calls": counts["randrange_calls"],
        "final_n": counts["final_n"],
        "elapsed_seconds": elapsed,
        "output_path": str(output_path),
        "output_sha256": output_sha256,
        "verification_overlap": verification["overlap"],
        "verification_overlap_public": verification["public_overlap"],
        "verification_overlap_old": verification["old_overlap"],
        "verification_unique_keys": verification["unique_keys"],
        "public_exclusions_path": str(public_path) if public_path else None,
        "old_heldout_path": str(old_path) if old_path else None,
        "public_exclusion_keys": len(exclusions["public_keys"]),
        "old_exclusion_keys": len(exclusions["old_keys"]),
        "public_exclusion_rows": exclusions["public_rows"],
        "old_exclusion_rows": exclusions["old_rows"],
        "public_exclusions_sha256": exclusions["public_sha256"],
        "public_exclusions_sha256_verified": exclusions["public_hash_verified"],
        "expected_public_exclusions_sha256": args.exclusions_sha256,
        "expected_public_exclusion_count": args.exclusions_count,
        "public_exclusion_count_verified": exclusions["public_count_verified"],
        "normalization": "board turn castling ep (first four FEN fields)",
        "deduplication": "normalized FEN before reservoir sampling",
        "production_destination_guard": production_destination,
        "split": "none; entire output is sealed for one future confirmation panel",
    }
    _atomic_text_write(sha_path, f"{output_sha256}  {output_path.name}\n")
    _atomic_text_write(
        metadata_path,
        json.dumps(metadata, indent=2, sort_keys=True, allow_nan=False) + "\n",
    )
    print(
        "complete "
        f"input_rows={counts['input_rows']} "
        f"qualified_rows={counts['qualified_rows']} "
        f"duplicate_count={counts['duplicate_count']} "
        f"exclusion_count={counts['exclusion_count']} "
        f"final_n={counts['final_n']} "
        f"verification_overlap={verification['overlap']}",
        file=sys.stderr,
    )
    return metadata


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=DEFAULT_INPUT, help="input JSONL or .zst path")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="output TSV path")
    parser.add_argument(
        "--input-format",
        choices=("auto", "plain", "zstd"),
        default="auto",
        help="auto uses zstd -dc for .zst and plain text otherwise",
    )
    parser.add_argument(
        "--exclusions",
        default=DEFAULT_PUBLIC_EXCLUSIONS,
        help="public previously-used FEN keys; empty string disables for synthetic tests",
    )
    parser.add_argument(
        "--old-heldout",
        default=DEFAULT_OLD_HELDOUT,
        help="old sealed TSV whose first-column keys are excluded; empty disables for tests",
    )
    parser.add_argument(
        "--exclusions-sha256",
        "--expected-exclusions-sha256",
        dest="exclusions_sha256",
        default=None,
        help="expected public-exclusion SHA-256 from the approved manifest",
    )
    parser.add_argument(
        "--exclusions-count",
        "--expected-exclusions-count",
        dest="exclusions_count",
        type=int,
        default=None,
        help="expected normalized public-exclusion key count from the approved manifest",
    )
    parser.add_argument(
        "--n",
        "--sample-size",
        dest="n",
        type=int,
        default=REQUESTED_N,
        help="requested reservoir size (synthetic tests only; production is 232000)",
    )
    parser.add_argument("--metadata", default=None, help="metadata JSON sidecar path")
    parser.add_argument("--sha256", default=None, help="SHA-256 sidecar path")
    parser.add_argument(
        "--progress-interval",
        type=int,
        default=PROGRESS_INTERVAL,
        help="print count-only progress every N input rows; 0 disables",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace existing output sidecars (not permitted for a sealed production panel)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        metadata = run(args)
    except ProtocolError as error:
        # ProtocolError messages are deliberately count/path-only.
        print(f"error: {error}", file=sys.stderr)
        return 2
    except Exception as error:  # Do not risk a traceback containing row data.
        print(f"error: {type(error).__name__} while sampling; no row data emitted", file=sys.stderr)
        return 1
    # Metadata is aggregate-only; no FEN or label is printed to stdout/stderr.
    print(json.dumps(metadata, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
