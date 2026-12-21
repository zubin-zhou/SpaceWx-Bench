# Rolling onset alerts at equal retrospective false alert counts

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This follow-up was specified after seeing the prior [rolling and daily tables](../../linked/RESULTS.md), while checking the manuscript. Those tables use either a fixed threshold with different false alert counts, or a daily schedule with a common rate. They cannot jointly establish earlier warning at the same false alert burden. This is an additional diagnostic on the already examined dates and locked fits. It does not change either original analysis. No new data, threshold tuning, prospective claims or retraining.

## Protocol

Use the linked D2 6–30 h forecast from the eight sealed annual folds. Keep all verified three-hour origins. Score 1993–96 and 2022–25 separately. A distinct event is one hour at or below −50 nT with all 24 preceding hours above that threshold, reachable by at least one scored origin. An alert on a no-entry window costs one, including repeated false alerts. Credit at most one hit per onset, at the earliest successful origin, even if several alerts cover it. Treat earliest lead among hits as descriptive because different models detect different sets.

Rank origins by decreasing forecast, breaking ties by earlier issue. Show reverse ties as a sensitivity check. For budgets of 1, 5 and 10 percent of negative origins, rounded down, accept the longest ranked prefix with at most that many false alerts. This fixes the false alert count exactly. This retrospective comparison uses labels to set the operating point. It is not a deployable threshold. Compare the number of all distinct onsets detected with at least 6, 12, 18 or 24 h remaining. The denominator for each is all reachable onsets, including misses. Record false counts, number of positive alerts, distribution of first leads, and matched, lost and newly detected onsets. Report W, S, B, H, Q for both learners, TCN L and smoothed state rate P. TCN is the three-seed mean.

## Sensitivity to dates

Primary comparisons within learner are W to S, S to H, W to Q and Q to H, plus S to L and L to H for the TCN. Use one family across all 240 differences in detection fraction (two periods by three budgets by four minimum leads by ten contrasts). For each of 28- and 56-day spans, draw 10,000 paired block samples with replacement within each calendar year including final short blocks. Assign each false origin by issue date and group all chances to catch the same onset by the onset date to avoid splitting an event. This moves dependence at block boundaries by less than 30 h. Re-estimate each model's false alert cutoff in every draw. Use the 95th percentile of the maximum absolute standardized departure from the point estimates. Keep zero-variance cells explicit. Also omit each year and reset cutoffs. These are conditional checks on eight years of fitted forecasts with few independent events, not an uncertainty distribution over future cycles.

Independently score each point using the issued probabilities, raw hourly labels and a different ranking implementation. Cross-check perturbations against explicit resampling. Publish aggregate counts, bootstrap hit totals and code. Do not transfer case data. Replaying inference and ranking from scratch requires the matched observations and predictions under the original access rules.
