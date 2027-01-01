# SpaceWx-Bench: A Multimodal Benchmark for Space Weather Forecasting and Warning under Operational Constraints

[Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench) · [Zenodo v1.4.1](https://zenodo.org/records/25744709) · [DOI 10.5281/zenodo.25744709](https://doi.org/10.5281/zenodo.25744709)

[Read the paper (PDF)](SpaceWx-Bench-KDD-2027-preview.pdf) · [Download the starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · [Run a model](../docs/START-HERE.md#3-bring-a-predictor) · [Verify the edition](../docs/RELEASE.md)

The paper has eight main pages, two reference pages and eleven appendix pages. The [Frozen and Images kits](../docs/FROZEN.md) and [Physics supplement](../docs/PHYSICS.md) can be run independently.

For the exact inputs and commands cited in Appendix G, use the [paper snapshot](https://github.com/zubin-zhou/SpaceWx-Bench/tree/4420cbe11aee3bd8bdb9044dcf0995dc2df3b320). The [provider guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/4420cbe11aee3bd8bdb9044dcf0995dc2df3b320/PROVIDERS.md) distinguishes offline scoring from refits that require local data.

## Operational constraints

Section 2 introduces four constraints. In the storm replay (R1), Sections 5.1 and 5.2 match the false-alarm budget on validation data and count storms warned at least 12 hours before onset. Section 5.3 varies the age of inputs at the forecast deadline. Section 5.4 tests whether rankings hold when both services lose the same files in R1, R2 and R3.

## Citation

See the [citation instructions](../README.md#citation) and [software metadata](../CITATION.cff).

## Verify the main comparison

Use the [paper reproduction guide](../docs/REPLAY-MAP.md) and its pinned starter with Python 3.11. Run these commands in the root without installing dependencies.

~~~sh
python wxbench.py doctor
python wxbench.py coverage
python wxbench.py paper
~~~

| What to check | Expected result |
|---|---|
| First warnings vs. repeat hits | Bulletin reaches 29 storms in 64 timely intervals. History reaches 30 in 56. |
| Event identity | Seven short storms gain a warning and six storms lose one. |
| Advance notice | Of 23 shared storms, 21 receive equal notice and two receive less with History. |
| False alerts | 1,080 versus 897 test hours at the same allowance of 127 quiet validation targets. |

Inspect notice_h by model and onset in [the proxy event ledger](../analysis/frozen/events.csv). The timely warning threshold is 12 hours.

## R1 without Dst

Use the [Frozen kit](../docs/FROZEN.md#r1-control-without-dst) for Tables 7 and 20. The same run also scores the control. Its own Bulletin fallback yields 29 storms at 1,077 false hours. History covers 26 at 777. The change in coverage margin is −4 storms with a paired 95% interval of [−10, 2].

For the 2, 4 and 6 hour controls in Table 20, use the [wind replay kit](../kits/SpaceWx-R1-Wind.zip). These retrospective tests impose operational constraints. Validating delivery requires time-stamped receipt logs and prospective online evaluation.

## Run the detailed checks

With NumPy 2.2.6 installed, use a fresh output folder.

~~~sh
python wxbench.py paper --resample --out ../results
python wxbench.py link --out ../trace
python wxbench.py tradeoff --out ../curve
~~~

To check the *Kept* column of Table 3, run `python run.py --out results` in Physics and inspect `results/roster/sets.csv`.

Run **python analysis/roster/compare.py** for Table 3 (expanded, 120 entries) and Table 14 (initial, 87 entries). The primary blocks distinguish 580 of 1,190 and 263 of 585 pairs, respectively.

Use **--all-pairs** with the paper command to also reconstruct the 110 OMNI service comparisons. The trace example uses OMNI. The proxy comparison includes archived real-time solar wind. Both still use retrospective Dst.

## Locate the evidence

| In the paper | What you can inspect or reproduce |
|---|---|
| Tables 1–3, 14 and Figure 3 | [Task definitions](../docs/TASKS.md), [primary scores](../analysis/frozen/primary.csv) and [paired comparisons](../analysis/roster/summary.csv) |
| Figure 4, Tables 22 and 25, Appendices D and F | [Physics kit](../kits/SpaceWx-Bench-Physics.zip) for candidate sets, solar positions, local vectors and wind observation cutoffs |
| Section 4 and Table 17 | [Gains from new inputs](../analysis/history/data/interaction.csv) and [case selection](../analysis/evidence/README.md) |
| Table 4 | [Depth and timing on 24 Dst storms](../analysis/decisions/timing.csv) |
| Figures 1–2 and Table 6 | [Frozen notices](../analysis/frozen/events.csv) and [validation thresholds and service scores](../kits/SpaceWx-Bench-Frozen.zip) |
| Figure 5 and Table 7 | Run the tradeoff command for 231 validation caps. Check the five families in checks/curves.csv inside Frozen. |
| Table 8 | [Matched service bounds](../kits/SpaceWx-Bench-Frozen.zip) in paired.csv |
| Appendix A | [Data availability and original inputs](../docs/ACCESS.md) |
| Section 5.4 and Appendix E.2 | [Unmatched archive slots](../experiments/findings/archive.csv) and [hit counts after removing those files](../experiments/findings/gap_models.csv) for the eleven services in Table 8B. [Simulated gap patterns](../analysis/primary/results/gap_design.csv) use the pooled fit. |
| Appendix E | The historical annual-update sensitivity has its own [interruption checks](../analysis/decisions/README.md). |
| Appendix C and Table 18 | [Flux training dates, adapted forecasts, recurrent controls and the earlier warning comparison](../analysis/paper/README.md) |
| Table 26 and four supplementary analyses | [Checks](../docs/REPLAY-MAP.md#supplementary-results) |
| Section 4.3 and Appendix F.4, offline only | [AIA channel refit](../docs/AIA.md) on 939 common dates |
| Appendix G | [Step-by-step guide](../docs/START-HERE.md) · [Version and checksum checks](../docs/RELEASE.md) |
| Figure 6, Table 24 and additional C2 tests | [Images kit](../kits/SpaceWx-Bench-Images.zip) for SUVI and historical LASCO C2. Read the included README before running. |

## Understand the bounds

[Reproduce the 63 to 264 hours saved](table8a/README.md) under the two-run constraint in Table 8A. The script checks each annual loss pattern against both services.

With NumPy 2.2.6, **python wxbench.py coverage --solve** verifies a shared two-run range of −6 to +5 storms and −81 to +429 utility hours.
