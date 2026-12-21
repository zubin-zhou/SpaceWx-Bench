# What changes when input requirements exclude forecast dates?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

An input gate can remove dates before a forecast is even requested. This analysis separates two questions. How hard were those dates for one fixed reference? How much does changing the issuance rule affect a service that must return a prediction? The same dates and paired sampling draws support both questions. Error units and the original evaluation weights are preserved for each task.

[Study protocol](protocol.md) · [D1 and D3 calendars](../../support/benchmark/issue_grid/README.md) · [D2 calendar](../../support/benchmark/dst_grid/README.md)

## Reproduce

Use Python 3.11 and NumPy 2.2.6 from the calendar replay environment. After the combined replay, run the following at the root of the source checkout. Choose an unused output directory for the analysis. Pass the same directory to the verification script.

```sh
python -B experiments/calendar-selection/analyze.py --d1 .replay/calendar/input-grid/d1 --d2 .replay/calendar/dst-grid --d3 .replay/calendar/input-grid/d3 --out .replay/selection
python -B experiments/calendar-selection/verify.py --d1 .replay/calendar/input-grid/d1 --d2 .replay/calendar/dst-grid --d3 .replay/calendar/input-grid/d3 --out .replay/selection
```

Existing separate calendar runs also work. Supply the two directories with `ledger.csv` and `scores.json` for D1 and D3. The D2 directory contains `inputs/grid.csv`, `baselines/grid.csv` and `study.json`. Only the registered three-hour D2 grid enters the comparison.

The analysis checks the frozen source identities and writes `selection.csv`, `policy.csv` and `report.json`. The verification script checks the two tables against the JSON, reconstructs D2 selection intervals using block multiplicities, compares matched original estimates and intervals, and recomputes loss contributions from the ledgers. It writes `verification.json`. All outputs are aggregates or checksums.

## Selection and observed difficulty

Each group uses the same forecast rule for its error comparison. Wind uses the training target mean for each annual fold. Dst uses persistence based on the latest eligible Dst, available on every issue. Both spacecraft use 400 km/s. A positive gap means larger RMSE on measured cases excluded by the original input gate. The two D3 directions are labeled by target.

| Target | Retained, measured / total | Excluded, measured / total | Retained RMSE | Excluded RMSE | Excluded minus retained, 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| D1 Wind (nT) | 491 / 500 | 180 / 192 | 4.66 | 3.14 | −1.52 [−2.90, −0.16] |
| D2 Dst (nT) | 8,055 / 8,055 | 705 / 705 | 26.41 | 40.53 | +14.11 [−7.29, +38.99] |
| D3 Solar Orbiter (km/s) | 381 / 443 | 38 / 79 | 116.51 | 126.24 | +9.74 [−25.15, +37.21] |
| D3 Parker Solar Probe (km/s) | 224 / 268 | 125 / 550 | 84.21 | 101.89 | +17.68 [−3.79, +38.69] |

The D2 gap changes to −1.97 [−8.55, +4.89] nT after excluding 26 verification hours tagged to the May 2024 episode. Of those hours, eight failed the input gate. An exploratory constant zero Dst forecast changes from +11.26 [−10.12, +35.12] to −4.70 [−11.47, +2.90] nT under the same exclusion. These intervals include zero. A missing input alone does not determine whether measured targets are harder. The reference and the time period matter.

## Issuance and measured policy loss

Each expanded method exactly matches its strict counterpart on all common issues. Only the handling of unavailable inputs changes. On the full measured calendar, both sides receive the same fallback whenever they abstain. For D1 and D2 this is the latest eligible target value, with the D1 training target mean when even that value is missing. D3 uses 400 km/s.

| Target | Common measured | New forecasts, measured / total | Measured weight of new forecasts | Expanded minus strict policy RMSE, 95% interval |
| --- | ---: | ---: | ---: | ---: |
| D1 Wind (nT) | 491 | 180 / 192 | 26.83% | −0.34 [−0.55, −0.18] |
| D2 Dst (nT) | 8,055 | 705 / 705 | 8.05% | −0.69 [−1.15, −0.27] |
| D3 Solar Orbiter (km/s) | 381 | 15 / 16 | 3.78% | −1.14 [−3.15, +0.29] |
| D3 Parker Solar Probe (km/s) | 224 | 37 / 88 | 10.08% | −1.50 [−2.87, −0.18] |

D1 fills each missing input with its training feature mean. A stronger fallback using a field-only Ridge when possible reduces the policy gap to −0.007 [−0.083, +0.047] nT. D2 uses the same fitted tree's routing for missing values. Its gap remains −0.52 [−0.93, −0.22] nT after removing the tagged episode, even as the difficulty estimate changes sign. D3 allows the same source-trained AR to issue with only the latest speed. It still cannot issue on 63 Solar Orbiter and 462 Parker Solar Probe dates without that measurement.

Let the new set contain observed cases where only the expanded method issued. `new_measured_weight` is its total weight under the full measured metric. `new_conditional_mse_gap` is the squared-error difference on that set divided by its mass after applying those same weights. Their product equals `measured_mse_gap` because both policies are equal elsewhere. This decomposition is in squared units. In D3 each observed orbit receives equal weight and observed days share their own orbit's weight. Reweighting only the orbits with new forecasts would change the identity.

## Uncertainty and scope

Sampling intervals resample 27-day blocks within D1 issue years, 28-day circular moving blocks within D2 issue years, and entire target orbits in D3. These historical estimates are conditional on the observed outcomes and fitted methods. D3 has one unknown target with different policy forecasts on Solar Orbiter and 51 on Parker Solar Probe. Allowing each unknown speed in [125, 1000] km/s while keeping the same truth for both policies identifies the sign of the full-calendar MSE gap for Solar Orbiter only. `calendar_lower_mse` and `calendar_upper_mse` give these conditional D3 bounds in (km/s)². D1 has no assumed physical ceiling for unknown truth, and D2 has complete verification. No task's RMSE or ranking is pooled with another.
