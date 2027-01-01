# SCOUT3 — Implementation-Ready Experiment Cards (allocation-free)

**Companion to `experiments/scout3.md`.** Three highest-value, non-duplicative cards prioritized for king danger (gap a) and rook activity (gap b) from `ANALYSIS.md`, plus one conversion card (gap c). Each card specifies a mailbox/offset-board algorithm, fixed-size stack storage bounds, symmetry argument, failure modes, and a pre-registered target.

**License & evidence hygiene:** Source repos include no-license projects (zathras, Sirius — no LICENSE file, all-rights-reserved) and MIT-licensed projects (rookie-chess-engine). All formulas below are **math paraphrases with attribution** — no source code is reproduced or ported. All numeric parameters are **published foreign-scale / self-reported values — pre-registered pins only; re-derive or re-tune against morue's own panel before use**. The mailbox algorithms are original pseudocode written for morue's board representation, not translations of external source.

**Morue board representation (verified from `src/board/mod.rs` + `src/eval.rs`):**
- `pieces: [Option<Piece>; 64]`, square index `s = rank*8 + file`, a1=0, h1=7, a8=56, h8=63
- `file = s & 7` (0=a..7=h), `rank = s >> 3` (0=rank1..7=rank8)
- Vertical mirror (color swap): `s ^ 56`; horizontal mirror: `s ^ 7`
- Eval iterates all 64 squares; White-perspective cp (positive = good for White)
- `first_piece_on_ray(s, step) -> Option<(i32, Piece)>` — **no allocation**, use this for ray scans
- `attackers_to(s, color) -> Vec<i32>` — **HEAP ALLOCATES, do not use in eval**
- `is_square_attacked` calls `attackers_to` — **HEAP ALLOCATES, do not use in eval**
- `game_phase()` = sum of non-pawn material (N=320, B=330, R=500, Q=900); `KING_TAPER_CAP=2400`
- No piece lists in current eval — all terms scan `board.pieces[0..64]`

**Rejected ideas (heap allocation or excessive complexity):**
- ~~Scout3 Card 7 (blocked-position flood-fill)~~ — **REJECTED: excessive complexity.** BFS flood-fill needs per-piece reachable-square computation (precomputed 64×64 attack tables = 16 KB or repeated ray scans per piece per square). Fires rarely; cost/benefit unacceptable for an eval-limited engine. Additionally relies on attack detection that heap-allocates via `attackers_to`.
- ~~Scout3 Card 1 (safe vs unsafe check split)~~ — **DEFERRED: duplicative.** Scout2 idea #2 already covered safe-check king safety (Inanis/Voraxis/RIP). Sirius safe-vs-unsafe split is a refinement, not a new signal. The "attacked by 2" map also needs either a 64-entry counter array or heap-allocating `attackers_to` calls.
- ~~Scout3 Card 8 (king-passer proximity tables)~~ — **DEFERRED: duplicative.** E5-c tried king-pawn tropism (failed screen); E4 survey §1.15 covered king centralization. Sirius per-passer Chebyshev tables are a new formulation of a surveyed concept, not a new idea.

---

## CARD A — Uncastled king center-ray + ray-battery penalty (gap a: king danger)

**Loss-analysis target:** Game 0 — Ke1 uncastled, queens on, morue static 0.00 vs SF −64; c4?? opens lines toward own king → −744 (swing 673 cp). Game 4 — black Kb5 advanced, morue −285 vs SF +286 (diff −571). Loss-analysis H1: *"king uncastled/in center while queens on."* MG king PST currently **rewards** Kb1 at +30.

**Sources:**
- rookie-chess-engine `eval_king_safety_side()` — author-documented parameter history (self-reported) ("Run 34", "Games 20, 22 refutation"):
  https://github.com/malikarpit/rookie-chess-engine/blob/main/src/eval/heuristic.cpp
- zathras issue #182 — Eden's original uncastled center king + exponential open-file penalties:
  https://github.com/nczempin/zathras/issues/182

**Published parameter values (rookie — foreign-scale, self-reported; re-derive before use), mg/eg:**

| term | mg | eg | condition |
|---|---|---|---|
| `CENTER_RAY` | −70 | −10 | uncastled king on d/e file, enemy R/Q on same open file with clear ray |
| `CENTER_SEMI_RAY` | −35 | −5 | same but semi-open file |
| `RAY_BATTERY` | −90 | −15 | enemy R/Q on open file directly facing king (any file) |
| `FLANK_BATTERY` | −30 | −5 | enemy R/Q on open file adjacent to king's file |
| `KING_OPEN_FILE` | −40 | −10 | open file on king's file (no R/Q needed) |
| `KING_SEMI_OPEN` | −20 | −5 | semi-open file on king's file |

zathras/Eden original (no-license repo; math paraphrase): uncastled center king −35 on d1/e1/f1, −55 if king walks up; open-file penalty grows exponentially with the number of open files around the king (`−30 * 2^openFiles` — **use rookie's flat per-file values instead, do not reproduce the exponential form**).

**Mailbox algorithm (allocation-free):**
```
fn king_danger(board: &Board, color: Color) -> i32 {
    // Find king square: scan 64 squares (or cache king_sq in Board later)
    let mut ksq: i32 = -1;
    for s in 0..64 {
        if let Some(p) = board.pieces[s] {
            if p.kind == Kind::King && p.color == color { ksq = s as i32; break; }
        }
    }
    if ksq < 0 { return 0; }  // kingless FEN guard

    let kfile = ksq & 7;
    let krank = ksq >> 3;
    let back_rank: i32 = if color == Color::White { 0 } else { 7 };
    let castled = krank == back_rank && (kfile <= 2 || kfile >= 6);
    let mut danger: i32 = 0;

    // Per-file pawn census for king's file + adjacent files (3 files × 8 squares)
    // Stack storage: [i32; 6] = 3 files × 2 colors (own/enemy pawn counts)
    let mut pawn_counts: [i32; 6] = [0; 6];  // [file_offset*2 + 0=own, 1=enemy]
    for df in -1..=1i32 {
        let f = kfile + df;
        if f < 0 || f > 7 { continue; }
        let fi = (df + 1) as usize;  // 0,1,2
        for r in 0..8 {
            let sq = (r * 8 + f) as usize;
            if let Some(p) = board.pieces[sq] {
                if p.kind == Kind::Pawn {
                    if p.color == color { pawn_counts[fi*2] += 1; }
                    else                  { pawn_counts[fi*2+1] += 1; }
                }
            }
        }
    }

    // Scan king's file + adjacent files for enemy R/Q
    // Stack storage: [bool; 3] = enemy heavy present on each file
    let mut heavy_on_file: [bool; 3] = [false; 3];
    for df in -1..=1i32 {
        let f = kfile + df;
        if f < 0 || f > 7 { continue; }
        let fi = (df + 1) as usize;
        for r in 0..8 {
            let sq = (r * 8 + f) as usize;
            if let Some(p) = board.pieces[sq] {
                if p.color != color && (p.kind == Kind::Rook || p.kind == Kind::Queen) {
                    heavy_on_file[fi] = true;
                }
            }
        }
    }

    // Apply penalties per file
    for df in -1..=1i32 {
        let f = kfile + df;
        if f < 0 || f > 7 { continue; }
        let fi = (df + 1) as usize;
        let own_pawns = pawn_counts[fi*2];
        let enemy_pawns = pawn_counts[fi*2+1];
        let open = own_pawns == 0 && enemy_pawns == 0;
        let semi = own_pawns == 0 && enemy_pawns > 0;

        if !open && !semi { continue; }

        // Base open/semi-open file penalty (king's file only)
        if df == 0 {
            danger += if open { KING_OPEN_FILE_MG } else { KING_SEMI_OPEN_MG };
        }

        // Ray battery: enemy R/Q on this file
        if heavy_on_file[fi] {
            if df == 0 {
                // Direct ray: verify clear path from king to the heavy piece
                // Use first_piece_on_ray (no allocation) in both directions
                let step_up = 8;   // toward higher ranks
                let step_dn = -8;  // toward lower ranks
                let clear_up = first_piece_on_ray(ksq, step_up)
                    .map(|(_, p)| p.color != color && (p.kind == Kind::Rook || p.kind == Kind::Queen))
                    .unwrap_or(false);
                let clear_dn = first_piece_on_ray(ksq, step_dn)
                    .map(|(_, p)| p.color != color && (p.kind == Kind::Rook || p.kind == Kind::Queen))
                    .unwrap_or(false);
                if clear_up || clear_dn {
                    if !castled && (kfile == 3 || kfile == 4) {
                        danger += if open { CENTER_RAY_MG } else { CENTER_SEMI_RAY_MG };
                    } else {
                        danger += RAY_BATTERY_MG;
                    }
                }
            } else {
                danger += FLANK_BATTERY_MG;
            }
        }
    }

    // Phase gate: mg only (taper to 0 in endgame via existing phase plumbing)
    // Caller interpolates: danger * phase / KING_TAPER_CAP (clamped)
    danger
}
```

**Fixed-size stack storage bounds:**
- `pawn_counts: [i32; 6]` = 24 bytes (3 files × 2 colors)
- `heavy_on_file: [bool; 3]` = 3 bytes
- Loop variables: ~5 × i32 = 20 bytes
- **Total: < 64 bytes stack, zero heap, zero Vec, zero iterator allocation**
- Square reads: 3 files × 8 squares × 2 passes (pawns + heavy) = 48 array reads + 2 `first_piece_on_ray` calls (≤7 steps each) = ~62 operations per king, × 2 kings = ~124 ops/eval

**Symmetry argument:**
- **White-perspective:** `score += king_danger(board, Black) - king_danger(board, White)` (danger is positive; subtract from the side whose king is endangered). Both calls use identical code with `color` parameter swapped.
- **Mirror symmetry (vertical, `s ^ 56`):** file indices unchanged, rank flipped. `back_rank` is color-relative (0 for White, 7 for Black), so `castled` detection is mirror-invariant. `first_piece_on_ray` steps (+8/−8) swap under mirror but both directions are checked. All file/rank arithmetic is color-agnostic. **Mirror-invariant.**
- **Turn independence:** no reference to `board.turn` anywhere. All checks are static position properties. **Turn-independent.**
- **Horizontal mirror (`s ^ 7`):** kfile changes (f → 7−f), but the algorithm is symmetric in file relationships (df = −1,0,+1 covers both sides). The `kfile == 3 || kfile == 4` center check maps d↔e under horizontal mirror, both included. **Horizontally mirror-invariant.**

**Failure modes:**
1. **Over-penalizing endgame king activity** — gate on phase (mg only, taper via existing `KING_TAPER_CAP` plumbing). Rookie uses `phase < 0.80–0.85`.
2. **"Castled" detection without castling-rights tracking** — morue's `Board` has `CastlingRights` but eval doesn't currently read them. Proxy: `krank == back_rank && (kfile <= 2 || kfile >= 6)` approximates "castled position" without rights. May misclassify a king that walked to g1 without castling. Acceptable for v1.
3. **Ray battery false positives** — `first_piece_on_ray` finds the *first* piece; if it's a friendly piece blocking the ray, no penalty (correct). If the first piece is an enemy R/Q, penalty applies even if a *second* enemy piece is behind it (over-counting). Rare; acceptable.
4. **E2-b lesson:** generic pawn-shield penalty failed. This card is *not* a shield term — it prices *enemy heavy pieces on open files facing the king*, a strictly more specific signal. Do not add shield-pawn-count penalties alongside.
5. **Kingless FENs** — `from_fen` doesn't enforce kings; guard with `ksq < 0 → return 0`.

**Pre-registered target:**
> *"Middlegame bucket (≥20 pieces) `static_mae_dev` improves by ≥0.3% AND no other bucket regresses >+2% AND `static_mae_heldout` does not regress. Reject if any condition fails."*

---

## CARD B — Rook open-file targeting: attacks-king / attacks-queen bonus (gap b: rook activity)

**Loss-analysis target:** Game 2 — Rc5?? vs Rc4! (swing 201 cp), ROOK_TABLE flat ±5–10 cp, Rc4/Rc5 statically identical. Game 11 — morue +160 vs SF +36 (diff +124), active rooks undervalued. Top disagreement −608 cp on `4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8` (passer + rook activity). Loss-analysis H2: *"rook on open file / 7th rank / behind own passed pawn."*

**Why non-duplicative:** E2-d tried a *flat* rook open/semi-open bonus and failed. This card adds a **targeting dimension** — bonus scales when the enemy king or queen is on the same open file — which is a strictly more specific signal. RIP independently publishes `rook_open_file_attacks_king=30` and `rook_open_file_attacks_queen=27` as separate parameters (self-reported values).

**Sources:**
- Rust-In-Pieces `white_rook()` — published targeting parameter values (self-reported):
  https://github.com/tam137/Rust-In-Pieces/blob/master/src/eval_service.rs
- rookie-chess-engine `heuristic.cpp` — boosted open-file weights with documented tuning history ("Official Change 3: derived from Set 5 Champion"):
  https://github.com/malikarpit/rookie-chess-engine/blob/main/src/eval/heuristic.cpp
- Sirius `evaluateRookOpen()` — two-level open/semi-open split:
  https://github.com/mcthouacbb/Sirius/blob/main/Sirius/src/eval/eval_terms.cpp

**Published parameter values (foreign-scale, self-reported; re-derive before use), mg/eg:**

| term | RIP | rookie | Sirius |
|---|---|---|---|
| Rook open file (base) | +27/+37 | +30/+25 | +29/+2 |
| Rook semi-open (base) | +21/+26 | +15/+15 | +19/−1 |
| Open file **attacks king** | +30/0 | — | — |
| Open file **attacks queen** | +27/0 | — | — |
| Rook on 7th rank | +33/+48 | +35/+45 | — |

**Mailbox algorithm (allocation-free):**
```
fn rook_activity(board: &Board, color: Color) -> i32 {
    // Pass 1: per-file pawn census for BOTH colors (shared across all rooks)
    // Stack storage: [i32; 16] = 8 files × 2 colors
    let mut file_pawns: [i32; 16] = [0; 16];  // [file*2 + 0=White, 1=Black]
    // Also track king/queen files for the enemy
    // Stack storage: [i32; 2] = enemy king file, enemy queen file (−1 if absent)
    let mut enemy_king_file: i32 = -1;
    let mut enemy_queen_file: i32 = -1;

    for s in 0..64 {
        if let Some(p) = board.pieces[s] {
            let f = (s & 7) as usize;
            match p.kind {
                Kind::Pawn => {
                    let ci = if p.color == Color::White { 0 } else { 1 };
                    file_pawns[f*2 + ci] += 1;
                }
                Kind::King if p.color != color => { enemy_king_file = (s & 7) as i32; }
                Kind::Queen if p.color != color => { enemy_queen_file = (s & 7) as i32; }
                _ => {}
            }
        }
    }

    let my_color_idx: usize = if color == Color::White { 0 } else { 1 };
    let enemy_color_idx: usize = 1 - my_color_idx;
    let mut score: i32 = 0;

    // Pass 2: score each rook
    for s in 0..64 {
        if let Some(p) = board.pieces[s] {
            if p.kind != Kind::Rook || p.color != color { continue; }
            let f = (s & 7) as usize;
            let rank = (s >> 3) as i32;
            let my_pawns = file_pawns[f*2 + my_color_idx];
            let enemy_pawns = file_pawns[f*2 + enemy_color_idx];

            if my_pawns > 0 { continue; }  // blocked by own pawn, no bonus

            let open = enemy_pawns == 0;
            let base = if open { ROOK_OPEN_MG } else { ROOK_SEMI_MG };
            let mut bonus = base;

            // Targeting: enemy king or queen on the same file
            if enemy_king_file == f as i32 { bonus += ROOK_ATTACKS_KING_MG; }
            if enemy_queen_file == f as i32 { bonus += ROOK_ATTACKS_QUEEN_MG; }

            // 7th rank bonus (relative rank 6 for White, 1 for Black)
            let rel_rank = if color == Color::White { rank } else { 7 - rank };
            if rel_rank == 6 { bonus += ROOK_7TH_MG; }

            score += bonus;
        }
    }

    score
}
```

**Fixed-size stack storage bounds:**
- `file_pawns: [i32; 16]` = 64 bytes (8 files × 2 colors)
- `enemy_king_file`, `enemy_queen_file`: 2 × i32 = 8 bytes
- Loop variables: ~6 × i32 = 24 bytes
- **Total: < 128 bytes stack, zero heap, zero Vec**
- Square reads: 64 (pass 1 census) + 64 (pass 2 rook scan) = 128 array reads/eval (can be fused into the existing eval loop's 64-square scan — zero additional reads if integrated)

**Symmetry argument:**
- **White-perspective:** `score += rook_activity(board, White) - rook_activity(board, Black)`. Both calls use identical code with `color` swapped; `my_color_idx`/`enemy_color_idx` handle the census lookup.
- **Mirror symmetry (vertical, `s ^ 56`):** file indices unchanged. `rel_rank` is color-relative (White: rank, Black: 7−rank), so the 7th-rank check is mirror-invariant. Pawn census is color-tagged, swaps correctly under mirror. **Mirror-invariant.**
- **Turn independence:** no reference to `board.turn`. **Turn-independent.**
- **Horizontal mirror (`s ^ 7`):** file indices map f → 7−f. The census array is indexed by file, so entries swap correctly. King/queen file tracking is file-agnostic. **Horizontally mirror-invariant.**

**Failure modes:**
1. **E2-d failed with flat open-file bonus** — this card's hypothesis is that *targeting* (king/queen on file) is the missing signal. If the base bonus alone failed, targeting may not rescue it. Pre-register small bars; be ready to reject.
2. **Double-counting with ROOK_TABLE PST** — morue's ROOK_TABLE has ±5–10 cp values that partially price centralization. The open-file bonus is orthogonal (file-based, not square-based) but may interact. Measure combined effect.
3. **Rook on 7th can be trapped** — rookie has `W_TRAPPED_ROOK={150,150}` as a counter-term. If 7th-rank bonus overvalues trapped rooks, add a simple "no escape squares" check in v2.
4. **Enemy king file detection with two kings** — kingless FEN guard: `enemy_king_file == −1` means no bonus. Promoted queens: only tracks *one* enemy queen file (last one found). Multiple queens rare; acceptable for v1.
5. **Census pass cost** — 64 extra square reads if not fused with the main eval loop. Fuse into the existing `for (square, piece) in board.pieces.iter().enumerate()` loop to eliminate the extra pass.

**Pre-registered target:**
> *"Endgame bucket (<10 pieces) `static_mae_dev` improves by ≥0.3% AND middlegame bucket (10–19 pieces) does not regress >+2% AND `static_mae_heldout` does not regress. Reject if any condition fails."*

---

## CARD C — Eden trade-down bonus: incentive to trade pieces when ahead (gap c: conversion)

**Loss-analysis target:** Game 2 — Rc4! forces ...Rxc4 Nxc4 (trading rooks while ahead with d6 passer) for +169, while passive Rc5 allows counterplay. morue didn't prefer the trade. Game 11 — morue +160 vs SF +36 (material overvaluation, +124 cp). Top disagreement −734 cp: black up ~800 material but uncoordinated, morue counts face value. Loss-analysis H2: *"when ahead, prefer trades."*

**Why non-duplicative:** ICCA scout #4 mentioned "trade pieces, not pawns, when ahead" via Chess 4.5 *material hashing*. This is a **different mechanism**: a continuous bonus proportional to how much material has already been traded off, no hash table needed. zathras merged this as PR #183 (Eden heuristic port).

**Sources:**
- zathras `Evaluator.h` lines 530–545 (merged implementation):
  https://github.com/nczempin/zathras/blob/main/zathras_lib/src/Evaluator.h
- zathras issue #179 (original Eden formula documentation):
  https://github.com/nczempin/zathras/issues/179
- zathras PR #183 (merge):
  https://github.com/nczempin/zathras/pull/183

**Published formula (Eden, via zathras — math paraphrase, not source code):**

The trade-down bonus is a continuous function of total non-king material. When one side leads by more than a threshold (author value: ~105 cp) and the position meets an endgame material gate, the leading side receives a bonus that *increases* as total material *decreases*. The author's parameterization, expressed mathematically:

> bonus = clamp( (C₁ − (M_white + M_black − C₂)) / C₃, 0, C₄ )

where M_white and M_black are the sides' material sums, and the author's published constants are C₁=8000, C₂=500, C₃=100, C₄=74. The leading-side threshold is ~105 cp. The function is applied with opposite sign depending on which side leads.

Attribution: formula and constants as published in zathras issue #179 and merged in PR #183, originating from the Eden engine. zathras has no LICENSE file (all-rights-reserved); this is a mathematical paraphrase for research purposes, not a code reproduction.

At total endgame material ~4000 cp: bonus ≈ 45 cp. At ~1000 cp: bonus ≈ 74 cp (capped). The *less* material on board, the *bigger* the bonus for the side ahead.

**Mailbox algorithm (allocation-free, original pseudocode for morue's board):**

The computation requires only the two material sums (already accumulated in morue's existing 64-square eval loop) and the game phase (already computed). The mathematical steps are:

1. Gate: if `game_phase >= KING_TAPER_CAP` (2400), return 0 — not yet an endgame.
2. Compute `total = white_material + black_material`.
3. Determine the leading side and the lead margin. If neither side leads by more than the threshold (~105 cp), return 0.
4. Compute the raw bonus from the mathematical formula above using the leading side's perspective.
5. Clamp the bonus to `[0, cap]` (author cap: 74).
6. Return `+bonus` if White leads, `−bonus` if Black leads (White-perspective).

All constants (C₁=8000, C₂=500, C₃=100, C₄=74, threshold=105) are **author-chosen values for the author's material scale — re-derive for morue's scale before use**. The endgame gate (`phase < KING_TAPER_CAP`) is a morue-specific proxy, not from the source.

**Fixed-size stack storage bounds:**
- `white_mat`, `black_mat`, `total`, `diff`, `bonus`: 5 × i32 = 20 bytes
- **Total: < 32 bytes stack, zero heap, zero additional square reads** (material totals already computed in the main eval loop)

**Symmetry argument:**
- **White-perspective:** formula returns positive when White is ahead, negative when Black is ahead. Directly additive to the White-perspective score.
- **Mirror symmetry (vertical, `s ^ 56`):** material values are color-agnostic (same `material_value()` for both colors). Swapping colors swaps `white_mat`/`black_mat`, which negates the result. **Mirror-antisymmetric (correct for White-perspective).**
- **Turn independence:** no reference to `board.turn`. **Turn-independent.**
- **Integer division truncation:** Rust `/` truncates toward zero. The raw bonus formula can produce negative intermediate values at high material; the clamp to `[0, cap]` handles this — negative intermediates become 0. **No sign asymmetry from division.**

**Failure modes:**
1. **Incentivizes trading into drawn endgames** — e.g., trading into K+B vs K. Guard: apply trade-down bonus *before* E5-b's drawish scales so the scale zeroes it out. Or exclude pawnless signatures explicitly.
2. **Threshold/cap re-derivation** — the author's 105 cp threshold and 74 cp cap are chosen for the author's material scale. morue uses P100/N320/B330/R500/Q900 (same nominal values as zathras). Start with the author's constants as pre-registered pins; re-derive via morue's own tuning harness before trusting them.
3. **Conflict with RIP `endgame_scale_drawish=4%`** — RIP scales *down* when ahead with no pawns by ≤minor; Eden scales *up* the bonus for trading down. Opposite directions for pawnless endgames. Test independently; do not combine without evidence.
4. **`isEndgame` gate definition** — zathras uses per-side piece-count thresholds. The `phase < KING_TAPER_CAP` proxy (total non-pawn material < 2400) is simpler but may activate too early/late. Measure the activation rate on dev sample.
5. **Partially covered by ICCA scout #4** — the *concept* (trade when ahead) was mentioned via Chess 4.5 hashing. This continuous formulation is mechanistically distinct but addresses the same chess principle. Flag in experiment log.

**Pre-registered target:**
> *"Endgame bucket (<10 pieces) `static_mae_dev` improves by ≥0.5% AND equal bucket (|label|<100) does not regress >+2% AND `static_mae_heldout` does not regress. Reject if any condition fails."*

---

## Summary

| Card | Gap | Loss-analysis evidence | Stack bytes | Extra square reads | Pre-registered target bucket |
|---|---|---|---|---|---|
| A — Uncastled center-ray + ray battery | (a) king danger | Game 0 (swing 673), Game 4 (diff −571) | <64 | ~124 (2 kings) | middlegame ≥0.3% |
| B — Rook open-file targeting | (b) rook activity | Game 2 (swing 201), Game 11 (diff +124), −608 cp passer+rook | <128 | 0 if fused | endgame ≥0.3% |
| C — Eden trade-down bonus | (c) conversion | Game 2 (Rc4! trade), Game 11 (+124 overval), −734 cp face-value | <32 | 0 (reuses material sum) | endgame ≥0.5% |

**Rejected (heap/excessive complexity):** scout3 Card 7 (blocked flood-fill), scout3 Card 1 (safe-vs-unsafe checks, duplicative + heap-allocating attack detection), scout3 Card 8 (king-passer proximity, duplicative of E5-c/E4 §1.15).

**Suggested implementation order:** Card C (simplest, zero extra reads, directly targets conversion failure) → Card B (low complexity, targets rook activity gap) → Card A (medium complexity, targets largest single swing in loss analysis).

---

*Documentation only. No engine source modified. All formulas are math paraphrases with attribution — no source code is reproduced or ported from external projects (some of which are no-license/all-rights-reserved). Mailbox algorithms are original pseudocode for morue's board representation. All numeric parameters are published foreign-scale / self-reported values — re-derive or re-tune before use.*
