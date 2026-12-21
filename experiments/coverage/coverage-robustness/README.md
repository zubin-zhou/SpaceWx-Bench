# How sensitive is a forecast ranking to the fallback?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

A model and its missed-forecast rule form a service. Compare direct forecasts first, then specify what the service returns when either model abstains. This extension also asks whether a full-calendar ordering persists across plausible missing outcomes and fallback choices.

[Study design](protocol.md) · [Dst-only fit](d2/README.md) · [Helios transfer](external/README.md) · [Independent-input example](../../support/examples/calendar-external/README.md) · Paper and aggregate results

## Rebuild the paper comparisons

Use the [calendar guide](../../support/reproduce/CALENDAR.md) first. Run these commands from the repository root with its Python 3.11 environment, a completed `.replay/calendar` and unused output paths. The core ZIP, extracted kit and exact OMNI2 inputs stay inside that run.

```sh
python -B experiments/coverage-robustness/d2/run.py --run .replay/calendar --out .replay/dst-ridge
python -B experiments/coverage-robustness/d2/verify.py --run .replay/calendar --out .replay/dst-ridge
python -B experiments/coverage-robustness/study.py --run .replay/calendar --ridge .replay/dst-ridge/ridge.csv --out .replay/robustness
python -B experiments/coverage-robustness/verify.py --run .replay/calendar --study .replay/robustness --out .replay/arithmetic.json
python -B experiments/coverage-robustness/check.py --run .replay/calendar --study .replay/robustness --ridge .replay/dst-ridge/ridge.csv --out .replay/cross-check.json
```

The combined study uses a hash lock on the original forecasts and the new Dst-only Ridge. To run only Wind and the spacecraft panels, omit both D2 commands and both `--ridge` arguments. `check.py` compares all 17 policy rows of the full study to the original public scorer, using completed forecast files for alternate rules. It also tests a two-orbit overlap, an empty overlap, invalid timestamps, duplicate forecasts, nonfinite predictions and incomplete fallback files. The arithmetic check independently reconstructs the Wind and spacecraft contributions, block or orbit comparisons and the continuous curves. Keep Python assertions enabled.

To render the paper figure, use a separate plotting environment with Matplotlib 3.9.4.

```sh
python -B experiments/coverage-robustness/plot.py --study .replay/robustness --out .replay/fallback
```

## Evaluate two new submissions

Use the three-column `issue_utc,target_utc,prediction` [submission format](../../support/reproduce/CALENDAR.md#submit-a-forecast). Give only issued rows. Both CSVs may be partial. To add a custom rule, provide a third CSV via `--alternate` with exactly one finite forecast at **every scheduled time**. Use only information available by issue time for all three files. The scorer checks keys and scores. It cannot authenticate how a submitted forecast was generated.

```sh
python -B experiments/coverage-robustness/evaluate.py --task dst-grid --run .replay/calendar --a .replay/calendar/dst-grid/examples/native_tree.csv --b .replay/calendar/dst-grid/examples/strict_tree.csv --alternate .replay/dst-ridge/ridge.csv --out .replay/new-policies.json
```

The same command accepts `wind-field-grid`, `psp-to-solo-grid` or `solo-to-psp-grid`. Each default rule is applied equally to A and B. A negative difference in RMSE favors A. The four cells in `policies` separate measured issues served by both models, only A, only B and neither. The weighted squared-error differences sum to the measured policy MSE gap. Common-only scores normalize on the measured intersection. The decomposition always uses the measured calendar's weights. D3 resamples only orbits represented on the relevant support.

## Study definitions

| Target | A versus B in `control` | A versus B in `models` | Default and alternate rules |
| --- | --- | --- | --- |
| Wind | Filled versus strict 96-input Ridge | Strict Ridge versus 24-lag field Ridge on complete field histories | Persistence then fold mean, field Ridge when usable then persistence, or fold mean alone |
| Dst | Native routing versus strict tree | Strict tree versus 24-lag Dst Ridge | Persistence, then a separate analysis using Dst Ridge |
| Solar Orbiter and PSP | Relaxed versus strict source AR | Strict AR versus a trailing median requiring 9 of 12 allowed speed bins | 400 km/s or the last allowed speed when available, otherwise 400 km/s |

`models` uses persistence and training mean on Wind, persistence on Dst, and both listed rules on D3. `native-models` also compares the fully issuing Dst tree and Ridge. The standalone scorer can evaluate additional common policies. The new Dst fit uses only registered training rows and features. The D1 field prediction is the existing standardized readout from the identical training rows, now issued only when all 24 field inputs exist. The spacecraft control median can issue without the latest sample.

`summary.csv` reports point estimates and paired intervals. `change` is the policy gap minus its first-rule counterpart, recomputed on the same draws. `comparisons.json` contains per-cell counts, loss contributions, represented groups and leave-one-orbit-out ranges. No model uses the scoring-time masks as predictors. No result imputes a target.

## Interpreting the D3 curves

`curve.csv` and `crossings.json` describe the controlled D3 comparison. When the latest speed exists, mix that value with 400 km/s using a weight between zero and one. If it is missing, both return 400. For each weight, allow a single speed in [125, 1000] km/s for each unverified target. Within each orbit scheduled days carry equal weight. For any fixed pair of forecasts, the squared-error difference is affine in that unknown speed, making its extrema attainable at endpoints. When a policy pair crosses as the weight varies, the endpoint choice can switch. We solve the resulting piecewise quadratic bounds for their zeros. The displayed curves use 1,001 points. The reported crossing locations use polynomial roots.

These conditional MSE bounds describe the fixed schedule. The RMSE intervals instead describe paired resampling on measured dates. Known results informed the alternative D3 rule and the interpolation. Do not select a coefficient from these historical outcomes or read the thresholds as universal. The new Helios 1 target period tests the two endpoint rules separately.
