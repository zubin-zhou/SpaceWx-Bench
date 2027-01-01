# Can one set of missing outcomes explain two rankings?

Run this offline example from the project root with Python and NumPy. It needs no spacecraft downloads.

```sh
python -B benchmark/joint_bounds.py examples/shared-verification/example.csv --limits 125 1000
```

The single row is **synthetic**. Model A forecasts 450 km/s. B abstains. The two fallbacks would supply 400 and 500 km/s. The missing observation is the same in both evaluations.

* With 400, B has smaller squared error when the speed is below 425.
* With 500, B has smaller squared error when it is above 475.
* No speed meets both conditions. Both models can win each comparison separately. Treating the two outcomes independently incorrectly allows `BB`. The feasible pairs are `AA`, `AB` and `BA`. The equal-weight upper bound for the smaller signed gap is −2,500 (km/s)².

## Score your own completed services

Use [the same header](example.csv). One row contains a target key, nonnegative scheduled weight, observed outcome (empty if missing), and the completed forecasts of A and B under two fixed policies. All four forecasts must be finite. Use the same units throughout. For multiple rows that verify against the same physical measurement, supply exactly the same `target_id` and outcome status and value, including consistent blanks. Weights are normalized over rows, so explicitly split the weight across rows if that is the intended estimand. Zero-weight rows are ignored in the loss. At least one positive weight is required.

`--limits LOW HIGH` bounds only missing values. Known outcomes stay fixed even outside those limits. Ranges are a stated sensitivity assumption, not a confidence interval. Use `--out result.json` to keep the output. Existing files are protected.

| JSON key | Meaning |
| --- | --- |
| `bounds` | Attainable scheduled MSE gaps for policy 1 and 2 separately, A minus B |
| `winners` | Guaranteed ordering of each comparison, or `unresolved` or `tie` |
| `tie_possible` | Whether a tie is possible for each policy individually |
| `separate` | Strict pairs allowed by reading the marginal ranges independently |
| `feasible` | Pairs jointly attainable with the same missing targets |
| `excluded` | Apparently possible pairs removed by enforcing shared outcomes |
| `margins` | Largest possible smaller signed MSE gap for each strict pair |
| `dual_weights` | A minimizing weight on the first signed gap, with the remainder on the second |

A or B means the **smaller** error wins. The first letter refers to policy 1. Ties within 10⁻⁹ squared units are separate. A unique strict pair does not exclude ties. Check `winners` before claiming a guarantee. Knowing that one pair is impossible cannot identify the winning service under each policy. The comparison conditions on fixed forecasts, availability and weights.

For actual incomplete submissions on D1–D3 use the [calendar workflow](../../reproduce/CALENDAR.md). It applies common fallbacks, constructs weights, validates time keys and reports measured scores as well. This small CSV tool assumes those steps have been performed correctly.

## Compare three or more services

A candidate can beat each rival separately but fail to beat both at once. Install SciPy in addition to NumPy. This second synthetic example needs no network access.

```sh
python -B benchmark/possible_winners.py examples/shared-verification/three-services.csv --limits 0 1
python -B reproduce/check_winners_cli.py
```

The unknown outcome x lies in [0,1]. On that row L, H and C forecast 0, 1 and 0.5. A second, equally weighted row has outcome 0. L and H both forecast 0 and C abstains. With 0.75 as fallback, C beats L only if x > 0.8125 and beats H only if x < 0.1875. It cannot finish first. With the second fallback of 0 it can win. A method with the smallest worst-case regret can still be unable to win outright.

To use your own data, start with [the example header](three-services.csv). Keep the first five columns. Add two or more distinct, named service columns. Blank forecasts invoke the same fallback for all services. Use blank outcomes for missing observations. The bounds apply only to missing outcomes. Use one physical target key consistently, including across repeated forecasts, and keep the same service forecasts for both rules.

* `contenders` can beat each rival separately. `possible` can beat all rivals at the same time. `guaranteed` win under every completion. `top_tie` can tie for first.
* `joint` tests pairs of first places across the two rules after checking each rule on its own. `feasible` is `yes`, `no` or `ambiguous`. Each positive margin must exceed 10⁻⁹ in squared units. The upper bound comes from a convex combination of rival-minus-candidate MSE gaps. The lower bound uses a single completion.
* `worst_regret` is the largest excess MSE over the best service on the same completion. `min_regret` lists minimizers. These decisions concern a fixed calendar, assumptions and comparison roster. Missing verification need not be random.

The [calendar interface](../../reproduce/CALENDAR.md#compare-two-fallbacks-or-several-entries) reads normal three-column submissions directly. The [real-data study](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/time-transfer/README.md) includes cases where even checking every two inequalities misses an incompatible combination. For k entries the generic routine checks 2k individual candidates and at most k² pairs. Use it for a declared shortlist.

## How close can a pair get?

```sh
python -B benchmark/possible_winners.py examples/shared-verification/near-first.csv --limits 0 3 --near-first
```

In [this one-row example](near-first.csv), B predicts 1. A abstains, so its predictions become 0 and 3. To win twice, A needs the same missing verification to be below 0.5 and above 2. The smallest possible larger MSE deficit for A/A is 2. At verification 1.5 the RMSE deficit is 1 for each rule.

Inspect `near_first` within each entry in `joint`. The `minimum_mse_excess` interval brackets the exact optimum to numerical precision. The `minimum_rmse_excess_bounds` interval gives a lower and an attainable upper bound on the required RMSE tolerance. Here the latter interval is approximately [0.4495,1]. This is the closest the candidates could get under favorable assignments. [How to interpret the bounds on real data](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/time-transfer/near-first.md).

## Which one could settle both rankings?

Run `python -B examples/shared-verification/one_reading.py` with NumPy. These three equally weighted **synthetic** speeds are bounded by 125 and 1,000 km/s.

| Target | A | B | Fallback 1 | Fallback 2 | Observed |
| --- | ---: | ---: | ---: | ---: | ---: |
| x | 400 | abstain | 400 | 800 | ? |
| y | 350 | 450 | unused | unused | ? |
| z | 400 | abstain | 400 | 1,000 | 200 |

With fallback 2, A already wins. On z the squared error of B exceeds A's by 600,000. Even in the worst case for A the two unknowns together can offset at most 440,000. With fallback 1 only y separates the two. Below 400 A wins and above 400 B wins, subject to the numerical tie tolerance.

Checking x removes more total uncertainty about the two numerical gaps, yet it cannot establish the winner with fallback 1. Only checking y can do that. Omit the observed row z and neither single reveal can decide both comparisons. The [derivation and tests](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/review-intervals/README.md) cover three real services per panel.
