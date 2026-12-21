# Can one outage change three model rankings?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Design](DESIGN.md) · [Paired ranges](results/ranges.csv) · [Simultaneous changes](results/joint.csv) · [Timing gaps](results/bridges.csv) · [Original baselines](results/original.csv) · [Network definitions](../../neural/README.md) · [Sources](../../../SOURCES.md)

The three-day NOAA forecast can supply Kp and flare information to several tasks. A missing file can therefore affect many predictions at once. We compare neural and classical methods on exactly the same lost files. Scores below are **neural minus classical loss**, so negative favors neural. A reversal requires a strict change of sign from the nominal ranking. An interval of attainable differences describes a stress test. It is not a confidence interval or an estimate of real outage frequencies.

## Replay a concrete list

Run from the extracted starter or repository root using Python 3.11 and NumPy 2.2.6. The first two commands need no retraining, network, compiler or accelerator. Use fresh output folders.

~~~sh
python experiments/stressnet/replay.py --period 2026 --out demo
python experiments/stressnet/check.py --quick
python experiments/stressnet/replay.py --period 2026 --strategy stress --budget 4 --lost 214 215 366 --out alternate
python experiments/stressnet/replay.py --period N24 --out radio
~~~

Read **summary.csv** for three separate seed contrasts and their mean, **files.csv** for zero-based indices and actual release IDs, and **affected.csv** for exposure and contributions to the score change. An earlier file may be exposed without changing the chosen survivor. Unknown verification has zero weight. With no list argument, 2026 replays a shortest three-task example, 2025 a shortest KP plus D5 example and N24 the upper two-run endpoint for D6. Use **--lost** alone for no losses, or **--endpoint ID** to reuse a low_id or high_id from the same period in ranges.csv. This uses the requested primary models and shared fallback even if the list came from another mode.

## Main results

Header eligibility, six candidates per family group per seed, full eligible validation period, common terminal forecasts, up to 5% missing and at most two runs in eligible release order. Score on the original schedule, retaining only known truth in each denominator. KP is the linked classifier and Kp bulletin, D4 the four Kp update cycles, D5 four flare update cycles. Brier losses are multiplied by 1,000. D6 uses MAE in sfu. All test periods had been examined previously.

| Task, period | Nominal | Minimum to maximum | First reversal with ≤2 runs | First unrestricted |
|---|---:|---:|---:|---:|
| KP 2025 | −0.610 | −0.797 to +0.082 | 9 | 8 |
| KP 2026 | −0.072 | −0.258 to +0.248 | 1 | 1 |
| D4 2025 | +0.333 | −0.312 to +0.852 | 2 | 2 |
| D4 2026 | +0.214 | −0.188 to +0.617 | 2 | 2 |
| D5 2025 | +0.338 | −0.707 to +1.047 | 1 | 1 |
| D5 2026 | +0.251 | −0.497 to +0.778 | 1 | 1 |
| D6 complete triples | −0.143 | −0.226 to −0.045 | None through 98 | 10 |

The [pointwise nominal intervals](results/bands.csv) for all six bulletin comparisons cross zero. D6 gives −0.280 to −0.014 under a paired 28-day target block bootstrap with 2,000 draws. These intervals condition on the fits and omit multiple-testing and training uncertainty. D6 changes sign against direct ridge instead of the selected tree. Seeds 17 and 43 individually allow a reversal against the tree, while 101 preserves a negative margin.

### One list shared by all three tasks

This simultaneous analysis was added after the individual results. We exhaustively enumerated every nonempty list under the 5% cap and at most two eligible-order runs. Cross-checked counts with a separate C++ scan over local state losses. A common reversal means each task switches relative to its own no-loss sign, not that the same family wins every task.

* In 2025 the cap was 33 of 664 files. Of 108,791,584 feasible lists, none flip all three. A nine-file list flips KP and D5. None flip KP and D4 together.
* In 2026 the cap was 27 of 546 files. Of 48,916,881 lists, **28** flip all three. A shortest example deletes 21 releases, indices 214–225 and 358–366 inclusive. KP moves from −0.0723 to +0.0286, D4 from +0.2139 to −0.0091 and D5 from +0.2508 to −0.0315. The margins are small. In D5 no individual seed switches sign on that example. The balance of their losses changes. [Seed detail](results/summary.csv).
* Every one of the 28 crosses a gap in the eligible schedule. April 17 2026 at 00:30 UTC is absent from this roster. An existing gap is not proof of a failure. Force a break at every gap and **zero** qualify. Alternatively, let two outage intervals bridge a gap and charge every skipped 12-hour slot against the same cap. Then **21** distinct eligible lists remain and the shortest costs **22** slots. These counts concern distinct lost-file lists, not unique physical outage timelines.
* None of the other eight selection cells or three individual seed comparisons produces a three-task switch at this cap. Allowing model-specific fallback when a row has no surviving input changes the nominal scores and gives 948 lists in eligible order, 528 with strict breaks, both with minimum 13. This is a different prediction policy. [All variants and rounding bounds](results/simultaneous.csv).

### How the choices matter

Training uses the [development partitions](../../../docs/DATASETS.md) and original [model code](../../neural/models.py). For D4/D5 the fitting pool retains both clocks. The selection and evaluation below use header only, GFZ and edited labels respectively. KP pools the 24/48 h losses with equal lead weights. D6 uses complete triples at 21/45/69 h, including 684 validation days and 981 test days. Neither D1–D3 nor their hourly observation streams have a comparable file chain here. The 2025 and 2026 periods are separate experiments, not a single continuous outage.

The budget counts validation looks on each side per seed. Compare direct ridge and histogram boosting with MLP and residual MLP. For model IDs, suffix 0/1/2 denotes the early/middle/last configuration. Ridge strengths are 0.001/0.1/1, tree iterations 12/36/72 and neural epochs 2/6/12. First include the middle setting of both families, then add both last settings, then both early settings. Seed 0 labels deterministic classical methods. Fit once on training data, keep every checkpoint fixed. The three neural seeds select separately. Compare the mean of their losses under one list, never the mean of three individually optimized extremes.

Choose using the full eligible validation period, the later half of distinct target dates or the maximum absolute validation loss under the two-run 5% cap. Here absolute means the model's own loss, as distinct from its gap with another system. Training and validation records do not use test verification. The three bulletin tasks share the union roster even for selection. The validation archive has many unavailable inputs. This experiment does not reproduce the previous pooled selection criterion exactly.

| Validation | 2 candidates | 4 candidates | 6 candidates |
|---|---:|---:|---:|
| Full | 4 / 7 | 4 / 7 | 6 / 7 |
| Recent | 4 / 7 | 5 / 7 | 7 / 7 |
| Outage stress | 4 / 7 | 4 / 7 | 6 / 7 |

Counts show where a reversal is possible under the 5% two-run cap. The seven panels share observations. Equal candidate counts do not equalize computation. In D5 both years nominally favor neural at two candidates under full validation, then favor ridge at four and six. The extra [individual worst-loss checks](results/guarantees.csv) compare stress against full validation for both groups, three budgets and seven panels. Worst loss improves 16 times, worsens 10 times and is unchanged 16 times. A difference of individual worst losses is not a common-list comparison.

#### Does the default candidate sequence drive these counts?

[Change the candidate order](orders/README.md) to check all 1,296 nested paths. On D5 in the 2026 period, expanding the full-validation search from two to four candidates moves the nominal lead from neural to classical in 360 paths and the other way in 72. Under worst-loss validation the counts are 144 and 336. The budget and the order of the added candidates both matter.

## Outage mechanisms

KP falls back to native probability when every option fails. Otherwise use the latest eligible survivor, including older reports. D4/D5 clear every affected value and regenerate both value and missingness inputs, using the training event rate if all inputs are absent. D6 applies the same 100 sfu emergency forecast to both groups on a missing release, and removes its later use as a prior. Immediate recovery is a sensitivity. Only eligible files can fail. Earlier dependencies outside the roster stay fixed. The two bulletin periods use the established issue or target conventions of each task.

[Fixed-size scenarios](results/scenarios.csv) cover every contiguous window of exactly the 5% cap and 2,000 uniformly sampled subsets at the cap. For KP 2025 neither mechanism reversed the ranking, yet a nine-file two-run example exists. For D6 there were 24 reversals in 2,000 random subsets and none within the two-run budget. Conditional extremes, random lists and nominal uncertainty answer different questions. [Cross-task endpoint transfer](results/transfer.csv) shows why a worst list on one task need not be worst on another.

### Direct link to the original paired study

The [separate comparison](results/original.csv) places the previously released validation-selected networks into the original paired scorer. It retains the original roster, calibrated KP terminal prediction, fixed D6 recovery rules and model-specific training histories. The KP weights selected on header inputs are transferred without refitting to modified and WMO eligibility. This compares complete systems. It does not isolate architecture. At 5% and two runs, the neural versus joint calibration range crosses zero under all six period/clock settings. Against the header fitted mixture neural retains lower loss in both years. On D6 the original trend beats neural by 0.387 to 0.749 sfu, while neural beats persistence by 0.144 to 0.558 sfu.

## Rebuild and verify

Run **python experiments/stressnet/check.py** to verify all 1,232 saved endpoints from the option bank, validation winners and simultaneous counts. The quick mode checks small exhaustive fixtures and the published enumeration joins. The following recompute the full tables. Each task subfolder under rerun contains its own CSVs and masks. The release concatenates CSVs with one header and keys masks by task.

~~~sh
python experiments/stressnet/run.py KP D4 D5 D6 --out rerun
python experiments/stressnet/joint.py --run rerun --out joint
python experiments/stressnet/bridge_gaps.py --run rerun --out gaps
python experiments/stressnet/legacy.py --out original
python experiments/stressnet/guarantees.py --out guarantees
g++ -std=c++17 -O3 experiments/stressnet/enumerate.cpp -o count
python experiments/stressnet/scan.py --run rerun --out scan --exe count
~~~

The last two commands are optional Linux checks. The NumPy method converts each complete local response table to signed subset coefficients. At most four eligible releases influence one decision. Integer-scaled weighted decision losses use 10¹² units per score unit, before seed averaging. Exact dynamic programming searches the fixed release order. The Python two-run enumerator sums interval effects with a correction for terms spanning the gap. The C++ version extends one run at a time using only direct local loss changes. Near-zero individual margins can be sensitive to rounding. The joint counts agree even treating each near-zero sign as ambiguous within the rounding bound. Alternative fits or floating-point training environments may still matter.

To rebuild the small identity archive use **python experiments/stressnet/build.py rebuilt.zip** in the full repository. It joins actual IDs, including a nonstandard filename, to published snapshots and the original validation chains. The starter includes the verified product. To refit, install the [training dependencies](../../neural/README.md) then run the following.

~~~sh
python experiments/stressnet/forecast.py KP D4 D5 D6 --out new-bank
python experiments/stressnet/run.py KP D4 D5 D6 --bank new-bank --out new-run
~~~

The bundled numeric bank is the reference for exact replication. Fitting used single-thread CPU PyTorch 2.4.1, scikit-learn 1.7.2 and NumPy 1.26.4. A changed batch layout can slightly affect network outputs. The previous full-matrix predictions were recovered exactly for the corresponding fitted checkpoints. The analysis uses historical files bounded by the original cutoff, with no measured delivery logs. Retain [provider credits](../../../docs/UPDATE-SOURCES.md) and [radio credits](../../records/solar/SOURCES.md).
