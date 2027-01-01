# D1 and D3 on fixed issue calendars

Input availability is a property of a submitted method. Here we choose test dates from time and orbital geometry, then record inputs, forecasts and verifying observations separately. The expanded tables preserve the original public results. The old tasks and archived paper still use the original rosters.

[Study design](protocol.md) · [D3 geometry and sensitivity](d3/protocol.md) · [Provider credits and terms](../../../../SOURCES.md) · Results and independent checks

## Reproduce

Run from the repository root in two environments. `PY39` and `PY311` stand for the Python executables in the respective environments. Use fresh output paths. We verified Windows x64 CPU with Python 3.9.2 and 3.11.14. The original fixed kit is a ZIP, and the D3 code is part of this source checkout.

```sh
PY39 -m pip install -r benchmark/r2/requirements-c1.txt
PY311 -m pip install -r benchmark/c5/core/requirements.txt
PY311 -B reproduce/fetch_release.py core
PY311 -B benchmark/issue_grid/replay.py --kit .replay/artifacts/AlphaSolar-Bench-v1.1.0.zip --python-d1 PY39 --run .replay/input-grid
PY311 -B benchmark/issue_grid/check.py --run .replay/input-grid --out .replay/input-checks.json
```

The replay checks 219 Wind files, 14 spacecraft annual files and two JPL vector tables. It reuses `.replay/observations` for downloads. For offline reconstruction supply both `--wind DIRECTORY` containing the exact Wind files and `--spacecraft DIRECTORY` containing the COHOWeb and Horizons files with their receipt JSONs. A source revision or numerical mismatch can block exact replay. Keep the matching source cache. The source manifest inside the kit and [spacecraft receipts](../c5/core/results/receipts.json) provide the original identities.

Each task writes `ledger.csv` for evaluation and `scores.json` for the study. D1 writes `issues.csv` and `features.csv`. D3 writes `solo-features.csv` and `psp-features.csv` with keys, orbital geometry, coverage counts and the 24 historical radial speeds. Empty cells encode missing data. Use only information available by issue time. Never use a ledger, a later feature row, a label or a future coverage flag as a model input. This is an open historical reconstruction. Archive clocks do not certify delivery at issue time.

## Score a method

Use [the blank templates](../origins) with exactly `issue_utc,target_utc,prediction`. Keep the actual UTC keys and submit one finite prediction per issued row. Omit an entire row to abstain. Single submissions need `--partial` if incomplete. Two-model comparison accepts partial submissions. The single-model command uses the strict model as B. All differences use A minus B. Lower RMSE is better.

| Task | Scheduled / verified | Single-model reference | Common fallback |
| --- | ---: | --- | --- |
| [wind-field-grid](../origins/wind-field-grid.csv) | 692 / 671 | Ridge96 on complete histories | `persistence`, with training mean if the latest field is missing |
| [psp-to-solo-grid](../origins/psp-to-solo-grid.csv) | 522 / 419 | Source AR under the original input gate | `fixed-400` km/s |
| [solo-to-psp-grid](../origins/solo-to-psp-grid.csv) | 818 / 349 | Source AR under the original input gate | `fixed-400` km/s |

```sh
PY311 -B benchmark/score.py --task wind-field-grid --run .replay/input-grid --csv .replay/input-grid/d1/filled.csv --out .replay/wind.json
PY311 -B benchmark/compare.py --task wind-field-grid --run .replay/input-grid --a .replay/input-grid/d1/filled.csv --b .replay/input-grid/d1/strict.csv --fallback field-ridge --out .replay/wind-sensitivity.json
PY311 -B benchmark/compare.py --task solo-to-psp-grid --run .replay/input-grid --a .replay/input-grid/d3/psp-relaxed_ar_kms.csv --b .replay/input-grid/d3/psp-ar_kms.csv --fallback fixed-400 --out .replay/psp.json
```

Read `submissions`, `by_input_status` and `paired_forecast_scores` before interpreting `paired_fallback_policy_scores_on_known_truth`. A fallback replaces an absent prediction only. No score substitutes a value for an unobserved outcome. An empty shared set has no paired estimate. The D3 comparison additionally reports conditional full-calendar MSE bounds under `d3_missing_truth_sensitivity`. The original `wind-field`, `psp-to-solo` and `solo-to-psp` tasks retain their previous commands and support. [D2 uses a separate replay](../dst_grid/README.md).

## How the calendars were built

**D1.** Forecast Wind field magnitude in nT at +72 h every 48 hours from 2023-01-01 through 2026-10-14 at 00 UTC, on the original grid phase. The target hour must fit inside the original panel ending on October 18. Only 500 of 692 histories have all 96 Wind MFI and SWE input cells. Nine of those and 12 incomplete histories have no verifying field. The original 491 scores use complete, verified cases. The restored 180 measured cases include 148 missing only plasma inputs and 32 with magnetic gaps.

Each annual fold keeps its original time cutoff and complete-case training roster. Inputs are the 24 hours from t−2 to t−25 for field magnitude, plasma speed, proton density and GSM Bz. Dates and lag masks are checked against the public parent ledger. The original batch reproduces every registered Ridge96 prediction bit for bit. Expanding the prediction batch changes three values by at most 1.78 × 10⁻¹⁵ nT. No forecasts are overwritten. `receipt.json` lists these keys and all training identities.

**D3.** Predict the target spacecraft's local radial proton speed in km/s at +24 h. Start with 1,051 Solar Orbiter and 980 PSP daily 00 UTC issues on complete test orbits after the 2023 split. The 50-hour span including inputs and the target hour must lie within one orbit. Determine distance from the JPL trajectory at the midpoint of the hour starting t−2, independent of plasma availability. Keep 0.32 ≤ r < 0.80 AU. Of the dates previously marked as missing the latest speed, 41 Solar Orbiter and 61 PSP dates are outside that range.

The original input rule required a valid latest value, at least 4 valid hours out of 6 and 18 out of 24. D3 now retains in-domain issues before applying those tests. Of 79 Solar Orbiter additions, 63 lack the latest point and 16 have sparse history. Of 550 PSP additions, the counts are 462 and 88. Both tasks use one hour to close an observation and one hour of replay margin. Quality control and split details are in the protocols above.

## Findings and limits

D1 uses the annual training target mean and D3 uses 400 km/s to compare measured difficulty without conditioning the reference on test inputs. D1 resamples 27-day blocks within year. D3 weights target orbits equally and resamples whole orbits. These are pointwise 95% intervals.

!Observed share of excluded issues and reference error on excluded versus retained targets

The D1 difference remains negative after matching the annual mix and after omitting the longest gap of 96 consecutive issues. The persistence contrast includes zero. For D3, neither direction establishes higher reference error on all excluded dates. Only 125 of 550 extra PSP issues have measurements. The estimates describe observable cases for these references.

**Forecast policies.** On measured D1 issues, filling test gaps with the respective feature's training mean gives 4.36 nT, versus 4.70 for the strict model with persistence. The difference is −0.34 [−0.55, −0.18] nT. Switching the fallback to a field-only Ridge on complete field histories, then persistence, reduces the difference to −0.007 [−0.083, +0.047] nT.

The D3 AR needs only the latest point. Allowing it to issue whenever that point exists lowers measured RMSE by 1.14 km/s for Solar Orbiter and 1.50 for PSP under a common 400 km/s fallback. The PSP interval excludes zero. Yet 51 unknown PSP targets have different policy predictions, versus one for Solar Orbiter. If every missing speed lies in [125, 1000] km/s, either policy could lead on the fixed PSP calendar. The Solar Orbiter calendar favors relaxed issuance under this assumption even though its orbit resampling interval includes zero. These checks address different uncertainties. All results use previously examined periods.
