# Where can a forecast decision change?

[Download the offline page](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/paper/Outages.html) and open the saved HTML file in a modern browser. No account, network request or installation is needed to use it. The controls show 4,344 Kp budget points and 480 solar radio flux points. Different methods evaluate the same scheduled forecasts. A shared outage uses a single set of missing versions. The page compares exact integer ratios with the entered decimal before rounding for display.

Choose **Kp · Three-way effects**. Eleven reports can be lost. A calculation that retains all interactions through triples suggests a minimum gain of 0.1363. Exact replay gives 0.0844. A user requiring more than 0.1 would make the wrong choice using triples. Expand the worst case and save the decision. Change the allowable gap to 0 to see the two tests agree. The 0.1 example is retrospective. Its role is to exhibit an interval of disagreement.

## Check using only the standard library

Use CPython 3.11 from the repository root. The check reads the page and [published numerical tables](../linked/results). It checks the score at every threshold where a decision could change and on each interval between them. The second command accepts the example here or a decision you save using the page. This checks the recorded dates against the distributed witness and recomputes the comparison. A different optimal set can also exist.

~~~sh
python -IBS experiments/thresholds/check.py
python -IBS experiments/thresholds/receipt.py experiments/thresholds/Kp.2025.wmo.chain.matched.31.json
~~~

## Rebuild or optimize again

Follow [the linked study](../linked/README.md) to install the pinned NumPy wheel. From the repository root use fresh paths. The full rebuild evaluates both service calendars, uses raw alternatives to check every Kp witness without gain quantization, and replays the solar losses on the underlying readings. The last command separately optimizes one selected case. The example uses a solar decision.

~~~sh
python -B experiments/linked/run.py output
python -B experiments/thresholds/build.py output checked.html
python -IBS experiments/thresholds/check.py checked.html
python -B experiments/thresholds/receipt.py experiments/thresholds/D6.N24.triples.never.persistence.111.json --page checked.html --replay output
~~~

The reference HTML has SHA-256 `e9af4cdcd23beb412325d2b7949734834744bed6a919cb86936091f5e80393eb`. Windows and Linux generated the same bytes. Kp direct checks differed by less than 9×10⁻¹¹ in displayed score units. A strict comparison so close to equality that rounding could change it needs direct re-evaluation. Public [source terms](../linked/CREDIT.md) and [design limits](DESIGN.md) apply. These are overlapping historical comparisons. Receipt, a probability of loss and a user-supplied cost are all unknown.

## Intervals and sharpness

For a nonnegative required gain t, pass when score > t. A score x passes exactly on [0, max(x,0)). For a shortcut and the exact minimum, the interval where their answers differ runs from the smaller positive part (included) to the larger (excluded). Empty intervals mean they agree for every nonnegative threshold. Likewise a known lower and upper bound leave only the interval between their positive parts unresolved. An upper bound is obtained from a feasible set. It need not attain the minimum.

For each ordered set of caps, raise a lower bound to the largest lower bound at that or a higher cap. Lower an upper bound to the smallest upper bound at that or a lower cap. These intervals are sharp using just the given bounds and monotonicity of the worst score. For any candidate value inside one tightened interval, clip that value to every tightened interval in turn. Both endpoints are nonincreasing so the resulting sequence is nonincreasing. It stays in all the original intervals and takes the desired value. An actual forecast dependency can impose additional restrictions. The builder checks all 1,000 systems of three integer intervals with endpoints from −1 to 2.

## What changes beyond three preset thresholds?

In the matched Kp comparison with older backups, 1,086 points vary period, clock, lead weights and integer cap through 10%. Separate minima can give a false rejection at 132 points. Summing isolated damages can give a false pass at 610. The counts fall to 104 for pairs and two for triples. For triples these are 2025 WMO-clock cases giving 24 h three times the weight of 48 h. Their intervals are approximately [0.08443, 0.13631) at eleven losses and [0.04070, 0.07460) at twelve. With a constant comparator no triples case changes the decision. Among 240 permanent-loss solar points, summing isolated losses can falsely accept at three points and falsely reject at 58. Both directions matter despite the absence of false passes on the three preset solar thresholds.

Among the 2,296 interacting points with interior budgets (positive, less than all files), uniform allocation and prefix replay settle every nonnegative threshold at 1,973 points. Cancellation and balancing bring this to 2,067. Monotonicity adds zero more. The other 229 points have a nonempty unresolved interval and use exact optimization on that interval. Counts across all thresholds and counts for three preset thresholds have different denominators. The [timing comparison](../linked/RESULTS.md) concerns the preset decisions.

## Data inside the page

The JSON element `values` holds the ordered IDs for each exposure and a panel map keyed by task, period, clock or calendar, policy, comparator and weights. Each panel gives a common denominator and a list of budget records. Positions from zero are cap, separate numerator, additive numerator, exact numerator, file indices, four pairs of lower and upper numerators, then the optional Kp pair and triple numerators. The bound pairs are uniform and balanced before propagation, then the same two after propagation. Integers are stored as strings when JavaScript could round them. Radio IDs are issue dates with a unique eligible bulletin. The Kp archive retains complete source IDs. The file makes no remote requests.
