# From storm forecasts to shared warnings

[Download the CPU replay ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Warnings.zip) · [Read the scoring code](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/tools/warnings)

Do the forecasts closest to a storm's deepest point arrive in time? Does a storm service still benefit from solar wind data when users group repeated crossings? If a flare model starts using solar images, which bulletin should two services keep?

Use **Python 3.11**. Unzip the download and open a terminal in `SpaceWx-Warnings`, the folder containing `run.py`. Run the following in a fresh environment. After installing NumPy, both commands work offline.

```sh
python -m pip install -r requirements.txt
python run.py --out quick
python run.py --full --out complete
```

The quick check uses frozen predictions and storm-level scores. It recomputes the four depth comparisons, fits alert thresholds on validation data and evaluates 3,561 choices of bulletin. The full check also simulates 10,000 two-window calendars for each of four outage designs. Both write CSVs, an editable SVG and a final `PASS.txt` only after all requested checks pass. Use a new output directory on each run. No account, GPU or training job is required.

## Find the evidence

Use the experiment names to match versions. The **storm depth** panel and the two **decision** tables in this supplement correspond to Figure 4 and Tables 9 and 10 in the warning study. The original benchmark preview numbers other experiments differently. Its Physics and historical transfer commands still reproduce their original results.

| Question | Inspect | Expected result |
|---|---|---|
| How much depth skill remains before onset? | `depth.svg`, `may_forecasts.csv`, `depth.csv` | On the same 22 storms, Chronos-2 reduces depth MAE against ridge by 50.60 nT on rolling forecasts, 6.51 before onset, 1.57 on the final pre-onset path and 1.24 at the time of the low. |
| When does adding wind history pay off? | `validation.csv`, `table9.csv`, `storm_events.csv`, `alerts.csv` | Risk → Risk+wind saves 276 false-alarm hours. Net changes at 48 hours per timely hit are −60 and +84 for 104 storms, +36 and +132 for 59 groups. |
| Which edition should the two services keep? | `table10a.csv`, `table10b.csv`, `options.csv`, `conflicts.csv` | In the second November window one more flare day costs three storm false-alarm hours. There is at least one conflict in 14 of 1,187 windows. |
| How often does the ranking hide a change of events? | Full run, `outages.csv`, `draws.csv`, `warning_changes.csv`, `rank_reversal.csv` | 1 reversal, 15 ties and 3,753 calendars with the same leader but different warnings. The sole reversal exceeds the 2025 file cap. |
| Can the same repair help both services? | Full run, `restoration.csv`, `restored_runs.csv`, `local_windows.csv` | Bulletin and flare ridge both lose warnings in 478 draws. Restoring a single run helps both in 203. In 139,508 overlapping windows with two editions missing, 1,676 have a conflict. |

All times are UTC. Positive notice is measured from issue to onset. Zero in a notice field means no qualifying alert. False alarms cost three hours per quiet storm target and one day per quiet flare target. Use the one-based draw number to join the full-run files. In **warning_changes.csv**, compare original and replay notice. **rank_reversal.csv** lists every storm under the intact, archive and sole reversed calendars. The same edition ID means the same report everywhere. A draw is a complete simulated calendar. A draw can contain several gaps and many overlapping windows.

## Recompute depth from observations

The offline check uses paired gains from `gains.csv` and reads the May forecasts from `forecast.npz`. To recompute the sample, the errors and the observed markers, supply the three OMNI2 annual files for 2023–2025, or let this command fetch missing files directly from NASA SPDF.

```sh
python run.py --omni ../omni --fetch-omni --out observed
```

Omit `--fetch-omni` to use a local directory only. Add `--full` to include every outage check. Keep the cache and observation-based plots private. `providers.csv` lists exact URLs and SHA-256 digests. A changed version stops the run. Existing files are never replaced.

The frozen D2 paths are 8,760 issues at three-hour intervals starting 1 January 2023 at 00 UTC, by eight leads from 3 to 24 hours. The two models use the same Dst history ending two hours before issue. The program finds hours at or below −50 nT, splits events after 24 quiet hours and keeps the 24 of 83 storms reaching −100 nT. For 22, the last pre-onset path includes the storm's three-hour grid minimum. Each row of `rescored.csv` must recover the four signed losses in `gains.csv` (ridge absolute error minus Chronos-2 absolute error). Intervals use 20,000 paired resamples within year.

At 03 UTC on 11 May 2024 the forecast made a day earlier missed the observed grid minimum by 406 nT. The forecast issued at that low for 12 May came within 29 nT of the **previous day's low**. Both distances refer to the May 11 minimum, with forecasts valid on different days.

## Check the storm Brier interval

Save [brier.py](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/tools/brier.py) next to `run.py` in the extracted Warnings folder. With the same NumPy installation, run

```sh
python brier.py
```

The script reads `banks/storm2025.npz` and `banks/storm2026.npz`. It uses intact forecasts without provisional Dst. For each of 4,824 targets it averages the squared probability errors at 24 and 48 hours. Multiplying by 1,000 gives 44.701 for Bulletin and 45.285 for History. The paired change is +0.584 with a 95% interval of [−0.025, 1.419].

The comparison pairs the services on each target day. Within each test window, draw circular 27-day blocks with replacement, truncate to the window length and pool the two windows by target count. The interval uses percentiles 2.5 and 97.5 of 3,000 differences, with NumPy seed `20261219 + year` for each window. Frozen's `results/r1_no_dst/comparison.csv` reports the other paired warning metrics.

## Follow the model choice

1. Inspect `validation.csv`. Each lead takes a turn selecting the next highest quiet-target probability. The same quiet interval is charged once. Published SHA-256 tie keys keep choices deterministic. The 5% limit is 127 of all 2,559 quiet intervals for Bulletin versus History. With a report available it is 90 of 1,805 for model selection. Brier loss selects Risk and coverage selects Risk+wind at 90. The corresponding Frozen names are Probability and Both. Neither comparison uses provisional Dst.
2. At fixed alerts, compare the any-interval and first-interval rules in `table9.csv`. A hit needs 12 hours of notice before the event begins. Grouping requires 24 quiet hours between events. Filter `alerts.csv` to Risk at `2025-05-31T18`. Notice is 36 hours to the June 2 crossing and six to the June 1 onset. Resample paired daily differences in circular 27-day blocks within each test window, 5,000 times.
3. In `options.csv`, filter `start` to `202511070030` and compare the three retained editions for Bulletin, Ridge and Ridge+SUVI. Each flare model has a separate threshold based on 279 quiet validation days. Within a service, discard an option only when another improves hits or cost and does no worse on the other measure. A conflict means the two services have no remaining edition in common.

## Audit the outage simulation

`calendars.csv` records the digests for the 2025 and 2026 windows. The six window and fit combinations (pooled, same-year and other-year fit for each window) match the [published hashes](https://github.com/zubin-zhou/SpaceWx-Bench/blob/e5b3c1980a662a6471959612a11aa545f45ea050/analysis/primary/results/gap_hashes.csv). Draw counts are Poisson. Gaps follow observed lengths and cannot touch, overlap or cross a calendar break. A fourth design holds the observed run lengths fixed and moves them on the storm calendar. The earlier window owns shared file times. Shared three-edition windows use the full flare calendar, including an edition that appears in both years. Replay each missing file in every affected call and use the next eligible input or the registered fallback.

The pooled simulation fits the archive gaps without a cap. `file_cap` and `both_caps` separately filter to 5% of files in each storm window and additionally at most two runs. Archive gaps and simulated frequencies describe historical archive coverage. They do not measure live delivery failures. `switches.csv` counts draws in which the two target rules give opposite signs for switching to wind history. At equal weight, the count falls from 9,811 to 307 after grouping.

For Bulletin and flare Ridge, count distinct `draw` values in `restored_runs.csv`. The 204 rows represent 203 draws because two runs in draw 9541 can each restore warnings for both services. For conflicts across service pairs, count distinct `start` values in `conflicts.csv`. Its 53 rows represent 14 three-edition windows.

## Optional rebuild from earlier public releases

Download the pinned [Frozen ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/e5b3c1980a662a6471959612a11aa545f45ea050/kits/SpaceWx-Bench-Frozen.zip) and [Images ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/e5b3c1980a662a6471959612a11aa545f45ea050/kits/SpaceWx-Bench-Images.zip) into a sibling directory named `kits`. Leave both ZIPs compressed. From the extracted warning kit run

```sh
python -m pip install scipy==1.15.3
python prepare.py ../kits --out ../rebuilt
python run.py --banks ../rebuilt --full --out rebuilt-results
```

The preparer checks both ZIPs before using their code and stored predictions. It matches R1 calls by issue, lead and file ID, rebuilds the R3 options and validation scores, and keeps no image pixels. The last command compares the resulting arrays to the shipped banks and uses the rebuilt arrays for scoring. This is a frozen-prediction evaluation. It does not refit Chronos-2, the image encoder or the original task models.

## Files and credit

Use the ZIP to run the complete kit. The source directory on GitHub mirrors the scripts for inspection. `SHA256SUMS` covers every other packaged file. The MIT license covers the code. Preserve the source notices with derived data. Credit GFZ, NOAA SWPC and NCEI, Iowa State University's Iowa Environmental Mesonet, NASA SPDF, OMNI contributors and WDC for Geomagnetism, Kyoto. Kp verification events are derived under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Dst is for scientific, noncommercial use. The archive contains model predictions, event score differences and derived warning records. Users retrieve Dst from the provider. See the [source register](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md) and the ZIP's source notices.

ZIP SHA-256 `abbac69a5f192976cb0bdfb8bf3a45fc6a4bc038946a5d6e1a6484941fbb19b4`
