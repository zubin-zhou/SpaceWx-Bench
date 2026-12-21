# Fair comparisons for deciding which measurement to recover

This is a follow-up to the [one-measurement experiment](../design.md). All forecasts, outcomes and the preceding results are already public. In 443 unresolved D3 midnight outages the length rule settled 257, the empirical rule 262 and disagreement width 179. The first two rules read observed gaps outside each outage. Width is outcome-blind and optimizes a different objective. That contrast alone cannot establish an advantage over simpler rules with the same information. The following comparisons have not yet been scored. They are retrospective controls, not a new holdout.

## Fixed population and outcome

Use every simulated verification outage and both choices of D1 and D2 limits (base and doubled bounds) exactly as in the [existing run](..). Use squared loss throughout. This is 132,914 windows, including the 3,308 primary D3 midnight windows. Report results only among initially unresolved cases. A success requires a guaranteed first place under each of the two backup rules after restoring **one** hidden value. Check the guarantees against the full measured outcomes and the previous selected rows. The three existing comparators are width over both policies, joint length and joint empirical mass. We do not evaluate gains for naturally missing observations.

## Three controls

For each method allow the same inputs as for length and empirical mass. These are the predictions, fixed weights, admissible range, and outcomes strictly outside the mask. Compute the lower MSE gap for each nominee against each rival under each backup, taking the adverse endpoint at every hidden target. An entry is guaranteed if all its lower gaps against the other two exceed $10^{-9}$. A policy is unresolved when no entry is guaranteed.

1. **Unresolved width.** Sum the forecast-disagreement weights in the existing width rule only for policies that are still unresolved. This uses the visible errors to discard settled questions.
2. **Median margin.** Take the unweighted median of all visible readings in the same panel and phase, averaging the two central values for an even count. For each candidate, condition on that one hypothetical reading. Within each policy take the best nominee's minimum lower gap against the other two, then take the smaller value across policies. Select the candidate maximizing this margin. The median is used only to choose what to inspect. Never score with it.
3. **Separate lengths.** For each policy separately, compute the share of the common admissible range for which one new measurement would guarantee its winner. Sum the two shares and maximize that sum. This is the expected number of policies settled under a uniform reference measure. It does not require that the same reading settle both. With only one policy in doubt its order should agree with joint length apart from numerical ties.

Use the existing width relative tie convention for unresolved width. Treat median margins within $10^{-9}$ squared units of the maximum and sums of shares within $10^{-12}$ of their maximum as tied. In all three cases, break ties by the original two-policy width, then earliest hour. No selection uses the current hidden values or scores from any other window. Visible readings can be later than the mask. Forecasts remain fixed as in the original retrospective audit.

## Checks and reporting

Record the choices for every unresolved window before scoring any new control. Test masking by removing or changing withheld outcomes, compare initial flags and old counts, and check winners after the chosen reveals using direct squared losses. Verify separate-length decisions against an independent method on the primary unresolved windows. Include checks on the above one-policy equivalence and on the two-policy case. Report any boundary discrepancies. Never alter a selection after reading the restored values.

Report successes, incremental gains and losses against joint length, and the number of cases with only one or with both policies initially unresolved. Break out primary D3 midnight windows, other D3 phases, D1 and D2, the two durations and the nonoverlapping starts within each duration. Use the same prespecified doubled-bound sensitivities on D1 and D2. Keep all panels even if a simple rule wins or ties. These are overlapping deterministic case counts. They give neither independent samples nor estimates of the probability that a record exists.
