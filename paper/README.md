# SpaceWx-Bench: Evaluating Space Weather Forecasts and Warnings under Operational Constraints

[Read the paper (PDF)](SpaceWx-Bench-KDD-2027-preview.pdf) · [Download the starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · [Run a model](../START-HERE.md#3-bring-a-predictor) · [Verify the edition](../docs/RELEASE.md)

The paper has eight pages of main text, one page of references and nine pages of appendices. The PDF links to the frozen code and download archives.

## Verify the main comparison

Use edition **2026.12.24.1** of the checkout or starter with Python 3.11. Run these commands in the root, one directory above this guide in the repository. They use bundled records and the standard library.

~~~sh
python wxbench.py doctor
python wxbench.py coverage
python analysis/decisions/notice.py
~~~

| What to check | Expected result |
|---|---|
| First warnings vs. repeat hits | Bulletin reaches 29 storms in 64 timely intervals. History reaches 30 in 56. |
| Event identity | Seven short storms gain a warning and six storms lose one. |
| Advance notice | Of 23 shared storms, 21 receive equal notice and two receive less with History. |
| False alerts | 1,077 versus 894 test hours at the same allowance of 127 quiet validation targets. |

To inspect the example in Figure 2, find **30 October 2025 at 09:00 UTC** in [the storm records](../analysis/decisions/storms.csv). One bulletin supports both the first hit and a repeat. Removing it eliminates the warning.

## Run the detailed checks

With NumPy 2.2.6 installed, use a fresh output folder.

~~~sh
python wxbench.py paper --resample
python wxbench.py link --out ../trace
python analysis/paper/outage.py
~~~

Run **python analysis/roster/compare.py** for Table 3 (expanded, 120 entries) and Table 23 (fixed, 87 entries). The two sets yield 585 of 1,190 and 264 of 585 distinguishable pairs, respectively.

The **paper --resample** command repeats the D1–D3 paired tests and computes the Table 6C interval. Requiring 24 quiet hours between groups leaves 59 groups and a difference of +2 [−3, 8]. The second follows a single ridge model through 4,840 D7 predictions at 24 hours, 4,824 matched targets, and 9,648 R1 calls. Only 630 missing-outlook calls use fallback. The retrospective OMNI result is 21 storms and 744 false hours. The third command reproduces a 2025 reversal from 23 vs 16 to 15 vs 18 under the strict ceiling in Table 8B.

## Locate the evidence

| In the paper | What you can inspect or reproduce |
|---|---|
| Tables 1–3, 23 and Figure 3 | [Task definitions](../docs/TASKS.md), [primary scores](../analysis/primary/results/primary.csv) and [matched comparisons](../analysis/primary/DESIGN.md) |
| Figure 4 and Section 4 | [Gains from new inputs](../analysis/history/data/interaction.csv) and [case selection](../analysis/evidence/README.md) |
| Table 4 | [Depth and timing on 24 Dst storms](../analysis/decisions/timing.csv) |
| Figures 1–2 and Table 6 | [Timely hits, repeats and first warnings](../analysis/decisions/README.md) · [Storm intensity and 24-hour grouping](../analysis/decisions/coverage/episodes.csv) |
| Figure 5 and Table 7 | [Validation allowance and false hours](../analysis/tradeoffs/README.md) · [Explore the tradeoff](../analysis/warnings/README.md#explore-the-main-result-offline) |
| Table 8 | [Coverage bounds](../analysis/decisions/coverage.py) · [All three outage designs](../analysis/warnings/stress.py) · [Solver comparison](../analysis/history/data/methods.csv) |
| Appendix A | [Data availability and original inputs](../docs/ACCESS.md) |
| Section 5.4 and Appendix E.2 | [Unmatched archive slots](../experiments/findings/archive.csv) and [hit counts after removing those files](../experiments/findings/gap_models.csv) for the eleven services in Table 8B. [Simulated gap patterns](../analysis/primary/results/gap_design.csv) use the pooled fit. |
| Appendix E.3 | [Fixed missing-file lists](../analysis/decisions/joint_files.csv) · [Service interruption check](../analysis/decisions/notice.py) |
| Appendix G and Table 21 | [Flux training dates, adapted forecasts, recurrent controls and the earlier warning comparison](../analysis/paper/README.md) |
| Appendix F | [Step-by-step guide](../START-HERE.md) · [Version and checksum checks](../docs/RELEASE.md) |

## Understand the bounds

With NumPy 2.2.6, `python wxbench.py coverage --solve` recomputes the shared two-run range of −6 to +5 storms. With four runs the minimum is −9, attained by a replay covering 29 versus 20 storms.

## Version and data scope

[Fixed checkout cited in the PDF](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main)

The starter includes the [paper checks](../analysis/paper/README.md), offline warning records and example predictors. The [download page](../kits/README.md) gives the full ZIP digest. If an upstream archive changes, see [what can still be reproduced](../docs/ACCESS.md#if-verification-stops).

You can solve the Table 8A bounds offline. Refitting the proxy or replaying the joint interruptions in Appendix E.3 requires [108 provider inputs](../analysis/history/REBUILD.md). The offline OMNI example uses another feed. Keep its comparisons separate.

[Figure scripts](../analysis/tradeoffs/README.md) · [PDF layout report](layout.json) · [Supporting technical protocols](Protocols.pdf) · [Credits](../SOURCES.md)
