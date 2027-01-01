# Class-count diff: old report vs regenerated (canonical endgame)

Old rule (pre-hardening make_report): endgame iff `pieces <= 8 or (queens == 0 and npm <= 1600)`. Canonical rule (e8_common.is_endgame, all fixed tools): endgame iff non-pawn material <= 2400 (= morue KING_TAPER_CAP). Note: eval_compare's phase buckets already used npm <= 2400 historically, so they are unaffected by this fix.

| game | old class | new class | changed | old-rule endgame | canonical endgame | pieces | npm | queens | static diff |
|---|---|---|---|---|---|---|---|---|---|
| 0 | positional/eval (no immediate tactic) | positional/eval (no immediate tactic) | no | False | False | 26 | 5760 | 2 | 64 |
| 2 | positional/eval (no immediate tactic) | endgame misunderstanding | YES | False | True | 15 | 2300 | 0 | 16 |
| 4 | eval misjudgment | eval misjudgment | no | False | False | 21 | 4780 | 2 | -571 |
| 6 | positional/eval (no immediate tactic) | positional/eval (no immediate tactic) | no | False | False | 26 | 5760 | 2 | 26 |
| 11 | eval misjudgment | endgame misunderstanding | YES | False | True | 16 | 2150 | 0 | 124 |

## Class counts

| class | old | new | delta |
|---|---|---|---|
| endgame misunderstanding | 0 | 2 | +2 |
| eval misjudgment | 2 | 1 | -1 |
| positional/eval (no immediate tactic) | 3 | 2 | -1 |

