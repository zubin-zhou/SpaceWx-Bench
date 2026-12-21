# Which records are needed to verify both rankings?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

## What has already been seen

A retrospective follow-up to the [minute-resolution experiment](../../updates/vintages/precision.md), using only the frozen inputs and outcomes at their original 13 December 2026 15:09:54 UTC cutoff. We have examined the published forecast scores, file effects and recovery as a function of second, including counts of active files. We do not claim a blind archive or a new forecast. This protocol precedes computation of the retrieval orders, budgets or minimum certificates in this study. Hold every forecast fixed. Do not fit a forecasting or retrieval model on these periods.

## Question

An auditor needs to determine the signs (negative, exact tie, positive) of two differences in realized mean loss. How many records must be inspected to guarantee both signs for **every** completion of the rest? A record costs one. Verification of a ranking says nothing about future performance. No independence or distribution of missing values is assumed. The two views below are separate tasks. Never use one view's answers, effects or results when choosing an order in the other.

Use both periods (2023–25 and January–September 2026), all six ordered cycle comparisons with the older cycle first, all scheduled targets, and the same backups as the precision experiment. Fix the primary decision to 30 seconds into the scheduled minute at each slot. Keep the latest NCEI copy in the original projection, requiring both the printed and modification times to be at or before the deadline. Unobserved copies stay unavailable. Use Kp absolute errors in integer thirds and flare Brier losses in squared percentage points. Negative changes favor the later forecast. We distinguish the complete change between decisions (total) from the effect of admitting cycles after the older one at the **same later deadline** (scheduled).

## Two separate inspections

1. **Conceal timing detail, given verification.** Each ambiguous file has a hidden integer second of the later timestamp in its reported minute, shared across Kp, flares and all its targets. Reveal it once. Compare Kp and flare rankings jointly, separately for total and scheduled. Use the additive effects calculated with minute timestamps only. Inspecting a timestamp cannot change how any other file is dated. Use the full timing range 0–59 inclusive as a sensitivity analysis, retaining all results. At +59 no inspection is needed. This is about a recorded proxy. The study cannot infer delivery times. Do not give IEM hypothetical seconds a realized cost.
2. **Conceal verification, given precise timing.** Hold both decisions at +30 seconds from their respective slots. For one task, recover the signs of total and scheduled together. Each query reveals one definitive GFZ target (Kp integer thirds 0–27) or one GOES event indicator (0 or 1), common to all predictions for it. Also group the eight Kp queries by UTC day in a separate analysis where retrieving one day costs one. Within a day keep the full product of the allowed ranges. Use complete calendars. Do not assign a cost to a counterfactual observed value from a different product.

The two timing pairs and three label pairs per edge and period give 60 primary cases. Report all even if both signs are already known, or one total is exactly zero. The focal timing case is total at the last comparison in 2026. The focal label case is Kp by bin at the same comparison. These are illustrations chosen to follow the prior study, not independent tests. Pairs and costs in different measurement units must not be pooled into a single item budget.

## Evidence and baselines

Before restoring hidden values, compute a view that contains only keys, permissible endpoints of each record's contribution to each difference, and the fixed terms. The two differences can share a record. At each retrieval consider all still feasible values of every other record. Require strict inequalities for a strict sign. Allow equality only when both endpoints are zero. The signs can be certified jointly exactly when both marginal signs are fixed. Endpoints for different objectives need not be simultaneously attainable.

Ignore records with zero width on both objectives in every search order, but count them in the reported denominator. Omit no scheduled comparison. Use the following deterministic orders, breaking ties by earlier key.

* Decreasing sum of the two absolute interval widths, each normalized by the initial width of its own objective. A zero initial width contributes zero. This order minimizes the sum of normalized widths at each fixed number of queries. It need not minimize the cost of certifying signs.
* Descending first width then second, and the reverse prioritization.
* Chronological.
* Uniform random permutations of the same active union, 1,024 draws per primary case, with public deterministic seeds. Report mean and central 95% of query counts as a description of randomized search, not sampling intervals for forecast skill.

For each primary pair compare the cost to fix both signs with that of inspecting objectives separately. Record first and second marginal costs under the common search, their individual hindsight minima and the exact joint minimum. The latter may use revealed values to find a shortest proof. It is an offline lower bound, never a feasible policy claim. Store actual query sets witnessing these minima and integer intervals after inspection. Include the first failure to certify at the preceding budget for each fixed order with nonzero cost. In the secondary timing sweep retain exact costs for the normalized order and the hindsight minima, with the same ordering at every second.

## Verification

Use integer arithmetic for decisions. Check each full score against the older, separately constructed seconds table. Rebuild effects by routing directly on the two numerically parsed source panels as well as from the joined archive. Enumerate small instances exhaustively, including exact ties, mixed signs, zero effects and linked objectives. Check every released witness and verify all primary minima by a different algorithm. Supply a way to submit a new retrieval priority without exposing queries' answers to the ranking function. Report effects of grouping and cases where a simple alternative does better. Neither the cost assumptions nor the exact finite-data guarantees describe whether a provider can actually retrieve missing evidence.
