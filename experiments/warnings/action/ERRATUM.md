# Equal counts matter

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

An executable check of LINKS.md rejected the conjecture that one group always reproduces the per-lead relaxation. This note corrects it. The original plan is retained. No cohort or model changed.

On the full panel every delayed file drops exactly one scheduled prediction per lead. An unknown coupling still requires the **same number** of drops in every lead. For each group g and each feasible count j, the largest possible sum erased over anonymous matchings equals the sum over leads of the largest j signed gains in the group, including negative entries if necessary. Sorting each column in descending order simultaneously attains this bound at every j. Globally choose counts with total at most k. The resulting marginal increments by common rank are decreasing within each group. Thus the largest positive increments over the groups, up to k of them, solve the problem. This gives an exact minimum over possible matchings in the anonymous diagnostic.

Removing the common-count constraint gives the per-lead relaxation. With one group the two optima agree only if some count maximizes every lead separately. At large k the number of strictly positive gains can differ even after allowing for ties. Two columns [1, 1] and [1, -1] give total gain 2. Shared deletion erases at most 2 whatever the matching. Separate deletion erases 3 at k=2. Report the remaining gap even when the sign boundaries agree. The earlier full-budget cancellation identity is unchanged.
