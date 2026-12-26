# Shared outages across scores and reference services

[Task registry](../../../docs/TASKS.md) · [Design and exploratory checks](DESIGN.md) · [Calendars](out/coverage.csv) · [Main results](out/tracking.csv) · [Same-pair contrasts](out/contrasts.csv) · [Service comparisons](out/references.csv)

## How much does the score matter?

Each entry counts strict comparisons among the same pairs in the same windows. A strict order holds on every admissible list, including no extra losses. The first two columns of counts use the same forecasts and a 5% file cap with at most two runs. Separate combines the worst of one service with the best of another. Shared uses one common list. The next columns enlarge only the run limit.

| Task and score | Pairs | Separate | Shared | Four runs | Nine runs | No run limit |
|---|---:|---:|---:|---:|---:|---:|
| T1 timely event hits | 110 | 13 | 28 | 8 | 3 | 3 |
| T1 call Brier loss | 110 | 20 | 39 | 24 | 17 | 15 |
| T2 flare day hits | 12 | 0 | 0 | 0 | 0 | 0 |
| T2 call Brier loss | 12 | 6 | 8 | 5 | 3 | 2 |
| T3 MAE | 6 | 0 | 5 | 5 | 4 | 2 |
| T3 MSE | 6 | 0 | 2 | 2 | 2 | 1 |

- **T1** uses eleven fixed services. Of 28 strict hit orders, 15 hold in the same direction on Brier loss, 12 become inconclusive and one reverses. In the 2026 window Linear always gets 1–6 more hits than Tabular while incurring 0.000169–0.000821 more Brier loss per call. A warning about an episode and a probability for each target answer different questions.
- **T2** uses the four matched references. Both windows favor ridge and MLP over latest and boost on Brier loss, but do not separate ridge from MLP. Averaging probabilities over the three updates before computing one loss per day gives the same eight strict orders at two runs. This exploratory check changes aggregation. It does not create new positive days. The daily alert error count distinguishes one pair-window. There are only 22 positive days.
- **T3** uses the four original rules. Trend beats Midpoint by at least 0.25008 sfu on MAE up to rounding. Either can win on MSE. The retained set grows from Trend to Trend, Midpoint and Bulletin. Units are sfu and squared sfu, respectively.

## Which outages?

At 1% and 5% of linked files we solve over at most one, two, four, nine or unlimited runs when the segment cap is feasible. Every slot missing from the calendar breaks a run. T1 and T2 use 12 h slots. T3 uses 24 h. The reference setting is a conditional stress test. Neither stress results nor the following counts estimate failure probabilities.

NOAA and IEM differ at the same 27 and 5 scheduled slots in the two T1 and T2 windows. File indices depend on the task calendar. The differences span nine and four runs. At the 5% cap with those upper limits, T1 separates 3 hit pairs and 20 Brier pairs. Independent ranges already separate those 3 hit pairs and only 3 Brier pairs. The family includes other placements, longer gaps and the empty list. Deleting just the unmatched slots at their recorded locations reverses one intact T1 hit comparison in 2025 and none in 2026. For T3 we check the 981 selected reports against both timestamp constraints. All are eligible by construction. Incomplete issues are outside the calendar. There is no equivalent second-archive claim for T3.

[Placement checks](out/placement.csv) use up to 32 deterministic placements per shape. Run starts are spaced by index around the calendar. We keep only legal lists and select evenly spaced positions from the sorted unique lists. Lengths are balanced or concentrated in one long run and singleton runs. Locations can differ across shapes. For the same list we replay deletion and delays of 6, 24 or 48 hours. T1 and T2 withhold a version until its slot plus the delay while retaining the original eligibility constraints. T3 adds the delay to the report's recorded eligibility time. A late report can serve as a prior later. A flip in this table means at least one tested placement reverses the intact direction. These placements do not exhaust the family.

## Reference services

- T1 compares the eleven services with the NOAA forecast at Kp ≥ 5 (bulletin5) and a persistence proxy using the greatest observed three-hour Kp in the previous day reported in the same surviving bulletin (peak5). On empty chains these two use the Base decision. Both are threshold rules with unmatched alarm rates. In the two-run test 2 and 4 of the eleven services strictly beat bulletin5 on hits. None does on utility at 48 false hours per hit. The trade-off is conditional on the price. Do not infer an operational benefit. For bulletinFit and peakFit estimate 2023 event frequencies by lead and exact level in thirds, weighting versions within a call and shrinking by ten calls toward the training rate. Use Base probability on empty chains and recalibrate by the same joint validation allowance. Raw alert rules do not supply probabilities for Brier scoring.
- T1 rotation5 uses estimated Kp for the same bin 27 days earlier only if the frozen DGD quarterly file was already available under its modification clock. All printed stamps precede or equal that bound. Only 888 of 5,312 and 888 of 4,336 calls qualify. Others use Base. Definitive target Kp never serves as an input. This is a limited-coverage comparison.
- T2 uses [matched fits](../stability/aligned) on 1,062 rows with the six uncertain cells masked. The published broader fits remain accessible under D5. Compare [training controls](../stability/out/d5_pairs.csv). One Brier loss per verified update retains all three calls on each verified day. Averaged daily forecasts and misclassified days are exploratory controls.
- T3 compares Trend's 100 sfu terminal value with 73 sfu (median of 2,192 training observations, 2015–2020) and rotation, using independent DAYIND observations for the same target date 27 days earlier. Choose the latest eligible unambiguous value by the decision time, otherwise the training median. This succeeds on 2,919 of 2,943 calls. Trend27 changes only the missing-current action. Its MAE advantage over Trend spans about −0.644 to +4.687 sfu. Rotation alone trails Trend by at least 7.82 sfu on MAE. The auxiliary products remain available under the bulletin intervention.

## Rebuild and inspect

Use the full repository, Python 3.11, NumPy 2.2.6 and either GCC on Linux or the x64 MSVC tools shell. Choose a fresh output directory.

~~~sh
python analysis/tools/benchmark.py study --out rebuilt
~~~

This rebuilds the tables from archived forecasts and derived observations and compares them byte for byte. No neural retraining is needed. The two windows per warning task are partial years. All records have been inspected previously. There are 8,844 intervals across tasks, metrics, rosters, caps and windows. A backward scan checks both endpoints of each interval and independent ranges. Forecast-level replay verifies 17,688 endpoint lists. Regression checks include [702 overlapping intervals](out/checks.csv). None verifies real receipt, training independence or future transfer.

[Pairs](out/pairs.csv) record signed score A minus B. All losses and false exposures are negated. Positive means A wins. Divide intact and endpoints by den. Brier loss is rounded to 1e−10 per call or per daily mean, radio losses to 1e−7 per call, before integer summation. Zero endpoints can allow ties. Use [calendar](out/calendar.csv) with task and period to decode zero-based indices. [Summary](out/summary.csv) reports the original and expanded pools separately. They overlap. [Scores](out/scores.csv), [thresholds](out/services.csv) and [scenario replays](out/scenarios.csv) follow the service order within a task and period. T1 Brier uses only the first 13 services. The smaller T1 offline demo uses six. T2 and T3 each have four primary references.

[Source register](../../../SOURCES.md) · [Kp attribution](../../choice/CREDIT.md) · [Radio archive](../../generalization/radio/sources.md). Peak levels in [peak.csv](peak.csv) derive from NOAA SWPC three-day forecasts archived by NCEI. The [extractor](peak.py) takes the parent of kp_raw and late_raw, the experiments directory and a fresh CSV path. It checks source digests against the Kp manifests. Recovering original text requires matching historical files. No raw report text is bundled.
