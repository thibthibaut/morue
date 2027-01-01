# Per-loss critical positions

| # | suite | SF Elo | morue | result | ply | critical FEN | morue move | SF best | swing (cp) | morue static | SF static | static diff | pieces | class |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | book | 2500 | W | 0-1 | 12 | `rnbq1rk1/pp2bppp/8/3pQ3/P7/1N6/1PP2PPP/R1B1KB1R w KQ - 4 7` | c2c4 (c4) | e5h5 | 673 | 0 | -64 | 64 | 26 | positional/eval (no immediate tactic) |
| 2 | book | 2500 | W | 0-1 | 46 | `6k1/2B5/3P1n2/6bp/1r2pp2/7P/P1RN2PK/8 w - - 5 24` | c2c5 (Rc5) | c2c4 | 201 | 101 | 85 | 16 | 15 | positional/eval (no immediate tactic) |
| 4 | book | 1800 | W | 0-1 | 8 | `2r4r/pp1b3p/3Qp3/1k1p2P1/3PN2b/3q4/P4P1P/R4RK1 w - - 7 5` | d6d7 (Qxd7+) | f1b1 | 246 | -285 | 286 | -571 | 21 | eval misjudgment |
| 6 | book | 1800 | W | 0-1 | 0 | `3qr1k1/3bppb1/3p2p1/ppr3B1/2nNPQ1P/1B3P2/PPP5/1K1R3R w - - 0 1` | h4h5 (h5) | f4g3 | 118 | 75 | 49 | 26 | 26 | positional/eval (no immediate tactic) |
| 11 | book | 1800 | B | 1-0 | 5 | `r5k1/ppp3b1/6R1/3n4/3P4/8/PP3PPP/5RK1 b - - 0 3` | d5f4 (Nf4) | a8e8 | 90 | 160 | 36 | 124 | 16 | eval misjudgment |

## Class counts

- positional/eval (no immediate tactic): 3
- eval misjudgment: 2

## Notes

- game 0 (book sf2500): TIMING NOISE: morue move took 0.399s (movetime 0.15s); swing 640cp without immediate material loss; static diff 64cp
- game 2 (book sf2500): swing 184cp without immediate material loss; static diff 16cp
- game 4 (book sf1800): morue static -285 vs SF static 286 (diff -571cp)
- game 6 (book sf1800): swing 108cp without immediate material loss; static diff 26cp
- game 11 (book sf1800): morue static 160 vs SF static 36 (diff 124cp)
