# D6 · Observed 10.7 cm radio flux

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

A user making a decision at 20 UTC has a forecast for a specific date. By 23 UTC both a new forecast and another observation may be available. **How much does the forecast add to what the user can already measure?** This historical task scores both comparisons, preserving the target, issue, source and archive clocks.

* **Label** — reported Penticton local-noon observed solar radio flux, in solar flux units (sfu), in the NOAA daily solar data (DSD) files. The nominal sample is centered on 20 UTC. See [collection period](window.md) for the separate 19:30 UTC start convention.
* **Panel** — 5,021 target days, 1 January 2013 through 30 September 2026. There are 15,063 decision keys at 24, 48 and 72 h and another 15,063 at 21, 45 and 69 h. Times are UTC. A lead of 24 h means one day before the nominal measurement midpoint. Three days printed on a forecast do not guarantee 72 hours of lead.
* **Learning task** — 24 year-by-lead problems, 8,490 held-out forecast keys in 2019–26. Use only released features and earlier training examples. The public labels support retrospective evaluation. Keep folds, forecasters and scoring separate. The shifted and nominal versions of the same day are paired.
* **Primary score** — mean absolute error over the whole eligible calendar, with declared abstentions falling back to persistence. Report direct MAE and RMSE, denominators and coverage alongside it. Lower is better. Differences use the same targets.
* [Reading the results](evidence.md) · [Methods fixed before scoring](protocol.md) · [Data, clocks and credits](sources.md) · [Submission implementation](submit.py)

## Try the task

Run in the repository root or the root of the standalone archive. The example uses Python 3.11 and NumPy 2.2.6. No accounts, additional data or accelerators are needed. Use fresh output names. After dependency installation the following commands run offline.

~~~sh
python -B experiments/radio/grid.py --out trial/grid
python -B experiments/radio/views.py --grid trial/grid --out trial/views
python -B experiments/radio/stream.py --views trial/views --out trial/entrant.csv
python -B experiments/radio/submit.py --views trial/views --grid trial/grid --score trial/entrant.csv --out trial/report
~~~

Read `trial/report/scores.csv` by period, lead and view. The example predicts the median of the three most recent daily slots when all three are present. It issues 8,298 of 8,490 forecasts. At 24 h in 2023–25 it issues 1,080 of 1,096 and scores 15.20894 sfu including the 16 backups. The example demonstrates coverage. Compare it with the supplied fitted baselines in `trial/report/contrasts.csv`. Empty cells denote inapplicable or unidentified quantities.

### Enter a model

Use a copy of [online.py](online.py) as a starting point. Run `stream.py` with `--program your_model.py`. Each fold gets a fresh Python process, working directory and `train.csv`. Fit once using earlier labels. Each input line on stdin contains a key, one feature row and the exclusive training cutoff. Emit a single JSON object on stdout with the same `key` and numeric `sfu` or `null` to withhold. Flush after every response. Other output goes to stderr. The next row is sent only after an answer. Use only trusted code. This protocol controls the input sequence. It cannot prevent a program from opening other files or accessing a network.

For a file-based entrant the following equivalent example reads unlabelled rows independently. Never pool test rows to normalize inputs or infer missing labels. Never access another test or training fold, a future row, verification metadata, external data, or later revisions while forecasting. The test catalog includes earlier targets that may qualify for training in a **later** year.

~~~sh
python -B experiments/radio/submit.py --views trial/views --template trial/blank.csv
python -B experiments/radio/starter.py --views trial/views --template trial/blank.csv --out trial/answers.csv
python -B experiments/radio/submit.py --views trial/views --grid trial/grid --score trial/answers.csv --out trial/file-report
~~~

Keep every key exactly once, in any row order. Only edit the last three columns.

| Column | Meaning |
|---|---|
| `target_utc`, `lead`, `decision_utc` | Nominal 20 UTC target, lead in hours and decision time. The entrant track uses the original three leads. |
| `train_before_utc` | All training labels and their release evidence must precede this instant. |
| `view_ready_utc` | Latest required input release or the fold boundary, whichever is later. |
| `status` | `issued` or `withheld`. Explicit abstention leaves both remaining cells blank. |
| `posted_utc` | Simulated posting timestamp at whole-second precision with a trailing Z, between view readiness and decision inclusive. |
| `sfu` | A finite numerical prediction. No clipping. |

The scorer checks ASCII CSV fields, keys, posting times, missing cases and numerical validity. It rejects 35 invalid examples and round-trips all eight sealed prediction columns. A declared timestamp cannot certify a model's information set. Publish code and the data identifiers with any reported result. Do not tune on the full historical test. There is no claim of a blind or live leaderboard.

## Reproduce all results

~~~sh
python -B experiments/radio/replay.py --out radio-run
~~~

This verifies **202 file hashes** in [freeze.json](freeze.json). Allow several minutes on CPU. The standard run uses the serialized numerical model parameters, checks ridge stationarity, evaluates all trees, recomputes scores and resampling intervals and runs the submission tests. It does not train a model. `--refit --jobs 2` also fits all 384 regressions, two sequential batches of 192. It requires an environment capable of reproducing the reference numbers and file bytes. See [environment and optional original-file reconstruction](sources.md). The reduced offline command does not attest to a fresh download or to conditions on a live site.

| Path under the output directory | Contents |
|---|---|
| `grid/schedule.csv`, `grid/routes.csv` | All six deadlines. Source codes link to `data/documents.csv` and `data/values.csv`. Each route includes the selected persistence observation and direct forecasts. |
| `grid/features.csv`, `views/2024-24/` | All nominal primary features and an example of one training file, feature-only test file and fold manifest. |
| `scores/scores.csv`, `scores/contrasts.csv` | Full-calendar and issued-only errors. The focal learned comparison uses `study=inputs`, `sample=all`, `era=2023-25`, `lead=24`, `first=tree_both` and `second=tree_weekly`. |
| `scores/slots.csv`, `scores/pairing.csv`, `scores/changes.csv`, `scores/paths.csv` | Usable day numbers, common support, revised origins and route changes. |
| `scores/allocation.csv` | Two-order attribution of the change in matched MAE. See `daily_matched` in `scores/contrasts.csv` for paired intervals. |
| `scores/observations.csv`, `scores/verification.csv`, `scores/labels.csv`, `scores/overlaps.csv` | Observation vintages and alternate verifying copies. |
| `timing/rare.csv`, `timing/agreement.csv` | All 24 third-day exceptions at 72 h and a comparison of simultaneous reports. |
| `info/measurements.csv`, `info/relative.csv`, `info/contrasts.csv` | Additional RSGA observation, same-copy comparison and delayed observation checks. |
| `opening/changed.csv`, `before/scores.csv`, `crosscheck/refit.csv` | Full lead before collection starts, changes in inputs and predictions on identical test vectors. |
| `decisions/segments.csv`, `profile/minute.csv`, `profile/bands.csv` | Piecewise changes in the information available. Minute-level comparisons and simultaneous sensitivity bands over 2,430 positions in each period. |
| `profile/coincidence.csv`, `profile/strata.csv` | After-scoring comparison to X-ray peak times. |
| `input-check.json`, `score-check.json`, `crosscheck/audit.json`, `submission-check.json` | Independent calculations within the author team and interface checks. |
| `example/`, `replay.json` | Example scores and machine-readable run summary. |

Start with the [results and caveats](evidence.md) before interpreting a rank. Products from the same forecast center can share data and even issued values. Availability is reconstructed from recorded evidence, with no assumption about receipt by an operational user.
