# E4-a follow-up archival scope and median correction

Master audit: 2027-01-01. Documentation only; no engine or project analysis script was executed for publication. Independent median/F3 recomputation used only the existing text inputs.

## Source and publication identity

- Local source documents before correction:
  - `E4a-GATE-ANALYSIS.md` SHA-256 `bafaf523c6538de57f1dc41ad8c390b66e786fa527e6f41cdc2f3d1b962e2de2`.
  - `E4a-GATE-RECOMMENDATION.md` SHA-256 `2bd2e4c31689cc7bff916fa5785d38f260dc6799563aa6031430eb9cc41f4d1a`.
- Corrected documents published here:
  - `e4a-gate-analysis.md` SHA-256 `dd4dead1f3df8e035b4369e70d77031ad6abd464324696cccec7ec641e660f68`.
  - `e4a-gate-recommendation.md` SHA-256 `081b5dd66a661eedb72f80b0d77e7c5965b13abb71a323194643c77ccd1d29f1`.
- `e4a-raw-manifest.sha256` SHA-256 `e128ef093c2f8983fa7d69962638d5d340f58cd5b8787d415def4304d4679517` records every local raw file’s identity. Raw files remain local/unpublished; the manifest is identity evidence, not a claim that their contents are reproduced here.

## Median correction

The local draft called `+0.103 @d7` and `+0.196 @d8` medians. They are lower-middle order statistics. Independent recomputation from `e4a-raw/ref-bench-d678.txt` and `v2-bench-d678.txt` using the log-interpolation and even-n median definitions in `e4a-raw/plyeq_analysis.py:45-65` gives:

| depth | n | correct median |
|---|---:|---:|
| d6 | 6 | 0.000000000000000 |
| d7 | 6 | 0.115497611503072 |
| d8 | 6 | 0.220433982432597 |

The primary results are unchanged:

- all-measured combined d8 median, n=20: **0.145807301317459**;
- measured book+endgame median, n=10: **0.131165614230527**;
- sorted measured 8th/9th values: **0.245207063565723 / 0.307636765177826**;
- robust median bound with six constructed book A/B analyses pending: **0.276421914371775 < 0.30** (the document’s ≤0.2765 display is conservative).

Master verification output: `/Users/thibaut/ws/morue-supervision-20270101T205443Z/e4a-median-verification.txt`.

## Completed versus pending

- Completed h2h tallies: book **8.0/16 = 50.0%** (2W 2L 12D), endgame **9.5/18 = 52.777…%** (3W 2L 13D), derived combined **17.5/34 = 51.470588…%**. Both h2h logs have DONE markers.
- Integrity: **30/30** oracle score+bestmove identities; **117/120** measured endgame+oracle score+bestmove+depth identities, zero bestmove divergences, and three score-only 1 cp drifts.
- Pending: all six constructed book positions lack complete A/B pairs. `ruy_lopez` has A-only d1–9 and `sicilian` A-only d1–8; all B arms are absent; `qgd`, `french`, `kid`, and `english` have no rows. `ab_book.log` ends without DONE. “Pending” does not mean never executed.
- The F3/PARK conclusion is robust to those pending cells. No CPU is authorized to close them, and any combination requires a new pre-registered experiment and gate. Standalone PVS remains **PARK / NO-GATE**, not merge-ready.
