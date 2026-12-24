# How the comparison set and training archive affect results

Use the starter or a full checkout with Python 3.11 and NumPy 2.2.6. Run from the repository root with fresh output paths. The [original scores](../../docs/LEADERBOARD.md) and the default paper command refer to the fixed set in Table 23. The following checks extend that comparison without changing the benchmark calendars.

## Which models take part in Figure 3?

~~~sh
python analysis/roster/compare.py --out ../comparison
~~~

The command recomputes [scores](scores.csv), [leading pairs](summary.csv) and all within-task pairs. It needs only the supplied aggregates. The 87 original task entries are the nonempty model columns in [primary.csv](../primary/results/primary.csv). The retrospective extension adds 33 task entries, including alternatives with worse outcomes. An entry is a forecaster on one task. Each uses the task's train and validation periods, eligible inputs, required outcomes and loss. History length and architecture may differ in the open comparison. Use Table 23's common features to compare learners with the input held fixed.

| Task | Added entries | Basis |
|---|---:|---|
| D1, D3 | 1 each | Adapted Chronos-2, Appendix G.2 |
| D2 | 13 | Adapted Chronos-2, three bidirectional LSTMs with direct, recovery and decaying injection offsets, three physical forecasts (recovery, held and decaying driver) and six trees on the original folds |
| D4, D5 | 1 each | Single-field calibrated outlook, Section 4.1 |
| D6 | 10 | Two change targets on the original inputs, six 81-day fits in Table 16 and frozen and adapted Chronos-2 on 81 days |
| D7 | 6 | Single-field calibration and five additional Section C.3 fits. Ridge on both inputs is already present |

The D2 trees use direct prediction or decaying-driver residuals on their own (direct, resid) or with the physical forecasts added (plus, hybrid). The two other offsets are persistence and recovery (offsetLast, offsetQuiet). D6 H81 columns use the [matched blocks](../matched/results/d6_blocks.csv), averaged across training seeds before summation because MAE is linear in the absolute errors. D7's one-field calibration uses the primary lead, unlike the two-lead fits. See [model details](../../docs/technical/README.md) and the [paired studies](../paper/README.md).

The list excludes partial coverage, validation-only checks, changed training periods, altered clocks, diagnostic mask sweeps and downstream alert systems. This is a specified sensitivity analysis after inspecting results. It cannot certify a winning architecture. The score files identify each included entry. A model's rank depends on which alternatives are included.

### Check the calculation

D1–D7 CSV files hold sums of losses by block and replicate (@). Strata are target years. Blocks start on 1 January, keep partial blocks and use 14, 28 or 56 days. D3 uses whole orbits (span 0) within each transfer direction. Cells contain squared errors for D1–D3, Brier terms for D4, D5 and D7, and absolute errors for D6. Divide by counts before taking a root. D3 gives each orbit equal weight and averages directional RMSE. Each D6 target date keeps three leads together. All other tasks pool calls. The first draw uses all units once. The following 20,000 use shared multiplicities within each stratum. We average scores over individual fits after computing the metric.

The two rosters use identical draws. The leading pair's ratio is its observed gap divided by the shifted-bootstrap gain detectable at nominal 80% power for that pair. Intervals are pointwise. Each Holm family consists of all pairs within a task, roster and span. Compare D6 Direct27 with Direct81 in pairs.csv in both rosters. The 28-day raw p-value stays at 0.003 as the adjusted value moves from 0.045 to 0.159. The new runner-up is H81_ridge_change. The new gap and detectable gain both change. On the primary blocks the original roster resolves 264 of 585 pairs and the expanded roster resolves 585 of 1,190. The two fractions cover different pairs.

## What if more training outlooks were available?

[Prepare the proxy inputs](../history/REBUILD.md) under the applicable source terms. Only the published summaries are needed to inspect [service scores](services.csv) and [paired changes](contrasts.csv). To repeat the fits, use the same 108 files and dependencies as the [proxy trial](../warnings/README.md).

~~~sh
python analysis/history/rebuild.py prepare --source ../inputs --out ../study
python analysis/roster/training.py --study ../study --out ../archive-check
~~~

Only missing 2023 training outlooks are supplemented from [IEM records](../../experiments/kp/wire.csv). For each target we use the latest chosen slot for which schedule, printed time and WMO time all precede or equal issue. Existing values, training labels, observations, reserve, validation and test inputs are unchanged. These clocks do not certify actual delivery. The additional 86 editions cover 637 calls on 43 target days. Coverage rises from 1,760 to 2,103 of 2,912 at 24 h and from 1,529 to 1,823 of 2,904 at 48 h. This supplements one late-year interval, leaving other gaps and uncertain historical edits unresolved.

The primary refit selects the ridge penalty on validation Brier loss and resets each service's cutoffs at 127 distinct quiet targets. Reusing the original penalties gives identical results. Original and supplemented predictions are scored again with the version-aware runner. Per-event notice is recorded in events.csv. Hits accrue on onset dates, false hours on target dates and Brier loss on the 9,648 calls. contrasts.csv reports History minus Bulletin and its change from the original fit. The 3,000 paired circular resamples use 27-day blocks within each test window and seed 20261222. They condition on the fitted services. The supplementary check uses its own draws.

For a negative control, rotate the added forecasts among 42 days with the same 15 lead and hour combinations. Keep the partial seven-call day fixed. The 41 nonzero offsets preserve the masks and values but break alignment with the target date. The resulting net hit counts are descriptive. They do not define a null distribution or an operational input stream.
