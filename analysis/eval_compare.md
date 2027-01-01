# morue static eval vs Stockfish static eval

n=187 positions from lost games; diff = morue - SF (cp, White perspective)

overall mean diff 64.5 cp, MAE 279.4 cp, range [-734, 720]


## phase
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| middlegame | 81 | 229.0 | -734 | 720 |
| endgame | 106 | -61.3 | -608 | 557 |

## material_balance
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| black_up | 108 | 150.1 | -734 | 687 |
| white_up | 61 | -74.9 | -608 | 720 |
| even | 18 | 22.4 | -231 | 487 |

## passed_pawns
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| black_passer | 32 | -286.3 | -608 | 568 |
| passers_even | 26 | 245.8 | -562 | 687 |
| no_passers | 49 | 151.6 | -571 | 720 |
| white_passer | 80 | 92.4 | -734 | 491 |

## passer_advance
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| white_advanced_passer | 67 | 248.4 | -608 | 687 |
| no_advanced_passer | 120 | -38.2 | -734 | 720 |

## doubled_pawns
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| none | 187 | 64.5 | -734 | 720 |

## isolated_pawns
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| black_isolated | 20 | 288.7 | -118 | 644 |
| white_isolated | 93 | 124.6 | -734 | 687 |
| none | 74 | -71.7 | -608 | 720 |

## bishop_pair
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| black_pair_only | 23 | 109.0 | -571 | 388 |
| both_or_neither | 164 | 58.2 | -734 | 720 |

## king_exposure
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| white_king_exposed | 5 | 386.8 | 64 | 557 |
| black_king_exposed | 68 | 77.3 | -571 | 720 |
| both_or_neither | 114 | 42.7 | -734 | 687 |

## side_to_move
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| black | 41 | -326.0 | -608 | 720 |
| white | 146 | 174.1 | -734 | 687 |

## piece_count
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| >16 | 61 | 123.8 | -734 | 720 |
| 7-10 | 16 | -112.1 | -455 | 123 |
| 11-16 | 110 | 57.2 | -608 | 687 |

## queens
| bucket | n | mean diff (cp) | min | max |
|---|---|---|---|---|
| queens | 112 | 205.8 | -734 | 720 |
| no_queens | 75 | -146.7 | -608 | 401 |

## top-25 individual disagreements
| FEN | morue | SF | diff |
|---|---|---|---|
| `rr3bk1/5p1p/6p1/n2qp3/2P1P3/4B3/P1N3PP/1R3R1K w - - 0 6` | -755 | -21 | -734 |
| `r5k1/ppp3b1/4Rnp1/3Q4/3P4/8/PP3PPP/5RK1 b - - 0 2` | 980 | 260 | 720 |
| `3b1r1k/5q1P/2Qp2r1/3Pp3/8/P5p1/2P4R/1K5R w - - 0 29` | -150 | -837 | 687 |
| `6k1/pN4pp/2n5/8/P7/2B5/1P2qPPP/3rR1KR w - - 3 21` | 130 | -514 | 644 |
| `4Rbk1/1pR5/p2r1PK1/2p3P1/8/8/8/8 b - - 0 45` | 48 | 656 | -608 |
| `3b1r1k/5q1P/2Qp2r1/3Pp3/6p1/P7/2P1R3/1K5R w - - 4 28` | -140 | -736 | 596 |
| `3b1r1k/7P/2Qp2r1/3Ppq2/8/P5p1/2P3R1/1K5R w - - 2 30` | -150 | -739 | 589 |
| `3b1r1k/7P/2Qp2r1/3Pp3/P7/5qp1/2P3R1/1K5R w - - 1 31` | -155 | -744 | 589 |
| `3b1r1k/6qP/2Qp1r2/3Pp3/6p1/P7/2P5/1K1R3R w - - 0 26` | -135 | -723 | 588 |
| `5bk1/1pR5/p5K1/2p2PP1/8/8/4R3/7r b - - 8 43` | 38 | 626 | -588 |
| `3b1r1k/6qP/2Qp1r2/3Pp1p1/8/P7/2P4R/1K1R4 w - - 2 25` | -135 | -721 | 586 |
| `5r1k/7P/2Qp2r1/3Pp3/P6b/5qp1/2P3R1/1K4R1 w - - 3 32` | -155 | -741 | 586 |
| `3b1r1k/6qP/2Qp2r1/3Pp3/6p1/P7/2P5/1K2R2R w - - 2 27` | -135 | -708 | 573 |
| `2r4r/pp1b3p/3Qp3/1k1p2P1/3PN2b/3q4/P4P1P/R4RK1 w - - 7 5` | -285 | 286 | -571 |
| `3r3k/1Q5P/3p4/3Pp3/q5rb/6p1/2P3R1/1K4R1 w - - 0 43` | -255 | -823 | 568 |
| `4R3/1p1R2bk/p1p3n1/6PP/8/1r3PK1/8/8 b - - 0 20` | -189 | 373 | -562 |
| `4Rbk1/1pR5/p5K1/2p2PP1/8/8/8/3r4 b - - 10 44` | 38 | 597 | -559 |
| `6k1/pN4pp/2n5/8/Pq6/7P/1P3PPK/7R w - - 2 24` | -223 | -780 | 557 |
| `2R5/1p4k1/p2b4/2p2KP1/4RP2/8/3r4/8 b - - 1 30` | -4 | 549 | -553 |
| `3b1r1k/6qP/3p4/3Pp1p1/Q7/P4r2/2P4R/1K1R4 w - - 0 24` | -140 | -687 | 547 |
| `6k1/1N4pp/p1n5/8/Pq6/7P/1P3PPK/1R6 w - - 0 25` | -223 | -765 | 542 |
| `2R5/1p4k1/p2b4/2p3P1/4RPK1/3r4/8/8 b - - 3 31` | 13 | 555 | -542 |
| `5bk1/1pR5/p7/2p2PPK/8/8/4R3/6r1 b - - 2 40` | 46 | 580 | -534 |
| `2R5/1p4k1/p2b4/2p3P1/4RPK1/3r4/8/8 b - - 7 33` | 13 | 544 | -531 |
| `6k1/1N5p/p1n3p1/8/Pq6/7P/1P3PP1/1R4K1 w - - 0 26` | -200 | -726 | 526 |
