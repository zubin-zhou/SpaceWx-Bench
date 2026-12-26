# Rebuild the selection, imputation and fallback controls

For the primary comparison in Table 6, use [the paired evaluation](../../analysis/README.md). It builds on this fallback diagnostic and calibrates Always Native on the same 5% allowance.

Run from the root of the full [SpaceWx-Bench checkout](../../README.md). Running the first command needs only standard Python. The remaining commands regenerate predictions, evaluation samples and uncertainty intervals from the inputs listed here. Use a fresh output directory outside the checkout for each run.

~~~sh
python experiments/forecast-audit/run.py
python experiments/forecast-audit/run.py R1 --out ../warnings
python experiments/forecast-audit/run.py D2 --prepared ../local/D2 --wind ../wind --out ../storms
python experiments/forecast-audit/run.py D3 --prepared ../local/D3 --torch-python /path/to/torch/python --out ../transfer
~~~

| Result | Inputs | What to inspect in the output directory | CPU time in one cached run |
|---|---|---|---|
| Summary check | [19 derived tables](controls/index.json), Python 3.9+ | Checksums and headline contrasts printed to the terminal | under a second |
| R1 fallback diagnostic | Repository only, no download | results/r1_scores.csv, r1_changes.csv, r1_events.csv and r1_cuts.csv | 7 s |
| D2 selection control | Prepared D2 calendar and the three pinned wind files | results/figure2.csv, results/omit_storm.csv and external-results/substitute.csv | 67 s |
| D3 imputation control | Prepared D3 calendar, separate Torch interpreter | results/table3.csv, epochs.log | 45 s |

Times are rounded examples on Windows, excluding setup, data acquisition and calendar preparation. Store all workspaces privately. Individual forecasts and provider observations are outside the distribution. Use the [source register](../../SOURCES.md), [access instructions](../../docs/ACCESS.md) and [task manifests](../../docs/access.json) for attribution, terms and edition checks.

## Rebuild inputs

Use the [project environment](../../docs/START.md) with Python 3.11 and NumPy 2.2.6 for loading and scoring. R1 needs no Torch or LightGBM. For D2 add LightGBM 4.6.0 and SciPy 1.15.3. For D3 point --torch-python at the executable in a second environment with NumPy 2.0.2 and PyTorch 2.7.0. The original CPU fits used Python 3.9.2. Training results can vary with the numerical libraries. The script writes the scores before comparing them with the published estimates.

To prepare D2 or D3 from verified local provider files, run the applicable line with a new destination. Substitute your input paths. The D2 wind directory must contain the exact train.csv, test.csv and README.md identified by [the wind manifest](../comparisons/external/sources.json). The [D2 guide](../comparisons/external/README.md) describes acquisition and checksum checks.

~~~sh
python analysis/tools/benchmark.py inputs --tasks D2 --d2 PATH_TO_D2_FILES --local-only --prepare ../dst-calendar
python analysis/tools/benchmark.py inputs --tasks D3 --d3 PATH_TO_D3_FILES --local-only --prepare ../transfer-calendar
~~~

For these examples pass ../dst-calendar/D2 and ../transfer-calendar/D3 to --prepared. Existing calendars use the same directory structure. If a historical edition is unavailable, the summary check and R1 remain usable.

## Reading the outputs

**D2.** Hold the predictions fixed. Compare all, native_complete and retained. Ridge RMSE minus LightGBM RMSE falls from 0.610 to 0.506 to 0.007 nT. The last sample uses the external product's calendar. Its values are exchanged only in the separate substitution check. The low and high columns bound the gap reduction relative to the external subset within each row. The omitted-storm check uses a 24-hour quiet gap.

**D3.** Each row uses 77 training and 42 validation calls on PSP. Test labels join after the fits. The first binary digit chooses training-mean or forward filling. The second activates missingness indicators. Positive gaps favor the network. Compare the five-seed mean across all 419 verified calls and 304 complete calls. The four settings reverse 3, 3, 1 and 2 signs. Intervals resample six orbits in pairs. The 60 neural fits cover the transfer in Table 5. The paper's other two transfer directions are separate checks.

**R1.** For the fallback diagnostic select cap 5, scenario available and models native, latest and both. The script fits three regressions on 2023, selects penalties and joint thresholds using 2024, reconstructs 29,868 input options and scores 104 events. The silent row uses no alert when an edition is missing. It differs from the always-silent reference with zero hits and zero false hours. In r1_changes.csv compare both against latest for the bulletin comparison. The 3,000 paired 27-day draws keep event identities and thresholds fixed.

The historical extensions in Appendix O use additional archives. The 19-table check verifies their reported summaries. These three rebuild commands cover the main comparisons above.
