# Reading the results

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

All numbers below are retrospective. [Methods and denominators](METHODS.md) · [Evidence of table drift](TABLE.md) · [Data sources and terms](SOURCES.md)

## Does the file association matter outside the original US dates?

The update follows the forecast only when it continues the recent trend, with a midpoint for uncertain direction. Positive gain favors the rule over using the reading. The gain column uses every scored use. The final three columns concern only complete reports. They count the first number of whole reports whose loss can erase the advantage under each information set.

| Panel | Scored / scheduled | Mean gain in sfu | Complete files | Linked | Month | Month and reading |
|---|---:|---:|---:|---:|---:|---:|
| N96 | 18,627 / 18,630 | 0.464 | 6,072 | 266 | 234 | 264 |
| B01 | 12,696 / 12,696 | 0.326 | 3,356 | 114 | 101 | 114 |
| B13 | 15,063 / 15,063 | 0.499 | 4,574 | 292 | 250 | 289 |
| N15 | 8,760 / 8,760 | 0.233 | 2,880 | 92 | 79 | 90 |
| N24 | 3,012 / 3,012 | 0.963 | 981 | 131 | 107 | 130 |

* Only 22 February 1996 lacks verification. The full-calendar gain is bounded by [0.46369, 0.46433] sfu after rounding. The earlier US whole-file erasing count is 91 on all scored uses and 92 on complete files. The older results are unchanged.
* The width of the conflict interval runs from 0.39% to 2.45% of the file count. All five pooled panels show a strict gap, as do all 56 deletions of a decision year with at least one complete file. Two boundary years have none. Only **30 of 48 complete decision years** show the gap. Eight have equal positive thresholds and ten lack a positive initial gain. Overlap, shared targets, and different lead times preclude a head-to-head agency ranking.
* On 3,293 shared target triples for N96/B01, the linked and monthly counts are 119/103 and 112/99. For N15/B13 the 2,694 common triples give 95/81 and 85/76. For N24/B13 the 912 common triples give 119/97 and 114/91. Both the two-step restriction and the alternative clock tests preserve pooled separation. The later Belgian panel has only 316 complete reports at 12:30 UTC, versus 4,574 at 13:00 and 4,877 at 14:00.
* No single percentage produces the primary conflict in more than two panels. None of the six inherited rates (0, 1, 5, 10, 25 and 100%) does so for direction versus reading. Across the 210 rate-by-comparison cells there are three discrepancies. B01 trend differs at 1%, B13 midpoint at 10%, and N24 direction versus midpoint at 5%. At 10%, the B13 midpoint has +0.0055 sfu with links and −0.0337 with month alone.
* The midpoint also shows pooled separation in all five panels. Direction loses to the midpoint on average in N96 and B01. The simultaneous quarter bands for direction versus midpoint all include zero. Capping the proposed change yields a 147/147 tie in N24 and distinct thresholds in the other four panels. Adding the reported reading to month narrows the primary gaps to 0–3 reports. It also makes many records unique. This is a metadata result, not a claim about physical causation.
* Simultaneous bands for the five direction gains are positive in both within-year resampling specifications. Letting year weights vary includes zero for B01 and N15 at 56 days and at whole years. The original N15 result with 56-day blocks also included zero. In repeated month and quarter draws, the separation recurs in 9,997 and 9,994 of 10,000 draws in N15 and in all draws in each other panel. This is sensitivity to historical composition, not a confidence statement about a future threshold.

## How much can a product substitution change the result?

For N24, 860 of the original 981 complete files have both replacement products. Of those 860, 849 agree, two differ in the forecast and nine in the current reading. The fixed calendar is larger. Among its 3,012 uses there are 2,585 shared pairs, 364 lost, 18 added, and 45 with neither. Both sides use the same earlier RSGA history.

| Change to the current input | Gain in sfu | Difference from original |
|---|---:|---:|
| None | 0.9631 | 0 |
| Only the reading | 0.8855 | −0.0777 |
| Only the forecast | 0.9011 | −0.0621 |
| Both, latest | 0.5775 | −0.3856 |
| Both, earliest | 0.5868 | −0.3763 |
| Both, excluding zeros | 0.6655 | −0.2976 |
| Both, excluding messages below 40 sfu | 0.8953 | −0.0679 |

Lost uses, added uses and common-value differences contribute −0.0722, −0.2399 and −0.0735 sfu respectively to the latest contrast. The 21-comparison simultaneous bands for the total are [−0.888, 0.117] and [−0.816, 0.045] with months and quarters. The 28- and 56-day checks also span zero. The short calendar-year reweighting does not. The conclusion is about the observed reconstruction.

Four low-value dates contribute 932 of the 1,161.5 sfu net loss summed across uses. The test retains all four. The screening check was chosen after inspecting the inputs, and dropping a record also changes coverage.

| Date | DAYPRE forecast | RSGA forecast | Signed change summed over the date, sfu |
|---|---|---|---:|
| 2024-02-27 | 8/5/5 | 170/175/170, archived the following day | −448 |
| 2025-02-07 | 185/182/18 | 185/182/180 | −120 |
| 2026-07-04 | 0/0/0 | unavailable values | −265 |
| 2026-08-22 | 120/115/11 | 120/115/110 | −99 |

NCEI checks cover all four RSGA copies and the latter three DAYPRE vectors. The first DAYPRE is from IEM. We infer no corrected numbers. The check of all eligible split-product editions finds 23 decision dates with multiple pairings, 13 with different daily gains. Under a single pairing per date the exact range for the latest comparison's **alternative gain** is [0.5649, 0.5994] sfu. This range addresses version ambiguity alone. The corresponding RSGA gain is 0.9631. Conditional on the 2,579 shared uses after the 40 sfu screen, the difference instead ranges from −0.0157 to +0.0246. Neither a universal product penalty nor a real delivery effect follows.
