# Bring your own comparisons

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

## Construct the accounting table

Each episode contains all possible consequences of delays to its files. Start with an agreed calendar and a pair of forecasts per column. Calculate the **sum** of loss differences over affected keys for every delivery state. Include the score of the fallback. Neither the test keys nor the divisor of a column may change across states. One column can contain eight Kp bins and another can contain one daily probability. Keep these sums in separate columns.

The smallest example is [example.json](example.json).

| Decision | With both fields on time | With this report late |
| --- | --- | --- |
| One, file a | (−3, 1) | (0, 0) |
| Two, file b | (1, −3) | (0, 0) |

The nominal totals are (−2, −2). Delaying a leaves (1, −3). Delaying b leaves (−3, 1). Delaying both produces a tie in both columns. To preserve both signs strictly under all remaining uncertainties, both files must be confirmed on time.

```sh
python -IBS enter.py example.json reverse --verify reverse.json
python -IBS enter.py example.json protect --verify protect.json
```

Use the same format for your data. `names` gives the column order. `episodes` contains unique IDs and complete `states`. Each state has a `late` list and an integer vector `loss_sums`. The empty list is the original comparison. For two files a and b provide the four lists [], [a], [b], [a,b]. A row without an uncertain report still contributes its nominal state. Give all rows a consistent unit per column. Multiply by a known power of ten before converting to integers. Never turn a small strict difference into a tie by truncating it.

An uncertain report must belong to only one episode. Aggregate all coupled uses before constructing its loss vector. The input model assumes a binary choice for each uncertain file and independent feasibility across episodes. It cannot represent a file with three possible eligibility patterns at two deadlines by copying the same file under new IDs. Such a design needs a richer feasibility model. The checker cannot detect incorrect source assumptions.

## Solve or check

The standard library suffices for separate costs and checking a certificate. Discovery additionally uses SciPy. In a fresh CPython 3.11 environment, run

```sh
python -m pip install --only-binary=:all: --require-hashes -r refit.txt
python -IB enter.py example.json protect --solve new-proof.json
python -IBS enter.py example.json protect --verify new-proof.json
python -IB challenge.py --search
```

The last command compares the optimizer and exact checker with exhaustive enumeration on 96 small mixed-sign instances. With the data bundle available, `python -B search.py inputs.zip new-proofs` discovers certificates for the 32 main problems. Run `python -B sensitivity.py inputs.zip new-checks` to repeat the four secondary searches. These paths are optional. Solutions need not have unique witnesses. The program refuses inconclusive searches, including numerically unreliable solutions. For new large instances the time and depth limits may require another solver. No floating-point solver result alone is a certificate.

## Check a lower bound

Orient each column by its initial sign so the initial margin is positive. For a reversal, the gain of an action equals the original oriented loss sum minus the remaining sum in that episode. We need total gain strictly above the original positive margin in **each** column. For protection, compute the largest adverse gain in each column under all remaining delays. The action of pinning a set of files reduces these worst cases. Its gain is the vector of reductions. The threshold is the unprotected worst total minus the original margin. Each column is allowed its own worst remaining schedule because protection must hold against every schedule.

Call the vector of strict thresholds b, the cost of an action c, its gain g, the nonnegative integer column weights w and the nonnegative price p. At cost at most k, every possible choice has weighted gain at most

```text
p k + sum over episodes of max over actions (w dot g - p c).
```

Each action set includes doing nothing. Every strict reversal needs weighted gain at least `w dot (b + 1)` in integer units. Where necessary, discard actions with no positive component and round each required gain up to the nearest reachable lattice step (the gcd of the column's remaining changes). An upper bound below this requirement rules out the budget. A proof can split on a decision and certify every child separately. A feasible witness at k+1 then proves the optimum. The independent verifier instead maximizes the weighted sum directly by sorting single-file contributions and using dynamic programming for multi-file choices. Either calculation leaves the units in separate constraints. The weights certify impossibility and carry no economic meaning.

These are applications of discrete optimization and standard surrogate bounds. See [Dokka, Letchford and Mansoor](https://doi.org/10.1016/j.orl.2022.10.003). The release-specific contribution is the mapping from clock evidence to feasible prediction states, together with replayable examples and lower bounds. The archived outcomes enter retrospective stress tests only.

## Read the policies and field checks

For all policies the action is the observation plus a fraction of the forecast change, except for T and U which scale an observed trend. In `decisions.csv`, `quarters` divides by four to give the weight and `value4` divides by four to give the forecast in sfu. The count, latest eligible feedback time and latest target date refer to the pool that supplied the weight. When the current pair is unavailable all policies return the common backup. A weight is immaterial there.

* A trains annually on released DSD, Am and Bm compare DSD with RSGA on the same dates, B uses all available RSGA outcomes at the annual cutoff. C updates the global RSGA weight daily. D groups past cases by agreement or disagreement of the forecast change with the recent observed change, using C for a zero or unsupported split.
* F and X split on the forecast direction alone and trend direction alone. T is an online trend with no forecast magnitude. U uses the same directional grouping as D to set the trend weight. Suffix r means continuous absolute-error minimization. Tables retain exact fractions for controls and round only each loss difference to ten decimal places before resampling.
* `bands.csv` gives the original family of 45 differences. `expanded.csv` retains them and adds 36 controls. Each row uses the same forecast keys as its comparator. An empty interval flags zero empirical standard deviation. All four block and alignment choices are reported separately. The resampling calculation holds the learned paths fixed.
* For a field shared across leads, sum within target before taking extremes. At the 3,542-second cap, a missing current pair contributes zero to all radio increments at that decision. Per-column minima over retained verifier fields therefore give the exact cost of protecting a reversal against every assignment. Per-column maxima give a lower bound for a favorable assignment. One explicit common assignment attains it. See `shared_witness.json`. Historical copies outside the archive remain unidentified.
