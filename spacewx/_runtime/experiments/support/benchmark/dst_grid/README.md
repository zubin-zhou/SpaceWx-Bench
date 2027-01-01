# D2 · Dst forecasts on a fixed calendar

**What would users have received at every scheduled time?** A model can skip a difficult issue when an input is missing. Dropping that issue before scoring hides the effect of the skip. Here eligibility depends only on UTC time and the archive cutoff. Models can abstain. The evaluation retains the issue, records who issued and applies the same fallback to each missing forecast.

[Protocol fixed before the new comparison](protocol.md) · [Data card and credits](data-card.md) · [Submission template](../origins/dst-grid.csv) · Full results and independent scoring code

## Rebuild and test

From the source repository root use a clean Python 3.11 environment. Choose new output paths. The replay was checked on Windows x64, CPU, Python 3.11.14. It verifies the released kit and downloads 16 pinned OMNI2 annual files for 2010–2025. For offline use with an extracted kit, append `--omni PATH` to the replay command, pointing to the directory containing the exact annual files. A provider revision or a different numerical realization can stop the replay at a hash check. Keep the input cache.

```sh
python -m pip install -r benchmark/r2/requirements-c2.txt
python -B reproduce/fetch_release.py core --extract .replay/kit
python -B benchmark/dst_grid/replay.py --kit .replay/kit --run .replay/calendar
python -B benchmark/dst_grid/check.py --kit .replay/kit --run .replay/calendar --out .replay/acceptance.json
```

The run writes `inputs/`, `baselines/`, `examples/`, `study.json`, `scores.csv` and `verification.json`. The check exercises both D2 interfaces, verifies the old tree predictions, and tests invalid submissions, missing truth and empty intersections. The original kit and its 26 comparison rows are unchanged. Use `--task dst` with the original replay for those 8,055 issues. Use `--task dst-grid` with the calendar replay for the 8,760 issues below.

## Submit a model

The example averages the three most recent eligible hourly Dst values. The generator reads only the schedule and lagged features. To simulate abstention on any missing scalar lag, add `--complete-only` to the generator and `--partial` to the single-model command.

```sh
python -B benchmark/dst_grid/example.py --inputs .replay/calendar/inputs --out .replay/mean.csv
python -B benchmark/score.py --task dst-grid --run .replay/calendar --csv .replay/mean.csv --out .replay/score.json
python -B benchmark/compare.py --task dst-grid --run .replay/calendar --a .replay/mean.csv --b .replay/calendar/examples/native_tree.csv --fallback persistence --out .replay/comparison.json
```

Use the exact CSV header `issue_utc,target_utc,prediction`. Keep each UTC pair in the template, with one finite estimate in nT. To abstain, omit the row entirely. The paired command accepts partial submissions. Single-model scoring uses the strict tree as B. Make forecasts only with data available by each issue, in time order. Keep targets, future feature rows, episode membership and scoring tables out of the predictor. These are open retrospective data. The evaluator checks identities and submissions but cannot certify a model's training history.

In `strata.calendar`, read issuance and fallback counts for A and B before comparing errors. `paired` uses shared issued forecasts with known observations. `policy` uses all known observations, replacing each omitted forecast with Dst from the hour beginning two hours before issue. Missing truth always stays unknown. Differences are A minus B. Empty intersections have no paired estimate.

## What changes

Each annual fold uses the same fitted histogram gradient boosting model for both strategies. It was trained on complete histories. A uses its built-in routing at prediction time when inputs are missing. B abstains there and the evaluator supplies persistence. The two strategies agree exactly on all 8,055 original forecasts.

| Evaluation scope | Verified issues | A RMSE (nT) | B RMSE (nT) | A − B (nT), paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Original complete windows | 8,055 | 20.33 | 20.33 | 0.00 [0.00, 0.00] |
| Recovered incomplete windows | 705 | 35.47 | 40.53 | −5.06 [−8.81, −3.60] |
| **All scheduled issues** | **8,760** | **21.94** | **22.63** | **−0.69 [−1.15, −0.27]** |
| Excluding targets tagged to the May 2024 episode | 8,734 | 20.01 | 20.52 | −0.52 [−0.93, −0.22] |
| Hourly sensitivity, including the original grid | 26,280 | 22.11 | 22.80 | −0.69 [−1.16, −0.26] |

All 705 recovered cases have known targets. They account for the entire MSE difference, weighted by 705/8,760. The identity applies to squared error before taking the square root. The full-calendar RMSE difference is negative in all three issue years. Intervals use 4,000 paired 28-day circular block draws within issue year. Hourly results overlap the primary grid.

The grid includes 88 targets at Dst ≤ −100 nT across 22 episodes and 16 at ≤ −200 nT across five. All eight added hours at ≤ −200 nT belong to the May 2024 event. Both storm-only intervals reach zero when resampling whole episodes. The exclusion above removes the 26 grid targets tagged to the episode beginning 2024-05-10 19:00 UTC. The grid minimum is −395 nT. The hourly minimum is −406 nT.

The archived Surya readout covers 6,058 of 8,760 issues. On its shared cases with the strict tree the difference is +0.50 nT. With persistence for each side's missing forecasts it is +1.25 nT over the calendar. The original 8,055-issue analysis used a different fallback. Keep the two results separate.

This experiment quantifies one decision about input gaps under a fixed fallback. The evaluation period was already known when this upgrade was designed. It cannot establish real-time data receipt, an independent validation period, a learned missingness mechanism or superiority on future severe storms.
