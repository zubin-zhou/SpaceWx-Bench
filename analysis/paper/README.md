# Check the forecasts and their warnings

Run from the checkout or starter root with Python 3.11. No private files are needed to check the published summaries.

~~~sh
python wxbench.py paper
python wxbench.py link --out ../ridge
python wxbench.py paper --resample
python wxbench.py coverage --solve
~~~

All commands after the first need NumPy 2.2.6. Use [the first-run guide](../../START-HERE.md) to submit a model. All comparisons on reused dates describe these calendars. The benchmark does not estimate the frequency of future outages.

| Paper result | Inputs and calculation | Expected check |
|---|---|---|
| Tables 1, 2, 8, 10, 11 and Figure 3 | [Panels](../primary/results/panels.csv), [task scores](../primary/results/primary.csv), [paired decisions](data/comparisons.csv). Run **check** to validate panel aggregation and **paper --resample** for the updated measurement tasks. | 23,489 verified primary calls. 264 of 585 open contrasts pass Holm. D3 DLinear 97.739 km/s. |
| Tables 3, 4, 12–18 and Figure 4 | [Paired inputs](../history/REBUILD.md), [storm errors](../decisions/README.md) and [matched controls](../matched/README.md). Run **python analysis/audit.py matched**. The calibrated single-field model and the two-lead fit have different training rows. | D2 fixed forecast advantage on 2023–24 falls from 0.610 to 0.007 nT. |
| Tables 5, 6, 19–22 and Figures 1, 2, 5 | **coverage --solve** rebuilds the two-run extrema on fixed services. [Policy records](../decisions/policies.csv), [change points](../warnings/README.md), [LSTM storm notices](data/kevents.csv), [endpoint replay](data/kendpoints.csv). **tradeoff --out ../curve** draws the rule sweep. | 29 vs 30 storms. The attention LSTM covers 29 vs 26 with 21 in common. Q denotes the historical proxy and A retrospective OMNI. |
| Table 23 and Appendix G | [Flux by date](data/solar_daily.csv), [selected fits](data/fits.csv), [training coverage](data/training.csv), [adapter scores](data/tsummary.csv), [physical controls](data/dsummary.csv), [historical replay](data/r1stats.csv) | 12.310, 1.784, 1.821 and 0.109 sfu. The earlier replay uses different inputs and no alert when the bulletin is absent. |

## Group nearby storms (Table 5C)

**python wxbench.py paper --resample** merges storms separated by less than 24 quiet hours. It computes notice relative to the first onset in each group, verifies both services against [the group records](../decisions/coverage/episodes.csv), then assigns each hit to that first day. The 59 groups give 22 versus 24 hits. The difference is +2 with a pointwise 95% interval of [−3, 8] from 3,000 paired circular 27-day block draws within years. The same draws give +1 [−7, 10] on the original 104 storms. The two scoring rules describe different events.

## When a search misses a reversal

Run **python analysis/paper/outage.py** from either root (NumPy 2.2.6). This uses the strict joint ceiling and the eleven-service comparison in Table 7B. The four-run experiment changes the number of runs from two to four while retaining the 33-file annual limit. It does not use the matched proxy rule of Table 7A.

| 2025 pair | Intact | Greedy witness | Exact minimum witness | Exact range |
|---|---:|---:|---:|---:|
| Linear vs Patch | 23 vs 16 | 19 vs 17 | 15 vs 18 | −3 to 13 |
| Tabular vs Patch + text | 22 vs 14 | 17 vs 14 | 16 vs 14 | 2 to 13 |

**Trace the first reversal.** On 5 April at 00 UTC, notice switches from Linear to Patch. For the call giving 45 hours of notice, removing file 121 (3 April at 00:30 UTC) invokes the fallback. Other Linear warnings also disappear. On 2 October at 18 UTC the 48-hour call loses files 481 and 480 and switches to the Patch fallback. The complete minimum uses file indices 121–123, 143–154, 480–481 and 551–553 inclusive. These are model stress tests, not reports of actual outages.

[Local alert tables](data/outage.json) store file names, calendar breaks, storms, notice hours and ordered alternatives. Each alternative contains a file index followed by binary decisions for Linear, Patch, Tabular and Patch + text. Index −1 denotes the fallback. The independent scan charges each event at its last relevant file. It optimizes both directions and checks the saved greedy and optimal file lists by replay. [All methods](../history/data/method_pairs.csv) report yearly margins. The only discrepancy for the two-run segment bound is three utility hours, leaving the ordering unresolved either way.

To reconstruct the local tables from the full checkout, follow the study preparation command in experiments/README.md. From an empty external directory run **python /path/to/analysis/paper/build_case.py /path/to/prepared/studies** with NumPy. It reads the fixed alternative forecasts and rebuilds the joint validation thresholds before extracting decisions.

## How to interpret the checks

D1.csv, D2.csv and D3.csv contain sums of squared error for each model and replicate, grouped by time block or spacecraft orbit. The number after @ indexes the replicate within each model. See [the three-seed directional scores](data/seeddirections.csv) for seeds 17, 43, 101 in that order. Take a root for each seed, average directions equally for D3, then average seeds. **paper --resample** reconstructs the 153, 171 and 120 paired tests with the same 20,000 draws per task. It also checks the updated D3 detectable gap and all four flux intervals with paired 28-day blocks. **paper** checks the other tasks against their released summaries. [Paired model values](data/seedpairs.csv) and [sensitivity to block length](data/seedpower.csv) use Holm within task, roster and span. The estimated 80% threshold in Figure 3 is for a single pair.

## Optional fitting in a private workspace

Fit scripts use a full checkout. Run them by absolute path from a new directory outside the checkout so generated files stay local. Keep this directory private. Respect [source terms](../../SOURCES.md). The distributed statistics permit checking comparisons even when historical editions cannot be recovered. They do not replace observations for refitting.

* **Table 23.** Extract only transfer/inputs.zip from kits/studies/SpaceWx-Bench-Transfer.zip into this directory as inputs.zip. Use NumPy 2.2.6, SciPy 1.15.3 and LightGBM 4.6.0. Run **python /path/to/analysis/paper/fits/flux.py**. It checks input hashes, overlap with D6 and both original prediction hashes, then records all 48 validation candidates. Compare fits.csv with [the registered choices](data/fits.csv). [Verification vintages](data/versions.csv) cover the 17 earlier years.
* **Neural experiments.** Use a separate PyTorch GPU environment with one visible device. For D1–D3 and D6 use **wxbench.py export --tasks D1 D2 D3 D6 --calendars PATH --out PATH/arrays** after [recovering the calendars](../../docs/ACCESS.md). Keep arrays under the working directory. For D2 run **hdtrain.py 2023-012-012 2024-012-012 2025-012-012**. The two groups of digits index seeds and offsets. Compare [storm errors](data/devents.csv) and [paired differences](data/dcontrast.csv).
* **Chronos-2.** Place the [fixed checkpoint](https://huggingface.co/amazon/chronos-2/tree/29ec3766d36d6f73f0696f85560a422f50e8498c) under weights/chronos2_public and its chronos_forecasting wheel under weights/chronos_public. The script checks the digests before loading. Run **extprep.py** for the 81-day histories and **ttrain.py D2:2023:17** for one fit. Use the [task, fold and coverage list](data/tcoverage.csv) with seeds 17, 43, 101. Compare frozen and adapted predictions on the same rows. D6 uses 81 days for both, unlike Table 2.
* **Attention LSTM.** Prepare proxy/study with **wxbench.py trial --source PATH --out PATH/proxy** and the [registered observations](../history/REBUILD.md). Use CPU PyTorch 2.5.1 and NumPy 2.2.6 for the proxy. Run **kprep.py**, then **ktrain.py B17 B43 B101 Q17 Q43 Q101**, then **kscore.py** in that directory. Select a shared epoch by validation Brier loss after averaging probabilities. Compare [year and arm totals](data/kscores.csv) and [common outage ranges](data/kbounds.csv). The independent A comparison retains its accelerator fits. Hardware and library changes can alter individual neural fits.

The lightweight commands never download weights or train networks. Missing or revised observations prevent an exact refit. Record that condition alongside any new results.
