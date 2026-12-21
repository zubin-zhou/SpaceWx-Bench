# Secondary check of joint rankings under verification outages

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The [transfer plan](protocol.md) and its four panels are fixed. We have already inspected the 225 main contrasts, including joint feasible sets and leave-one-date diagnostics. In particular we know that requiring the same missing outcomes across both fallback policies excludes some strict winner pairs. The following additional exercise uses the same public observations. It is a diagnostic of the method, with no new test population. Fix this exercise before computing outage statistics. Do not use it to tune methods, masks or fallback choices.

## Where does the extra information come from?

For every one of the 225 transfer contrasts classify any strict pair excluded by simultaneous, but allowed by separate, intervals on [125,1000] km/s.

1. Holding forecasts and decisions fixed, replace **every** verifying value with a free shared unknown in the same range. Count excluded pairs that remain impossible even without a single verification and those that require the actual measured outcomes. This removes information in the scoring step only. Historical measurements used in making predictions remain fixed.
2. Test a simple certificate for each pair. Give its two signed MSE gaps equal weights. If the largest attainable average is at most the sign tolerance, the pair is impossible. Count the extra exclusions beyond this certificate when the nonnegative weights are optimized. Report results separately for the different-model comparisons, the controlled issuance comparisons and the secondary Helios 1 fit. The same comparison at different hours is correlated.

## Outage recovery on known dates

Use only the four 00 UTC panels and the **control** and **different-model** contrasts from the plan. For this check define the finite population as the measured dates in each panel, with equal orbit weights for the two older modern missions and uniform issue weights for the others. Permanently unknown dates have no revealed score and play no role here. Compute the exact pair of winners on that population. Keep all available forecasts, fallback actions and dates unchanged when masking. The experiment concerns an outage of the independent verification record. It does not simulate a live outage of the forecast inputs.

Consider every measured date as a potential **target** start, in UTC. Withhold the verifications in the next 7 or 27 calendar days including that date, with end exclusive. Stop at the population end, retain partial and uninformative windows, and never wrap. Preserve the same population weights when taking bounds. Report all starts in a separate summary, then starts that actually conceal a nonzero paired comparison under at least one fallback. For scoring on only the remaining measured dates renormalize with the usual measured-date rule. Do not treat overlapping starts as independent trials.

Report the following counts per panel, pair and duration.

* Availability-only strict winner pairs that differ from the revealed pair. Report ties and unavailable scores separately.
* Strict winner combinations allowed separately, combinations jointly feasible, and how often at least one is removed by sharing outcomes. Record how often both rankings are certain, including the check that a tie is impossible for either. Never call a unique strict pair a guarantee if a tie could still occur.
* The revealed assignment must be attainable under the shared bounds whenever it has two strict winners. Account for any ties explicitly. Check a deterministic subset of margins by direct linear optimization and all masks against the actual revealed assignment.

Do not infer missingness probabilities from this construction, assign newly recovered real observations, or treat deterministic inclusion of the revealed values as measured calibration.
