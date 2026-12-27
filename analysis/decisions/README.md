# Forecast accuracy and event coverage

**Scope.** These study-specific records include annual-update controls. Use the [V12 Frozen guide](../../docs/FROZEN.md) for current D7/R1 scores and paired comparisons.

[Event records](storms.csv) · [Daily contributions](daily.csv) · [Timing errors](timing.csv) · [Input and model references](../history/REBUILD.md)

Run at the root of the starter, checkout or paper source. Python 3.11 suffices for the first command. The second uses NumPy 2.2.6.

~~~sh
python analysis/decisions/check.py
python analysis/decisions/check.py --intervals
~~~

## Start with the matched comparison

From this package root run **python analysis/decisions/coverage.py**. The starter and the full checkout also provide **python wxbench.py coverage**. Standard Python 3.11 suffices. The command reconstructs event counts from the released decisions and summarizes the stored annual extrema. For independent optimization install NumPy 2.2.6 and add **--solve**. Use **--block 7** or **--block 54** for the shorter or longer blocks. The default is 27 days.

| Observation product | Validation rule | Fallback | Covered events |
|---|---|---|---|
| Archived SWPC wind with provisional OMNI2 Dst (Q) | Equal use of 127 negative targets | Shared measurement model | 29 → 30 |
| Same proxy | Strict ceiling, 111 vs 127 used | Same | 24 → 30 |
| Retrospective OMNI (A) | Equal use of 127 | Shared within OMNI | 22 → 16 |

Each event consists of consecutive Kp ≥ 5 intervals. Only alerts at least 12 hours before onset count. The [event descriptors](coverage/episodes.csv) give peak Kp in thirds and group membership.

### Rebuild the shared outage bounds

The [annual extrema](coverage/bounds.csv) give History minus Bulletin for event counts H and the illustrative score U = 48H − false hours. Row zero uses the observed dates. Rows 1–999 within each block length use circular resampling separately by year. Weight a hit on its onset date and a false alert on the target date. Repeated dates keep the same files. Use the same draw number when adding annual endpoints. The score can stay positive without additional outages yet lose its guarantee under the most adverse permitted outage. These fractions measure stability under date reweighting.

The [2025](coverage/score2025.json) and [2026](coverage/score2026.json) response tables supply the local changes for each affected event or negative target. Each row contains the UTC time, sorted zero-based file IDs and an array of changes relative to the intact margin. Array index bit j marks the loss of file j in that row. The hours field records changes in **negative** false hours. Constant rows contribute through daily.csv alone. File indices at gaps start a new run even if the preceding file is missing. Each year permits two runs and at most floor(files/20) lost bulletins. Each candidate loss set applies to both services.

The independent NumPy solver checks all 999 annual pairs of draws and the original dates. In 535 of the 999 draws History leads with intact files. No draw retains that lead across all two-run outages. The observed range is −6 to +5 storms.


## Check Table 6B and first warnings

From the current package root run **python analysis/decisions/notice.py** with Python 3.11. This joins the storm and peak records by onset, separates first warnings from repeat hits, and compares notice only on shared hits.

For the optional interruption scenarios in Appendix E.3, first [prepare a proxy study](../warnings/README.md) using the 108 registered inputs. From the root run **python analysis/decisions/notice.py --repo . --study ../proxy/study**. The [missing-file lists](joint_files.csv) describe fixed scenarios. This check requires the local proxy study and cannot estimate actual outage rates.

## Follow one storm

Each row of storms.csv describes one service and storm. The 64 timely intervals for Bulletin include 35 repeats. The 56 for History include 26. Seven storms gain a warning and six lose one.

| Onset (UTC) | Timely intervals with the outlook | With history | Notice, hours |
|---|---:|---:|---|
| 2025-06-02 06 | 11 | 2 | 36 vs 24 |
| 2025-10-30 09 | 0 | 2 | 0 and 48 |

**storms.csv** supports Figure 1. **windows.csv** also includes false hours and the Brier loss over both leads. **daily.csv** assigns each hit to onset and charges false hours by target day. Error sums average the two squared errors per target before adding across a day. The interval command draws the paired 27-day blocks again. For the current vector figures, see the [drawing scripts](../tradeoffs/README.md). The earlier plot.py renders the event diagnostics separately. Figures 3 and 4 use the [primary](../primary/DESIGN.md) and [history](../history/README.md) analyses.

## Recompute from model outputs

Use a full checkout or starter and follow [the input and fit instructions](../history/REBUILD.md) through the scoring step. This requires authorized copies of the registered observation products. With the resulting private work directory named study, run

~~~sh
python analysis/decisions/recount.py --study study --out ../recount
~~~

This reassembles the ordered 24 and 48 hour calls, shares the same measurement fallback for all four services, calibrates on validation negatives and reconstructs storms.csv, windows.csv and daily.csv. Compare counts before comparing rounded probabilities. Numerical precision can affect tied ranks.

The main comparison matches 127 distinct quiet validation targets. The [interactive report](../history/index.html) uses the joint ceiling with strict thresholds.

## Other comparisons

- **policies.csv** contains hits, false hours, actual 48-hour notice counts and pooled loss. Select policy equal, cap 5, year all for the main results. legacy denotes the strict ceiling. allocate chooses among five lead mixes by validation hits. hash1 through hash31 repeat the tie check alongside equal (seed zero). **thresholds.csv** gives the actual allowance used and the score and tie boundaries. An unused lead has an unreachable cutoff of 2. **refit.csv** records the second training window.
- A and Q denote the retrospective product and the SWPC wind proxy with provisional Dst. B is the outlook with lead, R adds measurement history, S adds a measurement probability and SR adds both. The unqualified fits use ridge. LightGBM, TCN and Patch carry their own prefixes. Dst, LastDst, SW, Drive, Mask, Rec27 and CME denote input controls. **alerts.csv** counts timely warnings. **masking.csv** and **shifts.csv** summarize feature replacements and circular shifts. The timing feature comes from issued [NASA CCMC notifications](https://ccmc.gsfc.nasa.gov/tools/DONKI/). The analysis tests message timing alone. These historical timing controls are outside the current paper and are not required for its R1 results.
- **dst.csv** and **dst_pairs.csv** give full and paired scores. **timing.csv** gives 24 storm errors per model. amp measures absolute depth error, delay is signed in hours, fixed scores the observed minimum time and early scores issues preceding storm onset. The paper reports mean absolute delay. The key identifies a storm by its observed hourly minimum. **images.csv** and **image_pairs.csv** give the initial and expanded flare validation studies. The frozen readout is excluded from formal test rankings.

## Try the Dst residual models

Prepare D2 with the scalar dependencies and verified providers. Point --calendars at the parent of the D2 calendar. This command runs the decaying-driver residual model.

~~~sh
python wxbench.py run --tasks D2 --calendars ../scalar/calendars --model analysis/decisions/dst_models.py --out ../residual
~~~

Set the environment variable DST_METHOD to direct, resid, offsetQuiet or persistence and choose a fresh output directory for each. The first two should score about 22.16 and 22.25 nT. Each has the same lagged inputs and validation choices. The fixed physical reference uses no future wind. The paper reports additional diagnostics from stored summaries. Individual predictions, source observations and training caches stay private.
