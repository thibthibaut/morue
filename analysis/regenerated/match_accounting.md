# Corrected match accounting (regenerated from historical PGNs)

Historical games re-played from PGN with python-chess; termination detected with max_plies=160. 'Old' = as recorded by the pre-hardening tool; 'corrected' = after re-classification.

| cut | n | old (recorded) | corrected | delta |
|---|---|---|---|---|
| total | 24 | 6W-5L-13D+0adj | 6W-5L-12D+1adj | draw -1, adjudicated +1 |
| suite=book | 12 | 3W-5L-4D+0adj | 3W-5L-3D+1adj | draw -1, adjudicated +1 |
| suite=endgame | 12 | 3W-0L-9D+0adj | 3W-0L-9D+0adj | — |
| sf2500 | 8 | 1W-2L-5D+0adj | 1W-2L-5D+0adj | — |
| sf1800 | 16 | 5W-3L-8D+0adj | 5W-3L-7D+1adj | draw -1, adjudicated +1 |
| book sf2500 | 4 | 0W-2L-2D+0adj | 0W-2L-2D+0adj | — |
| book sf1800 | 8 | 3W-3L-2D+0adj | 3W-3L-1D+1adj | draw -1, adjudicated +1 |
| endgame sf2500 | 4 | 1W-0L-3D+0adj | 1W-0L-3D+0adj | — |
| endgame sf1800 | 8 | 2W-0L-6D+0adj | 2W-0L-6D+0adj | — |

## Adjudicated games: 1

- **game 9** (book sf1800, morue Black): 160 plies, game NOT over at the cap. Final FEN `1k6/4b3/7p/7P/1p4B1/1P2p3/5p2/5K2 b - - 15 81`; morue material balance 200 cp, npm 660 (canonical endgame: True), opposite-colored bishops: True, halfmove clock 15. Recorded as '1/2-1/2'/'draw' → corrected to adjudicated.

## Verification of normal games: 23/23 recorded results match the replayed final board exactly (result and color-aware morue_result).

