# Can an apparent contender actually finish first?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This is a follow-up on the [four transfer panels](protocol.md), not a new independent test. Before this plan we know the two-policy scores for relaxed versus strict autoregression (AR), strict AR versus the twelve-bin median, the secondary Helios 1 fit, phase checks and [masking diagnostics](recovery-design.md). We know that sharing missing speeds can rule out some **pairs** of signs. We have not computed the three-entry winner sets, their differences from pairwise tests or the worst-case regret of these entries. Fix these questions before evaluating them. Report all panels even if the additional constraints never matter.

## Fixed services, populations and masks

Use the existing three issuance rules with their original predictions. R is relaxed AR, S is strict AR with the same fit and M is the trailing median using at least nine of the twelve most recent eligible bins. R and S are two services with the same model. Use the primary Helios 2 fit for PVO. Fill abstentions identically for all three with 400 km/s for policy 1 and the scheduled last speed if present, otherwise 400, for policy 2. No new fitting, forecasts, lead, time window, masking or outcome range selection.

Keep the previously defined full schedules, nominal [125,1000] km/s unknown speed range, and one physical speed per verifying hour shared by every service and policy. Use equal orbit weights on the two original development panels and uniform issue weights on the new Solar Orbiter arc and PVO. The four midnight schedules are the main illustrations. Also report all 24 phases plus pooled hourly schedules for all four panels, and the four midnight schedules under [0,1500] km/s. These are dependent, retrospective sensitivity checks. Use measured scores with their own within-group denominators only for context.

The local issuance tables have already been generated. Freeze the identities below before this analysis. Only the hashes are published because direct persistence encodes source measurements. The earlier transfer manifest pins the data.

| Table | SHA-256 |
| --- | --- |
| `solo-issuance-local.csv` | `b7bb28fcd7971925d956c7f2469d6570186b97337a07e4861d517581d8d4d0aa` |
| `psp-issuance-local.csv` | `0c6faa40cf344d6891a04d66a0bb3867a0b1dd65d39988b608596fda655ebe3d` |
| `solo_later-issuance-local.csv` | `fb8cc86e0dce319aa6c65d0cb9807149b7e1c545560e1969e1b93ae3330d4f99` |
| `pvo-issuance-local.csv` | `f12a06db806bb143948b9d5ed85c79c54b61899a8d87b10749ac4381f3a8c0d7` |

These are Windows hashes. The PVO file also has a Linux realization (`200c5e2fbc666982b4e75c92c672df7abf4f94b6dd1ede42d9ebc2f0f6cb6cf5`). The radial projection uses cosines. Both have SHA-256 `bf9066d48a17af145a8abe5a2e31d4a7c6ea11c2a7dcf1d035c976dd4807f745` over the rows without the header after formatting nonempty forecast and last-speed fields to eight decimal places with LF row endings. The check leaves all keys, states and blanks untouched. Score the native values. No other input changes are allowed.

## Which first-place claims survive?

For a proposed strict winner require every competitor's scheduled mean squared error (MSE) minus that winner's MSE to exceed `1e-9` in squared speed units. Report ties separately from strict wins. A sole possible strict winner need not be a guaranteed winner. Call an entry guaranteed only when its gaps against every competitor are strictly favorable over the entire box.

1. **Separate sign tests.** For each policy, first allow each comparison its own completion. List contenders that could beat each rival separately. Compare with the set that can beat **both at once** using the same completions. Report losses of possible first places and how many policy schedules have any loss.
2. **Across policies.** Start from the Cartesian product of the two within-policy feasible winner sets. For each of its nine or fewer candidate pairs, require one completion to satisfy all four inequalities. Report exclusions by enforcing one set of speeds across policies. Also count how many such exclusions survive every two-inequality test and therefore need more than pairs of tests. Two policy winners may be the same entry.
3. **Decision cost.** Separately under each policy, compute each service's largest attainable excess MSE over the best of the three services on the same completion. This is its worst-case regret. Take the largest of zero and each pairwise upper bound on its excess MSE. Report the entries with the smallest such regret and where the measured winner differs. This is a sensitivity to a stated worst-case objective, not a recommendation to deploy or a prediction of realized regret.

## Verification

Squared-loss differences are affine in a missing outcome. Maximize the smallest required gap over the shared box, with each unknown rescaled to [−1,1]. Check a feasible primal assignment and a normalized nonnegative dual mixture of gaps whose maximum bounds the margin from above. Require the two margins to agree within `1e-6` squared units, with a numerical ambiguity flagged rather than forcing a strict decision when the bounds straddle the sign threshold. Cross-check two-inequality answers with the existing breakpoint calculation, recompute outcome-level losses at witnesses and cover cancellation, ties, repeated target keys and infeasible examples. Retain negative results, unresolved orders and any implementation deviations. No confidence levels or independent replication counts are attached to this finite set of possibilities.
