# Audit paths and limits

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Start with the [quick commands](README.md). Check the hashes of `data` against [assets.json](assets.json). The [design lock](lock.json) identifies earlier branches, observation ceilings and local export inputs. [expected.json](expected.json) identifies the exact outputs for each mode. A match checks file identity and arithmetic. It cannot establish how quickly a user received a bulletin.

## What can be rebuilt?

| Level | Computed from | Deliverable |
| --- | --- | --- |
| Small reader | Five earlier numerical CSVs | A direct proof excluding ten half-gap reversals |
| Audit | Timing projections, forecasts and exact certificates | 225 budget checks, 46 magnitude bounds, three submission controls |
| Numerical replay | Same data, integer projections and resampling-unit summaries | Independent loss states and proofs, verification sensitivity, 21 block margins, the three historical interval families |
| Custodian export | Preserved prediction, verification and refit ledgers | The block sums used above |
| Historical raw refit | Exact upstream observation editions, models and acquisition code | Earlier training and issued predictions, conditional on recovering those editions |

The compact replay needs CPython 3.11 on x86-64. Install the two [hash-locked packages](requirements.txt) for numerical mode. No optimization solver, site credentials or GPU is needed to check proofs. A reference environment uses Python 3.11.14. Each run checks the input hashes again at exit. For the unmodified inputs, the SHA-256 of `receipt.json` should be `5dd5030d2442288e359888ffddf0a953714545379d0ecb986d2d5af73c603fa7` for audit and `6779b714923e4d04a8a50d2267ac2a19dc0bb9820e366746f3bcd05c88bafda9` for replay. Machine information is separate.

## Timing stress tests

`matched/comparison.csv` holds 25 overlapping panels at three relative thresholds. `all` permits eligible current and earlier files to miss. `current` freezes earlier arrivals. `zero` cancels all differences on a date hit by a miss. A zeroed contribution preserves the original divisor. It has the sign effect of deletion for a strict crossing, while positive magnitude thresholds use the fixed denominator. The suffix `lower` gives the maximum of the separate minima. A blank there means that at least one column is impossible. A blank `joint` rules out simultaneous reversal under that perturbation model. The uniform best lag minimizes the worst remaining signed ratio, with earlier lags breaking ties. Shortest calendar length and smallest file count among successful full-cap intervals are separate optimizations.

In `matched/columns.csv` each key ends in an effect code and mechanism. Codes r0, r1 and r2 mean 0, 1/2 and 1 times the original gap. The file gives each signed numerator and divisor, separate and shared costs, and a common witness rescore. `matched/uniform.csv` records every transition under uniform latency. `size/limits.csv` contains exact rational endpoints for the maximum shared size. The number of files for this example is a feasible witness size, not a minimum budget. [Size bounds](size.py) and the [alternative check](check_size.py) independently enforce upper bounds. The second timing implementation checks all 24,120 regression calculations and maximizes integer projections independently of the original price calculation.

The standard-library checker never relies on floating-point solver status. To search again use a separate environment with NumPy and SciPy. Discovery used SciPy 1.17.1 and NumPy 2.4.2. Different solvers may return different witnesses or fail the proof search. Retain a new output directory. A witness becomes valid only after the integer checks. Exact published output hashes refer to the supplied witnesses.

~~~sh
python -IB audit/matched.py data/inputs.zip my-proofs --discover
python -IBS audit/matched.py data/inputs.zip my-proofs my-tables
python -IB audit/size.py data/inputs.zip my-limits --discover
python -IBS audit/size.py data/inputs.zip my-limits my-results
~~~

To check overlap with main run `python -IBS audit/parent.py MATERIALS/companions/increment/joint/results numerical`. It compares the 25 shared reversal problems, 56 signed margins and seven earlier continuous interruption results.

## Independent block inference

`blocks.csv` has 10,428 rows. A position is keyed by task, period, comparison, part, first family and metric. See the [table definitions](../../updates/fractions/TABLES.md). Each row supplies the block width, year and zero-based block number, scheduled count, verified count n and signed sum. For spacecraft use width 0, stratum orbit and an orbit identifier. Divide each orbital loss sum by n before averaging or sampling orbits. Each orbit has the same weight. For other panels sample whole blocks within years and divide the resampled sum by the resampled count. Blocks start on 1 January. Partial and empty scheduled units remain in the roster. The two widths agree after merging adjacent 28-day blocks up to floating-point summation.

For 28 and 56 days use seeds 151231 and 151232 with the original per-year or mission stream and 10,000 paired replicates. For each column estimate the bootstrap standard deviation with one degree of freedom removed. Require at least two units with absolute contribution above 1e-11 and standard deviation above 1e-12. Use the largest absolute standardized difference per draw, rounding the separate physical and bulletin maxima to ten places before combining them. Use the sorted element at zero-based index 9,500. This retains the original higher quantile convention.

[intervals.py](intervals.py) starts from sums and counts alone. It reproduces 104, 150 and 174 nested positions at each width. The final family has 154 supported intervals and 20 inactive entries. Earlier families reuse columns. A draw is shared across multiple columns. Neither the 856 tabulated positions nor the 60,000 physical maxima are independent trials.

[check_intervals.py](check_intervals.py) uses another summation order and checks all 60,000 paired maxima against the recalculation at absolute tolerance 1e-8. It also checks canonical hashes against the earlier tables. This compares support, counts where present, estimates, standard deviations, unit-deletion extrema, multipliers and endpoints, and every physical draw maximum at the published precision. The optional individual-day deletion extrema in the second stage are outside the block calculation. The public file `reference.json` holds only digests and counts. Recreate it using `python -IB audit/check_intervals.py MATERIALS/companions/fractions/reported new.json --make-reference`.

To regenerate the block file after a full [original observation replay](../../updates/fractions/README.md), run `python -IB audit/export.py MAIN MATERIALS REGISTERED PREVIOUS NEW` with the original branches from [lock.json](lock.json). PREVIOUS must include the registered historical ledgers and full raw replay receipt. The export observes the case stream and repeats the original calculation. It checks the resulting files before acceptance. Never publish the internal ledgers. The compact replay cannot reconstruct raw forecasts, different backups or arbitrary new block definitions for the physical panels.

## Packaging

Run `python -IBS audit/package.py data rebuilt.zip` from the extracted kit. It also works as `python -IBS experiments/audit/package.py MATERIALS/companions/audit/data rebuilt.zip` from the matching main revision. The ZIP uses fixed timestamps, names and stored bytes. If a file is missing, restore it from that revision. Do not substitute another edition with the same filename.
