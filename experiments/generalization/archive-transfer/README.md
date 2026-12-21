# Transferring archived forecasts to the calendar

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

How much of a change in score comes from changing the roster alone? We keep the original forecasts fixed, use the same fallback on both sides, and switch rosters. [Protocol](protocol.md)

## Run after the combined calendar replay

Use the Python 3.11 calendar environment and a new output directory. Run at the source checkout root.

```sh
python -B experiments/archive-transfer/transfer.py --kit .replay/calendar/artifacts/AlphaSolar-Bench-v1.1.0.zip --run .replay/calendar --out .replay/archive-transfer
```

`--kit` also accepts the extracted `.replay/calendar/kit` directory. The code verifies the input files, matches both UTC timestamps, and passes partial CSVs to [the calendar scorer](../../support/benchmark/compare.py). An independent calculation with Python's standard library checks the denominators and point estimates. `transfer.csv` and `transfer.json` contain aggregates only.

## What was attempted?

A is the archived Surya plus scalar Ridge readout for Wind and Dst, or Chronos-2 for the two spacecraft. B is the original reference reconstructed on the old roster. The source-trained AR uses the opposite spacecraft's training data. Spacecraft labels below denote the target.

| Target | Original roster | A present | A absent inside roster | Outside roster, neither attempted here | Calendar measured / total | Paired measured | Measured fallback A / B |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D1 Wind | 491 | 346 | 145 | 201 | 671 / 692 | 346 | 325 / 180 |
| D2 Dst | 8,055 | 6,058 | 1,997 | 705 | 8,760 / 8,760 | 6,058 | 2,702 / 705 |
| D3 Solar Orbiter | 443 | 443 | 0 | 79 | 419 / 522 | 381 | 38 / 38 |
| D3 Parker Solar Probe | 268 | 268 | 0 | 550 | 349 / 818 | 224 | 125 / 125 |

An absent archive row gives no evidence of the cause. In particular, no computation failure rate can be inferred. D1's 201 dates outside its original roster include 192 with incomplete input and nine with complete input but missing verification. All 21 missing Wind targets remain unscored. D3 retains observations and missing outcomes on its original roster.

## Differences in RMSE

Positive values favor B. The paired column uses only measured cases with both forecasts. The other two columns apply the same fallback within the original roster and then across the new calendar. They use all measured outcomes in their respective rosters. Brackets give paired 95% resampling intervals on the current calendar.

| Target and reference B | Paired | Original roster with fallback | Calendar with fallback |
| --- | ---: | ---: | ---: |
| Wind vs Ridge96 (nT) | +0.054 [−0.120, +0.228] | +0.123 | +0.089 [−0.085, +0.290] |
| Dst vs tree (nT) | +0.503 [+0.180, +0.868] | +1.501 | +1.251 [+0.730, +1.825] |
| Solar Orbiter vs AR (km/s) | +6.35 [+3.89, +8.92] | +6.35 | +5.56 [+3.23, +7.92] |
| Parker Solar Probe vs AR (km/s) | +11.45 [+8.89, +14.00] | +11.45 | +7.08 [+5.33, +8.84] |

The default fallback is persistence for Wind and Dst, with the training target mean for a missing latest Wind value. Both D3 directions use 400 km/s. Every added date receives the same prediction on both sides. Paired scores stay fixed. The gap between policies shrinks in each row because of changes in measured support, per-orbit day weights for D3 and the square root in RMSE. The added cases tell us nothing about how either underlying model would have predicted them.

For both D3 directions, AR has lower measured policy RMSE, but the full-calendar sign remains unresolved. With each missing truth shared by the two methods and restricted to [125, 1000] km/s, MSE differences span [−2481, +4102] and [−539, +2054] (km/s)², respectively. Sampling intervals and these sensitivity bounds answer different questions.

## Source and checks

The four archive submissions come from `r2/predictions/{c1,c2}/surya_plus_scalar_ridge.csv` and `c5/results/chronos2.csv` in the registered fixed core kit. The calendar supplies the reference predictions on the original `origins/*.csv` keys. The Wind reference retains unmodified calendar-batch predictions. Three values differ from the original batch by at most 1.78 × 10⁻¹⁵ nT. All paired point estimates match `expected_table.json` within absolute tolerance 10⁻¹⁰. The old table serves only as a check.

Intervals are recomputed with the calendar's resampling units, which can change their endpoints relative to earlier releases. Wind uses 27-day blocks within years, Dst uses 28-day circular blocks within years and each D3 direction resamples complete target orbits. No new forecasts, historical targets or independent tests have been added.
