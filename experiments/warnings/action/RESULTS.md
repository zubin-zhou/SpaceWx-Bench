# What changes a decision?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Numbers below are fixed-sample calculations. The primary unit is a scheduled target at a specified lead. A positive **gain** is old loss minus updated loss. The D2 selection tables give costs with the opposite sign. Policies, seasons and all controls are in the machine-readable results.

## A forecast service with three leads

For the recent report clock, 3,012 scheduled uses share 985 exposed reports. The hazard is an additional delay up to 3,542 seconds. This can remove the current pair while leaving all 26,892 eligible reuses of earlier information within their deadlines. The smallest earlier-use slack is 10,141 seconds. Model fits are fixed under this temporary outage scenario.

| Old to new | Gain, sfu | Whole files to erase | Same k files, selective uses | k per lead | Worst-gain gap at full budget, sfu |
|---|---:|---:|---:|---:|---:|
| History to history plus forecast | 1.484 | 220 | 216 | 193 | 0.246 |
| Offset history to offset plus forecast | 0.868 | 108 | 107 | 95 | 0.251 |
| Reading to forecast | 0.407 | 18 | 18 | 16 | 0.326 |
| Reading to midpoint | 0.570 | 74 | 73 | 65 | 0.190 |
| Reading to history plus forecast | −0.357 | 0 | 0 | 0 | 0.420 |
| Reading to offset plus forecast | 0.908 | 64 | 63 | 57 | 0.351 |
| Reading to fixed direction rule | 0.963 | 131 | 128 | 104 | 0.126 |

The regression increment addresses whether a report adds information to that model. A large increment does not establish that it is the right model to deploy. The observation alone beats the augmented history model in the point comparison. A simpler direction rule improves on the observation. After the initialization year, the ordinary and two robust selectors on the recent calendar choose that same direction rule for both later years across both feedback sources and all six budgets. The uncertainty model matters for some guarantees without changing every choice.

## Identical lead summaries, different decision

Restrict the demonstration to 981 complete recent files, each containing three forecasts. Discard file identities within each decision month but retain the whole list of paired losses per lead and month. For an illustrative budget of 200 files, the linked archive guarantees at least +0.0780 sfu for history plus forecast over history. Another matching of the same anonymous records permits −0.0199. The first erasing counts are 220 and 196. Requiring all three keys is solely a control. On the original schedule, the two corresponding budgets for a whole report and three independent rosters are 220 and 193. The union of independent rosters can exceed the file budget.

On 2,880 earlier complete files, the corresponding monthly counts are 365 and 310. Including all keys, the whole-file and per-lead counts are 365 and 303. K is a sensitivity parameter, never a measured failure rate.

## Time, absolute magnitudes and negative results

* Earlier reports use printed issue times in a separate simulation, with 8,760 scheduled keys over 2015 through 29 December 2022. The primary gain is 0.201 sfu. The recent gain is 1.484 sfu. The cancellation gaps are 0.0387 and 0.2464 sfu. The whole-file erasing count exceeds the per-lead count in every individual target year, including the two partial years. It also exceeds it after every tested block deletion. The budgets themselves vary widely. Annual percentages cannot be transferred as service guarantees.
* In the separate 105-position sensitivity family, a sufficient positive margin at 5% of report dates survives all four specifications in both panels. This is a post hoc family of sufficient lower bounds for the pooled model increment. The data do not establish this rate in the field. The lack of a positive simultaneous lower bound at a larger fraction does not prove that the gain failed.
* A different question asks whether one late set can reverse all ten gains beyond half of each nominal improvement. In the recent pool, separate losses can reach at least 55.75% in every dimension while one set reaches at most 43.14% jointly. The earlier joint bound is 85.70% to 85.71%, already above half. None of the eleven individual target years reproduces the pooled recent separation at half. The earlier deletion and sampling limitations still apply. Comparing the upper bound using the old fixed prices with the separate extrema gives ten positive simultaneous lower limits in absolute units on the recent clock at both scales, but not in relative units or on the earlier clock. Those prices already used recent outcomes. Do not treat this as fresh confirmation of a chosen optimum.
* The two recent issue clocks differ in one available report, 27 February 2024. For the augmented history model that changes one direct input per lead and 624 later forecasts per lead through annual training, even with identical later input vectors. The mean absolute displacement stays under 0.026 sfu at each lead. Large counts of changes can coexist with small effects.

## Selecting with gaps

On 130,408 D2 verification keys in 1981–2025 the validation rule changes the following year's choice of model and stream in 20, 15, 15 and 12 of 45 years for Dst, Kp, entry and occupancy respectively at 48 to 24 h. The corresponding scheduled minus complete validation costs on the later calendar are −0.236 nT RMSE, −0.00267 Kp RMSE, −0.0000585 and −0.004704 Brier. All occupancy changes precede 1997. Three of the 96 comparison positions are constant. None of the other 93 excludes zero in either simultaneous band. In the separate comparison to fixed candidates, 31 of 72 contrasts favor scheduled selection at both scales. No task and lead pair beats all six candidates at both scales. The January–September 2026 prefix is separate.

## How far does availability evidence go?

Of 759 HTTP 200 index entries, 230 match reconstructed payloads from 216 documents. Seven near-window replays also match the reconstructed bytes by SHA-256 and parsed value. Only three are by the current decision on the recent radio test and two on the earlier test. Treating those three recent documents as guaranteed still permits −0.6632 sfu in the worst case. Even choosing additional confirmations after seeing outcomes needs at least 62 more to ensure a strictly positive gain if all other files may miss. This is a bound on evidence, not an estimate of receipt.

For D4 and D5, adversarial daily switching between the two published archives yields ranges covering zero in 2023–25. Both ranges stay positive in January–September 2026. Separately, all 738 dated NASA CCMC mirror files were retrieved. There are 721 matches to 319 NCEI identities after the stated header replacement. On 161 common decisions the NCEI rule takes the last slot on 158 days. Adding exact third-site matching alone leaves scores unchanged. Adding its file modification clock reduces this to 11 days, changing 147 chosen slots but only nine Kp forecasts and 18 event probabilities. The Kp gain changes from −0.00414 to zero. The event Brier gain shrinks from 0.001165 to 0.000217. This third clock describes an additional archival restriction. There is no claim that 147 messages reached a user late.
