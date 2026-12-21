# SpaceWx-Bench: Forecast Accuracy and Event Coverage in Space Weather Prediction

[Read the paper (PDF)](SpaceWx-Bench-KDD-2027-preview.pdf) · [Get the current starter](../kits/README.md) · [Run a model](../START-HERE.md) · [Use the exact version cited in the PDF](https://github.com/zubin-zhou/SpaceWx-Bench/tree/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece)

## Verify the main comparison

Use the **current** checkout or starter with Python 3.11. Run these commands in the root, one directory above this guide in the repository. They use bundled records and the standard library.

~~~sh
python wxbench.py doctor
python wxbench.py coverage
python analysis/decisions/notice.py
~~~

| What to check | Expected result |
|---|---|
| First warnings vs. repeat hits | Both services hit 63 intervals. Bulletin covers 29 storms and History covers 38. |
| Event identity | 12 short storms gain a warning and three storms lose one. |
| Advance notice | Of the 26 storms caught by both, 24 have equal notice and two have later notice with History. |
| False alerts | 1,089 versus 1,077 test hours at the same validation allowance of 127 quiet targets. |

To inspect the example in Figure 2, find **30 October 2025 at 09:00 UTC** in [the storm records](../analysis/decisions/storms.csv). One bulletin supports both the first hit and a repeat. Removing it eliminates the warning.

## Locate the evidence

| In the paper | What you can inspect or reproduce |
|---|---|
| Tables 1–3 and Figure 3 | [Task definitions](../docs/TASKS.md), [primary scores](../analysis/primary/results/primary.csv) and [matched comparisons](../analysis/primary/DESIGN.md) |
| Figure 4 and Section 4 | [Gains from new inputs](../analysis/history/data/interaction.csv) and [case selection](../analysis/evidence/README.md) |
| Table 4 | [Depth and timing on 24 Dst storms](../analysis/decisions/timing.csv) |
| Figures 1–2 and Table 5 | [Timely hits, repeats and first warnings](../analysis/decisions/README.md) · [Storm intensity and 24-hour grouping](../analysis/decisions/coverage/episodes.csv) |
| Figure 5 and Table 6 | [Validation allowance and false hours](../analysis/tradeoffs/README.md) · [Explore the tradeoff](../analysis/warnings/README.md#explore-the-main-result-offline) |
| Table 7 | [Coverage bounds](../analysis/decisions/coverage.py) · [All three outage designs](../analysis/warnings/stress.py) · [Solver comparison](../analysis/history/data/methods.csv) |
| Appendix A | [Data availability and original inputs](../docs/ACCESS.md) |
| Section 7.2 and Appendix E.2 | [Unmatched archive slots](../experiments/findings/archive.csv) and [hit counts after removing those files](../experiments/findings/gap_models.csv) for the eleven services in Table 7B. [Simulated gap patterns](../analysis/primary/results/gap_design.csv) use the pooled fit. |
| Appendix E.4 | [Fixed missing-file lists](../analysis/decisions/joint_files.csv) · [Service interruption check](../analysis/decisions/notice.py) |
| Appendix F | [Step-by-step guide](../START-HERE.md) · [Version and checksum checks](../docs/RELEASE.md) |

## Understand the bounds

With NumPy 2.2.6, `python wxbench.py coverage --solve` recomputes the paired two-run range. On the observed dates, History leads by **1 to 12 storms** when both services lose the same bulletins in at most two runs per year, up to 5% of files. With four runs, a feasible outage leaves Bulletin with 28 storms and History with 26. The positive two-run lower bound persists in 199 of 999 date resamples. This fraction measures sensitivity to the mix of storms.

## Version and data scope

The PDF links to a [fixed starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/kits/SpaceWx-Bench-Start.zip) for its original commands. Use the [current starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) for `doctor` and the standalone Table 5B check. Both packages use the same underlying storm records.

You can solve the Table 7A bounds offline. Refitting the proxy or replaying the joint interruptions in Appendix E.4 requires [154 provider inputs](../analysis/history/REBUILD.md). The offline OMNI example uses another feed. Keep its comparisons separate.

[Figure scripts](../analysis/tradeoffs/README.md) · [PDF layout report](layout.json) · [Supporting technical protocols](Protocols.pdf) · [Credits](../SOURCES.md)

