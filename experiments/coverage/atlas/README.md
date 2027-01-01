# What the calendar changes

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Get the starter](../../../kits/SpaceWx-Bench-Start.zip) · [Run your model](../../../docs/START-HERE.md) · [Development calendars](../../resource/README.md) · [Evaluation rules](../../unified/README.md)

Use the same dates and change one assumption at a time. All the checks below use existing records. The earlier windows test transfer retrospectively. They do not extend the original leaderboard.

## 1. Which editions can the model see?

The [negative control](../../value/results/coverage.csv) ignores the decision time and looks up an edition by target alone. In R1 it uses future information on 7,841 of 9,648 calls. This is a diagnostic of an invalid join.

The [2024 archive comparison](archive/common.csv) applies the same 2023-calibrated rule to both archives. Filter to cal23 with extra5 equal to zero. NOAA denotes the NCEI archive. The labels and evaluation dates stay fixed. Common restricts the eligible bulletin slots and keeps decisions with no surviving input.

| Evaluation | NCEI | IEM | Either on common slots |
|---|---|---|---|
| R1 timely hits / 36 events | 9 | 15 | 9 |
| R1 false hours | 507 | 771 | 498 |
| R2 hits / 39 X1+ days | 15 | 20 | 15 |
| R2 false days | 45 | 68 | 45 |

## 2. Do both services lose the same files?

[Service pairs](archive/roster.csv) and [summary](archive/summary.csv) separate the default stress from a deletion test at the dates of archive gaps. Removing unmatched slots in place reverses one of 110 intact hit comparisons and one utility comparison. The family of allowed interruptions describes possible outcomes on fixed dates. Neither the archive nor these scenarios measures delivery to end users. Compare the [age feature](archive/age.csv) with the [controlled backup intervention](archive/control.csv). See [reproduction and fields](archive/README.md).

## 3. Which gains transfer?

[Development losses](models/scores.csv) cover LightGBM on all seven tasks and recurrent models on D1 and D2. [Coupling](models/coupling.csv) compares the same GRU with and without additional physical predictors. The residual tree target was added after inspecting the direct forecasts.

[Flare days](models/flare.csv) and [coverage](models/coverage.csv) separate the MLP minus bulletin Brier difference by event status. The 2024 labels were excluded from these refits. That year was previously used for calibration. [Flux](models/flux.csv) compares 331 additional 2023 issues to the original 981. Select lead all, lag 27 and contrast attenuation. All five earlier intervals include zero. See [models and reruns](models/README.md).

For both studies, use a separate clean checkout of the [input release](https://github.com/zubin-zhou/SpaceWx-Bench/tree/4b9856e0a91f6d23711921f4787c62bc46aa8aa7). The verification records cover the included inputs and outputs of each analysis. Provider files and local fitted checkpoints remain outside this directory.
