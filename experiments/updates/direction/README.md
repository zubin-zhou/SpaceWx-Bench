# What did continued updating buy?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This is the frozen final extension of the SpaceWx-Bench F10.7 direction study. The [design](DESIGN.md) records the post hoc origin of both controls. Comparisons describe historical forecasts on the same 1,004 days for each lead. The archive timestamps are availability assumptions. These are neither logged receipts nor a blind test.

## One question, two controls

At 45 h the mean absolute error of a global online blend was **11.550 sfu**. Splitting by the sign of the report's forecast change relative to the recent observed trend gave **11.033**. There are two ways to ask what drove this difference.

1. Can a rule without fitting obtain a similar score? Use the forecast for agreement, the observation for disagreement and their midpoint otherwise. **11.015**. It also changes what happens when the direction is unknown.
2. Did the fitted weights need to keep changing on this sample? Estimate all three weights from eligible earlier feedback once per lead and freeze them before issuing the first test forecast. **11.056**. This is the matched control for continued fitting. Both policies still receive daily inputs.

| Lead | Direction − global | Fixed − global | Fixed − direction | Frozen − direction |
|---|---:|---:|---:|---:|
| 21 h | −0.205 | −0.236 | −0.031 | +0.045 |
| 45 h | −0.517 | −0.535 | −0.018 | +0.024 |
| 69 h | −0.313 | −0.284 | +0.029 | +0.112 |

Negative differences favor the first rule. Only the 45 h contrasts with global in this table exclude zero in all four 93-contrast analyses. The outermost 45 h bounds across these analyses were [−0.869, −0.165], [−0.947, −0.123], [−0.149, +0.113] and [−0.101, +0.149] in column order. These are ranges over four settings. Read [the individual bands](results/bands.csv) for any one setting. At 45 h the direction rule also fails to separate consistently from trend extrapolation or a stronger regression. In January–September 2026, at 69 h, **both** direction and fixed had higher MAE than global. The evaluation has no prespecified equivalence margin. Its uncertainty estimates condition on the observed paths and do not account for selection of the questions.

## Run offline

Download `SpaceWx-Bench-Direction.zip` from the accompanying materials and extract it into a fresh directory. Run these commands there. The source checkout alone lacks the four locked inputs. The kit includes data, tests, reference outputs and licenses. No GPU, server or source-site connection is needed. Use CPython 3.11 on Windows or Linux x86-64.

```sh
python -IBS check.py audit
```

This recalculates all decisions, the daily losses, annual summaries and state decomposition, and checks the **stored** bands. The directory `audit` must be new. For two numerical replays and all 1,056 uncertainty rows use a clean environment. Install the two pinned wheels once, then run offline.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python -IB check.py rerun --replay
```

To evaluate outputs of the earlier released pipeline instead of the embedded copy, append `--inputs PATH` pointing at its `replay` directory. Matching hashes are required. In both modes `verified.json` appears only after all checks pass. The test fixture directory contains deliberately broken copies. The verifier never edits inputs. A checksum verifies content against a specified version. Obtain the outer checksum via the release record before running code.

## Follow one forecast

In `issued/policy.csv` take the record with target 2024-01-01 and lead 45. The deadline is 2023-12-30 23 UTC. There are 364 earlier eligible global pairs. Here x and f both equal 140 sfu. The group is neutral. All four rules issue 140, although their history and learning rules differ. Each rule also falls back identically if the current pair is absent.

* `issue.py` replays publication events. It opens only the bulletin index, observations and forecast values. Decisions and initial fits are sealed in `issued/seal.json` before joining the DSD labels. The original RSGA report is the feedback source. A report at the cutoff is eligible for input but too late for training.
* `score.py` checks every shared field against the previous C and D decision log, then joins verification labels by date. Forecasts, grid weights and absolute errors with the suffix `4` or under `losses4.csv` are in quarters, except the `flux` field in whole sfu. Divide the `q` and `*_quarters` fields by four to recover the weight. `trend2` is twice x plus the observed change. `extra.csv` stores the 12 added daily differences in units of 10⁻¹⁰ sfu, as in the previous 81 columns.
* `reference.py` preserves an earlier separate calculation using date lookups and an independent resampling implementation. `check.py` compares both sets of daily forecasts and requires byte equality of all three summary tables. `test_policy.py` checks causal boundaries, invalid records, duplicate keys, a changed decision and replaced seals. Two implementations share inputs and a specification. They are not independent time periods.
* [Initial fits](results/initial.csv) use pool 0 for global, 1 for agreement, −1 for opposition. Its last column lists total absolute errors multiplied by four in ascending grid order. [Annual MAE](results/mae.csv) reports all days and joint availability. [Decomposition](results/decomposition.csv) groups the neutral cases and common fallbacks under 0. At 45 h the fixed and online direction forecasts coincide on 889 days, including 468 agreement days. Of 115 differences, 114 occur in 2024. Matching decisions are not independent evidence of equal skill.
* In [the complete table](results/bands.csv) use `family=93` for the final interpretation. Families 81 and 90 are retained for verification. Rows with zero variation have blank bounds. The names and earlier diagnostics are in the [parent study](../../warnings/joint). The rolling fits are outside the scope of fixed-submission timing certificates.

## Provenance

The four exact inputs are from the earlier public study. For a reconstruction, run the earlier article kit in replay mode. See [source credit and terms](SOURCES.md), [NOAA and archive details](docs/UPDATE-SOURCES.md), and the [software license](LICENSE). Keep all attribution. These derived historical records are for research. The archive and the controls do not represent an agency recommendation.
