# Forecast accuracy and event coverage

[Event records](storms.csv) · [Daily contributions](daily.csv) · [Timing errors](timing.csv) · [Input and model references](../history/REBUILD.md)

Run at the root of the starter, checkout or paper source. Python 3.11 suffices for the first command. The second uses NumPy 2.2.6.

~~~sh
python analysis/decisions/check.py
python analysis/decisions/check.py --intervals
~~~

## Follow one storm

Each row of storms.csv describes one service on one observed storm. For each model, count alerts for positive calls, merge them by target, remove intervals without an alert at least 12 hours before onset and credit each storm once. An alert for the third interval at a 48-hour lead gives 42 hours of notice. A miss receives zero hours. Both models flag 63 distinct intervals in time, spread over 29 or 38 storms.

| Onset (UTC) | Timely intervals with the outlook | With history | Notice, hours |
|---|---:|---:|---|
| 2025-06-02 06 | 11 | 3 | 36 for both |
| 2025-10-30 09 | 0 | 2 | 0 and 48 |

**storms.csv** supports Figures 1, 2 and 5. **windows.csv** also includes false hours and the Brier loss over both leads. **daily.csv** assigns each hit to onset and charges false hours by target day. Error sums average the two squared errors per target before adding across a day. The interval command draws the paired 27-day blocks again. For vector figures run **python analysis/decisions/plot.py** with Matplotlib. The script writes coverage.pdf, inputs.pdf and events.pdf next to the CSV files. Figures 3 and 4 use the [primary](../primary/DESIGN.md) and [history](../history/README.md) analyses.

## Recompute from model outputs

Use a full checkout or starter and follow [the input and fit instructions](../history/REBUILD.md) through the scoring step. This requires authorized copies of the registered observation products. With the resulting private work directory named study, run

~~~sh
python analysis/decisions/recount.py --study study --out ../recount
~~~

This reassembles the ordered 24 and 48 hour calls, shares the same measurement fallback for all four services, calibrates on validation negatives and reconstructs storms.csv, windows.csv and daily.csv. Compare counts before comparing rounded probabilities. Numerical precision can affect tied ranks.

The main comparison uses exactly 127 distinct validation negatives. Both thresholds include the last selected key. The [interactive report](../history/index.html) and the outage demonstrations use a separate common ceiling with strict thresholds, which can leave slots unused. That comparison gives 23 and 38 hits. Keep the two rules separate.

## Other comparisons

- **policies.csv** contains hits, false hours, actual 48-hour notice counts and pooled loss. Select policy equal, cap 5, year all for the main results. legacy denotes the strict ceiling. allocate chooses among five lead mixes by validation hits. hash1 through hash31 repeat the tie check alongside equal (seed zero). **thresholds.csv** gives the actual allowance used and the score and tie boundaries. An unused lead has an unreachable cutoff of 2. **refit.csv** records the second training window.
- A and Q denote the retrospective product and the real-time proxy. B is the outlook with lead, R adds measurement history, S adds a measurement probability and SR adds both. The unqualified fits use ridge. LightGBM, TCN and Patch carry their own prefixes. Dst, LastDst, SW, Drive, Mask, Rec27 and CME denote input controls. **alerts.csv**, **masking.csv** and **shifts.csv** describe alert groups, replacing selected features with training means and circular shifts. The timing feature comes from issued [NASA CCMC notifications](https://ccmc.gsfc.nasa.gov/tools/DONKI/). The analysis tests message timing alone.
- **dst.csv** and **dst_pairs.csv** give full and paired scores. **timing.csv** gives 24 storm errors per model. amp measures absolute depth error, delay is signed in hours, fixed scores the observed minimum time and early scores issues preceding storm onset. The paper reports mean absolute delay. The key identifies a storm by its observed hourly minimum. **images.csv** and **image_pairs.csv** give the initial and expanded flare validation studies. The frozen readout is excluded from formal test rankings.

## Try the Dst residual models

Prepare D2 with the scalar dependencies and verified providers. Point --calendars at the parent of the D2 calendar. This command runs the decaying-driver residual model.

~~~sh
python wxbench.py run --tasks D2 --calendars ../scalar/calendars --model analysis/decisions/dst_models.py --out ../residual
~~~

Set the environment variable DST_METHOD to direct, resid, offsetQuiet or persistence and choose a fresh output directory for each. The first two should score about 22.16 and 22.25 nT. Each has the same lagged inputs and validation choices. The fixed physical reference uses no future wind. The paper reports additional diagnostics from stored summaries. Individual predictions, source observations and training caches stay private.
