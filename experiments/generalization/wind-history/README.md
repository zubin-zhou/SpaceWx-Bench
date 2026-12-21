# Wind at +72 hours across two periods

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Fixed design](protocol.md) · [Input identities](lock.json) · [Rebuild](../../support/reproduce/VERIFY.md) · Public tables

This scalar check asks whether test-time filling of missing inputs has the same benefit on earlier archives. It covers the same D1 target as the main study. It does not test solar images.

| Test years | Scheduled / measured | Complete and measured | Persistence | Field-only Ridge | Target mean |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2007–09 | 547 / 537 | 469 | +0.045 | +0.129 | +0.144 |
| 2023–25 | 547 / 535 | 384 | −0.330 | +0.063 | +0.171 |

Cells are filled minus strict service RMSE in nT on measured targets. Negative favors filling missing test lags with **training feature means**. Both services use the same fit. Strict abstains if any lag is missing, then uses the specified fallback. The field-only fallback requires all magnetic magnitude lags and otherwise uses persistence. Persistence uses the latest eligible magnitude, or the training **target** mean if that value is missing.

Under persistence the paired 95% intervals are [−0.048,+0.157] and [−0.547,−0.124] nT. The recent ordering reverses between persistence and target mean. That reversal does not recur in the earlier period. These short, matched training schemes differ from the four main D1 folds through 2026. No original scores have been replaced.

## Read the outputs

* `summary.csv` separates the same-fit control from a strict multichannel versus field-only comparison. `contributions.csv` partitions mean squared error differences by issuance group. Do not average RMSE gaps across groups.
* `limits.csv` includes the additional original D1 check. For missing field magnitudes in [0,U], each endpoint is an intercept plus slope times U. Under persistence on the original calendar the first tie is possible at U = 96.15 nT. All 15 comparisons remain unresolved with nonnegativity alone. The first fold's training maximum is a diagnostic cap, without the status of a physical bound.
* `clock.csv` compares the recorded COHO and MFI clocks before and after leap days. Five COHO years end on day 365. The missing final day stays missing. The products can share instruments.
* `historical-calendar.csv` and `recent-calendar.csv` contain UTC clocks. The corresponding `-models.csv` files add missing-cell counts and direct forecasts. Blank predictions are abstentions. Verification and persistence values are reconstructed locally.

The combined runner calls `inputs.py`, `forecast.py`, `scores.py` and `check.py`. Checks cover all 1,094 forecast windows, six annual fits and the timing audit. Model training stays within the corresponding era. The recent years were seen during development.
