# How many reveals would refute a wrong ordering?

**Post hoc.** We designed this check after finding that no single reveal could exclude any of 30 earlier two-service errors. We ask how many of the already concealed measurements would have to be restored **within each window** to exclude that particular pair of strict winners. We do not require that the correct pair be unique. The calculation uses the withheld values in hindsight. It is not an achievable policy for a curator who has no access to them.

## Minimum for a single window

Orient each of the two policy gaps so a positive value supports the erroneous ordering. Write `F` for this two-vector on all revealed measurements. For each concealed target `i` let `lᵢ` and `uᵢ` be the changes to the vector if its actual speed is replaced by 125 and 1000 km/s. With squared loss, every admissible change is on the segment joining those endpoints. It includes zero.

For a fixed set `D` of restored targets, the largest attainable smaller directed gap is the minimum over `z` in [0,1] of

```text
m(z,D) = q · F + sum over i outside D of rᵢ(z)
q = (z, 1−z)                 rᵢ(z) = max(q · lᵢ, q · uᵢ)
```

This follows by exchanging the minimum over a two-coordinate simplex and the maximum over the product of segments, using bilinearity and compact convex domains. A value at or below 10⁻⁹ excludes the strict pair. For any fixed subset the function is linear between endpoints and the knots where the two arguments of some maximum agree. At least one minimizer is on this finite list, which is the same candidate list for every subset.

At each knot remove nonnegative `rᵢ` values in descending order until the threshold is reached. The smallest prefix over all knots is the hindsight minimum. For tests of each rule separately restrict to `z` in {0,1}. For a prescribed order keep the order and find the first successful prefix. We extend the three forecast-only priorities beyond one hour solely for this diagnostic. Reporting the stopping point still uses hindsight.

## Checks and limits

[minimum.py](minimum.py) also solves a mixed-integer problem without enumerating knots. Minimize the number of binary restore indicators `xᵢ`, with one continuous `z` and nonnegative residuals `dᵢ`. For each endpoint `a` of target i require `dᵢ ≥ q · a − Mᵢ xᵢ`, where `Mᵢ` is the maximum of zero and all four endpoint coordinates. Require `q · F + sum dᵢ ≤ 10⁻⁹`. The program checks the chosen subsets in the original outcome space, tests 5,100 subsets on small synthetic problems, and compares every two-hour combination with a direct linear program.

* There are 27 overlapping R versus S errors on one partial 2026 Solar Orbiter orbit. Two hours suffice in each. **The same pair of hours works for all 27**. It is the only solution of size two in 25 windows. The other two windows each allow one additional pair.
* The three S versus M errors on that arc need 14, 14 and 17 of their 26 hidden hours even in hindsight. Using shared outcomes never reduces the minimum count relative to checking each rule separately in these examples.
* Across all 30 windows the median minimum is two. Revealing in decreasing summed width order takes a median of nine hours. The 400-only order takes five. No forecast-only order tested matches the hindsight minimum on any window. These descriptive results depend on the observed values, fallback choices, assumed speed range and window design.

In `minimum.csv`, `concealed` gives the mask size, `hindsight` the joint minimum, `separate` the marginal minimum, and `width`, `constant`, `last` the required prefix lengths. The `at_most_K` columns count windows. `pair_tests` counts two-hour subsets with repeats across windows (7,653 total). `allows_two` counts eligible windows with a solution of size two, `distinct_pairs` the union of all solutions, `common_to_eligible` their intersection and `unique_solution` the number of windows with a single solution of that size. These fields are shared across methods. Times and individual solutions stay local.
