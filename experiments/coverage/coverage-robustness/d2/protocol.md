# D2 test of an alternative fallback and a Dst-only model

## Design fixed before fitting the Dst-only model

Use the 12 December 2026 15:28:13 UTC archive cutoff and the public fixed core manifest. This is a retrospective extension on a known grid. The strict and native tree forecasts, the comparison with persistence and an exploratory check using half the latest Dst are already known. All comparisons below are conditional on these existing archives and fitted folds. They do not provide an independent test period.

Retain all 8,760 three-hour origins from 2023-01-01 00 UTC through 2025-12-30 21 UTC and their targets at +24 h. The primary score is issue-weighted RMSE in nT. Use the existing tree training membership for each issue year, identical target and eligibility clocks, and the 5 December cutoff of the previous year. Fit one Dst-only Ridge per fold with intercept, alpha 1, and 24 hourly Dst inputs starting at t−2 through t−25. Standardize columns using the training fold only, with population standard deviations. Use double precision and no model selection. Reconcile the source, feature, target, membership and forecast-time clocks before reporting. Require every Dst input and target on this grid to be observed. Fail on a missing Dst input rather than quietly changing the issued dates. No model changes based on test scores.

## Contrasts

1. Compare the original native tree (A) with its strict version (B). Apply the same fallback to both, first the latest Dst, then the frozen Dst-only Ridge. Report the change in their RMSE gap as the Ridge-fallback gap minus the persistence-fallback gap, recomputed within paired draws. An improvement for A has a negative sign. A positive change in the gap indicates that the Ridge fallback favors B relative to the persistence fallback.
2. On every scheduled issue compare the strict tree against Ridge, then the native tree against Ridge. Use persistence for any abstention on either side. Report the paired direct and fallback-policy differences A minus B. The Ridge used in this comparison is trained as an independent prediction rule on the same training rows. These comparisons are related, not independent replications.
3. For each policy pair, classify every issue according to the forecasts before fallback (both, only A, only B, neither). Report per-state counts, observed weights and contributions to the policy MSE difference relative to the entire measured set. Check that the four contributions sum to the total squared-error difference. Keep empty states explicit.
4. Repeat each comparison after excluding the previously fixed 26 target hours tagged to the event starting 10 May 2024 19 UTC. Keep the original time axis for resampling. Report the 705 originally incomplete windows as a descriptive subset and include separate annual summaries. Never choose a fallback on the test set.

Use 4,000 paired draws, year-stratified circular moving blocks of 28 days (224 grid issues), PCG64 seed 314159. Truncate the final block in each year. Carry all masks and forecasts together and compute pointwise percentile 95% intervals. Suppress intervals if fewer than 95% of draws are usable or fewer than two contributing blocks exist.

## Checks

Generate forecasts from a chronological stream of feature rows and the schedule with each training fit fixed. Compare against direct source-hour lookups, check both prediction and issuance under future-input and held-out-label perturbation, and detect a deliberately invalid future-reading control. A retrospective isolation test cannot guarantee compliance of arbitrary third-party CSV submissions. Independently reconcile the Ridge linear predictions, all four state contributions, the original tree gap and the paired change in gaps. Do not publish observed time series or private paths.
