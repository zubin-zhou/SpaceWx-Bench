# Combine an issued Kp bulletin with model probabilities

**Task `combine/Kp5`** predicts whether the three-hour GFZ Kp interval beginning 24, 48 or 72 hours after issue will reach 5. For each lead and archive clock, learn a calibration or combination on 2023–24 predictions, freeze it by 00 UTC on 1 February 2025, and evaluate it unchanged in two later periods. The public inputs include a probability from a missing-value-aware classifier, competing predictions, and the newest eligible bulletin for the **same bin**, if there is one. No solar-wind archive or GPU is needed for this task.

This retrospective exercise shares targets with other D2 and D4 analyses. The labels and reference outputs are public. Treat the two evaluation periods as already inspected. Do not select a method on either one, tune on 2025 for 2026, or infer an operational delivery time. The base predictors update annually under the historical simulation. Only the combination rule is fixed.

## Run from the repository or the extracted offline kit

Use Python 3.11. The following commands require only its standard library. In a source checkout first download the public forecasts with `python reproduce/get_updates.py reference --bulletins`. Use new output paths.

```sh
python -IBS experiments/replication/task.py --template --out blank.csv
python -IBS experiments/replication/task.py --build --reference reference --out views
python -IBS experiments/replication/example.py --views views --reference reference --out joint.csv
python -IBS experiments/replication/task.py --submission joint.csv --out evaluation
python -IBS experiments/replication/test_task.py --reference reference --out independent
```

The example applies the frozen coefficients in `reference/forecasts/exceedance/seal.json`. To try a new method, replace `predict` and load any trained parameters from your own training step. Train and run separately on each `views/{clock}/{lead}/` pair. Consume its `test.csv` one row at a time in issue order. Use only the fields visible on that row for inference. No cross-clock copying, looking ahead, joining later verification, re-estimation on test inputs, or reading results as features. Keep `views.json` and a record of your training. Like any open-label scorer, this checks keys and scores, not what a submitted model actually read.

Submit one ASCII decimal probability in [0,1] for **each** ordered key in `blank.csv`. Missing, duplicate, extra and reordered keys fail. Output `scores.csv` includes Brier score (primary, smaller is better), mean probability, event fraction, log loss clipped at `10^-6` and average precision with ties pooled. Always report all 36 rows, including both complete and bulletin-matched denominators. An empty matched row has zero cases and no metric. The independent check reconstructs predictions and denominators and tests malformed files and late evidence.

## What is observable

* `issue_utc`, `target_utc`, `lead` and `clock` form a key. All times are UTC. Training targets end in 2024. Test issues begin 1 February 2025 and 1 January 2026. Require the target to begin strictly before 1 January 2026 and 1 October 2026 respectively. There are 52,488 training and 43,416 test rows across the nine views. Repeated targets are dependent.
* `native` and `inclusive` are direct Kp ≥ 5 probabilities from histogram classifiers trained on complete histories and on all histories, respectively. Both route missing values at prediction time. `linear` is a logistic probability based on the Dst channel, `climate` the training event fraction, `mean_forecast` the continuous Kp regression output, and `missing` the number of missing input entries. Base models have no bulletin features. The archived OMNI2 histories use an assumed lag, including provisional Dst in 2026.
* `slot_utc`, `printed_utc` and `kp_thirds` describe the selected bulletin. Divide the integer by three to obtain Kp. A zero is a forecast. An empty field denotes no value. Nominal and printed times must not exceed issue. The `header` scenario uses this rule alone. `modified` also requires the NCEI modification time and `wmo` requires the IEM WMO stamp by issue, recorded as `evidence_utc`. For training only, require the archival evidence to predate the calibration cutoff even in the header scenario. At 72 hours the product never reaches the requested bin. Supply a model-only prediction.
* Only `train.csv` has `kp_ge_5`, the GFZ event indicator. Older annual label editions were checked against the calibration cutoff. The scorer opens evaluation labels only after validating the full submission. Exact file digests pin both base predictions and bulletin versions.

## Reproduce the transfer study

The [original comparison](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/epochs/exceedance.md) and [transfer protocol](protocol.md) specify calibration, support, calendar controls, the eleven rules, decision costs and 28-day paired intervals. The six tables in `reference/outputs/replication` include the full and first-three-days-removed analyses, annual updates and a fixed-2025 control. The primary contrast is joint minus matched classifier Brier score over all 24 h issues under the printed-time scenario with updated base learners.

With the pinned scientific Python packages, run `python experiments/replication/replay.py --reference reference --out transfer`. This verifies recomputed probabilities, scores the sealed ledger and audits every table. Add `--decimal-check` to recompute the logistic maps with 36-digit intermediates and score those probabilities instead. On a source checkout with provider inputs add `--refit --recent OMNI_DIRECTORY --prefix FILE` to retrain both sets of base models. The file must be the exact 2026 January–September OMNI2 prefix in [the version record](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/continuity/version.json). A newer revision is not interchangeable.
