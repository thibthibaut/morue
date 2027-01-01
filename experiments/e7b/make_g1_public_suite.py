#!/usr/bin/env python3
"""Build the deterministic public G1 fixed-depth gate suite (E7b-T1 candidate).

NOT RUN against any engine: this script only reads public text files and
writes a FEN list. The G1 gate itself requires a new master CPU token.

Sources: every file under --tree that contains FEN-like strings, EXCLUDING
(a) sealed/fresh-panel protocol material (embedded PANEL_FILES list) and
(b) files added by the candidate PR itself (embedded PR_FILES list), so the
source set is exactly the pre-existing public material on the pinned main
ref. Run it against a clean extraction of that ref for exact reproduction:

    git archive origin/main | tar -x -C /tmp/g1_main_tree
    python3 experiments/e7b/make_g1_public_suite.py \
        --tree /tmp/g1_main_tree --out experiments/e7b/g1_public_suite.fens

Normalization (matches FRESH_HOLDOUT_PROTOCOL.md rule 4): each FEN is
reduced to the four fields `board turn castling ep`; halfmove/fullmove
counters are discarded; castling is canonicalized to KQkq order. Dedup is
by that normalized key. Color reversal replicates the repo's mirror_fen
semantics (src/main.rs): ranks reversed + piece case swapped, side to move
swapped, castling case swapped, en-passant rank mirrored (r -> 9-r).

Output: one canonical 6-field FEN per line ("<board> <turn> <castling> <ep> 0 1"),
unique keys sorted deterministically, each key immediately followed by its
color-reversed form (colors-reversed pairs adjacent for the gate runner);
lines whose key was already emitted are skipped (final dedup).

Strict variants for provenance (recorded in E7b-LOG.md):
  --exclude-src       drop src/ test/gate positions
  --collections-only  only the established collection files
Validation (PR #24 review rounds 2-3):
  --validate-pairs   pair-wise legality filter with python-chess: keep an
                     adjacent color-reversed pair only if BOTH lines pass
                     chess.Board(fen).is_valid(); rejected rows are written
                     to --rejected-out.
  --exclude-terminal pair-wise terminal filter (master ruling): drop a pair
                     if EITHER form has NO legal moves
                     (`not any(board.legal_moves)` — i.e. checkmate or
                     stalemate). DEFINITION TRAP: do NOT use
                     board.is_game_over(), which would also drop
                     insufficient-material positions (KBvK/KNvK/... have
                     legal moves and must be PRESERVED). Terminal rows are
                     written to --terminal-out. The d6 cp/nps gate is
                     undefined on terminal depth-0 nodes, hence the ruling.
  python-chess is a SUITE-TOOLING dependency only (run via
  `uv run --with python-chess==1.999` — distribution 1.999, module
  chess.__version__ 1.11.2); the engine itself remains zero-dependency.
A JSON report (per-source path/category/sha256/unique keys, totals, output
sha256, validation/terminal stats incl. the python-chess versions) is
printed to stdout.
"""
import argparse
import hashlib
import json
import os
import re
import sys

FEN_RE = re.compile(
    r'([1-8pnbrqkPNBRQK]+/){7}[1-8pnbrqkPNBRQK]+\s+[wb]\s+[-KQkq]+\s+'
    r'(?:[a-h][1-8]|-)(\s+\d+\s+\d+)?')

# Sealed/fresh-panel protocol material — never a G1 source (master instruction:
# NO sealed heldout or fresh holdout).
PANEL_FILES = {
    'tools/panel_exclusions.fen', 'tools/panel_exclusions_manifest.json',
    'tools/make_panel_exclusions.py', 'tools/sample_fresh_holdout.py',
    'FRESH_HOLDOUT_PROTOCOL.md', 'PANEL_EXCLUSION_SOURCES.md',
    'tests/test_make_panel_exclusions.py', 'tests/test_sample_fresh_holdout.py',
}
# Files added by this candidate PR — not "existing" public material.
PR_FILES = {
    'E7b-LOG.md', 'E7B-T1-REVIEW-CHECKLIST.md',
    'experiments/e7b/make_g1_public_suite.py', 'experiments/e7b/g1_run_d6.py',
    'experiments/e7b/g1_public_suite.fens',
}
COLLECTION_FILES = {
    'tools/endgame_suite.fen', 'tools/make_endgame_suite.py',
    'experiments/e4/e4c-pin-suite.fen', 'experiments/e4/e4c-pin-suite.tsv',
    'tools/search_eval.py',
    'experiments/e4/e4b-prepared-not-executed/make_book_exits_local.py',
    'experiments/e4/e4b-prepared-not-executed/run_ab.sh',
}

SWAP = str.maketrans('pnbrqkPNBRQK', 'PNBRQKpnbrqk')


def norm_key(fen):
    f = fen.split()
    placement, turn, castling, ep = f[0], f[1], f[2], f[3]
    if castling != '-':
        castling = ''.join(c for c in 'KQkq' if c in castling)
    return (placement, turn, castling, ep)


def reverse_key(k):
    placement, turn, castling, ep = k
    p2 = '/'.join(r.translate(SWAP) for r in placement.split('/')[::-1])
    t2 = 'b' if turn == 'w' else 'w'
    if castling == '-':
        c2 = '-'
    else:
        # re-canonicalize to KQkq order after the case swap so every key
        # (base or reversed) is in canonical form and dedup is exact
        swapped = castling.translate(SWAP)
        c2 = ''.join(c for c in 'KQkq' if c in swapped)
    e2 = '-' if ep == '-' else ep[0] + str(9 - int(ep[1]))
    return (p2, t2, c2, e2)


def canon(k):
    placement, turn, castling, ep = k
    return f"{placement} {turn} {castling} {ep} 0 1"


def categorize(rel):
    if rel.startswith('src/'):
        return 'public test/gate positions (src/)'
    if rel in ('tools/endgame_suite.fen', 'tools/make_endgame_suite.py'):
        return 'endgame collection file'
    if 'pin-suite' in rel:
        return 'gate collection file (SEE pin suite)'
    if rel == 'tools/search_eval.py':
        return 'bench collection file (incl. book exits)'
    if 'book' in rel:
        return 'book-exit file'
    if rel.startswith('experiments/'):
        return 'public experiment log/doc'
    return 'public root doc'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tree', default='.')
    ap.add_argument('--out', required=True)
    ap.add_argument('--exclude-src', action='store_true')
    ap.add_argument('--collections-only', action='store_true')
    ap.add_argument('--validate-pairs', action='store_true',
                    help='pair-wise python-chess Board.is_valid() filter '
                         '(suite-tooling dependency only)')
    ap.add_argument('--rejected-out', default=None,
                    help='where to write rejected rows (default: <out>.rejected)')
    ap.add_argument('--exclude-terminal', action='store_true',
                    help='pair-wise filter dropping pairs where either form has '
                         'NO legal moves (not any(board.legal_moves); NOT '
                         'is_game_over — insufficient material is preserved)')
    ap.add_argument('--terminal-out', default=None,
                    help='where to write terminal rows (default: <out>.terminal)')
    args = ap.parse_args()

    sources = {}
    for root, _, files in os.walk(args.tree):
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, args.tree)
            if rel in PANEL_FILES or rel in PR_FILES:
                continue
            if args.exclude_src and rel.startswith('src/'):
                continue
            if args.collections_only and rel not in COLLECTION_FILES:
                continue
            try:
                data = open(full, 'rb').read()
            except Exception:
                continue
            text = data.decode('utf-8', errors='replace')
            keys = {norm_key(m.group(0)) for m in FEN_RE.finditer(text)}
            if keys:
                sources[rel] = {
                    'category': categorize(rel),
                    'sha256': hashlib.sha256(data).hexdigest(),
                    'unique_keys': len(keys),
                    'keys': keys,
                }

    all_keys = set()
    for s in sources.values():
        all_keys |= s['keys']

    emitted = set()
    lines = []
    for k in sorted(all_keys):
        for kk in (k, reverse_key(k)):
            if kk not in emitted:
                emitted.add(kk)
                lines.append(canon(kk))

    validation = None
    rejected = []
    if args.validate_pairs:
        try:
            import chess
        except ImportError:
            sys.exit('error: --validate-pairs needs python-chess; run via '
                     '`uv run --with python-chess python3 ...` '
                     '(suite-tooling dependency only, not an engine dependency)')
        if len(lines) % 2:
            sys.exit('error: odd line count; cannot pair-validate')
        chess_version = chess.__version__
        kept = []
        pairs_total = len(lines) // 2
        pairs_dropped = 0
        for i in range(0, len(lines), 2):
            pair = lines[i:i + 2]
            ok = True
            for fen in pair:
                try:
                    if not chess.Board(fen).is_valid():
                        ok = False
                        break
                except ValueError:
                    ok = False
                    break
            if ok:
                kept.extend(pair)
            else:
                pairs_dropped += 1
                rejected.extend(pair)
        validation = {
            'python_chess_version': chess_version,
            'pairs_total': pairs_total,
            'pairs_kept': pairs_total - pairs_dropped,
            'pairs_dropped': pairs_dropped,
            'rows_dropped': len(rejected),
        }
        lines = kept
        rejected_out = args.rejected_out or (args.out + '.rejected')
        with open(rejected_out, 'w') as fh:
            fh.write('\n'.join(rejected) + ('\n' if rejected else ''))
        validation['rejected_out'] = rejected_out
        validation['rejected_sha256'] = hashlib.sha256(
            ('\n'.join(rejected) + ('\n' if rejected else '')).encode()).hexdigest()

    terminal = None
    terminal_rows = []
    if args.exclude_terminal:
        try:
            import chess
        except ImportError:
            sys.exit('error: --exclude-terminal needs python-chess; run via '
                     '`uv run --with python-chess==1.999 python3 ...` '
                     '(suite-tooling dependency only, not an engine dependency)')
        if len(lines) % 2:
            sys.exit('error: odd line count; cannot pair-filter terminals')
        kept = []
        pairs_total = len(lines) // 2
        pairs_dropped = 0
        malformed = 0
        for i in range(0, len(lines), 2):
            pair = lines[i:i + 2]
            drop = False
            for fen in pair:
                try:
                    board = chess.Board(fen)
                except ValueError:
                    malformed += 1
                    drop = True
                    break
                # MASTER RULING definition: no legal moves (checkmate or
                # stalemate). NOT is_game_over(): insufficient-material
                # positions (KBvK/KNvK/...) have legal moves and are kept.
                if not any(board.legal_moves):
                    drop = True
                    break
            if drop:
                pairs_dropped += 1
                terminal_rows.extend(pair)
            else:
                kept.extend(pair)
        terminal = {
            'python_chess_version': chess.__version__,
            'definition': 'not any(board.legal_moves) (checkmate/stalemate); '
                          'NOT is_game_over() — insufficient material preserved',
            'pairs_total': pairs_total,
            'pairs_kept': pairs_total - pairs_dropped,
            'pairs_dropped_terminal': pairs_dropped,
            'rows_dropped_terminal': len(terminal_rows),
            'malformed_rows_in_terminal_filter': malformed,
        }
        lines = kept
        terminal_out = args.terminal_out or (args.out + '.terminal')
        with open(terminal_out, 'w') as fh:
            fh.write('\n'.join(terminal_rows) + ('\n' if terminal_rows else ''))
        terminal['terminal_out'] = terminal_out
        terminal['terminal_sha256'] = hashlib.sha256(
            ('\n'.join(terminal_rows) + ('\n' if terminal_rows else '')).encode()).hexdigest()

    out_bytes = ('\n'.join(lines) + '\n').encode()
    with open(args.out, 'wb') as fh:
        fh.write(out_bytes)

    report = {
        'tree': os.path.abspath(args.tree),
        'exclude_src': args.exclude_src,
        'collections_only': args.collections_only,
        'sources': [
            {'path': rel, 'category': s['category'], 'sha256': s['sha256'],
             'unique_keys': s['unique_keys']}
            for rel, s in sorted(sources.items())
        ],
        'total_unique_keys': len(all_keys),
        'suite_lines': len(lines),
        'output': args.out,
        'output_sha256': hashlib.sha256(out_bytes).hexdigest(),
        'validation': validation,
        'terminal': terminal,
    }
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
