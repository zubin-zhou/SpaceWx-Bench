# D2 · What changes with the fallback?

The same strict tree skips 705 of 8,760 scheduled forecasts. Replacing the last Dst with a Ridge forecast when the tree skips a case reduces the native tree's measured advantage from 0.694 to 0.160 nT. Both comparisons use the original tree forecasts. The new fallback is trained separately on the same training rows using only hourly Dst. [Study design](protocol.md)

## Replay

Use the Python 3.11 environment and combined run directory from the calendar replay, including the extracted core kit and the 16 exact OMNI2 files. Run in the source checkout root. Pick an unused output path.

```sh
python -B experiments/coverage-robustness/d2/run.py --run .replay/calendar --out .replay/d2-robustness
```

The tested CPU stack uses NumPy 2.2.6, scikit-learn 1.7.2 and threadpoolctl 3.6.0. The script verifies the public manifest and source data, reads the original fold memberships, reconstructs all 120 tree features and checks their hashes and the training target hashes. Only the 24 Dst lags reach the standardized Ridge model. The fits for 2023, 2024 and 2025 use 73,606, 81,653 and 89,553 rows. Each training label must be ready before the fold's cutoff. No hyperparameter tuning is performed.

The forecast generator consumes chronological Dst availability hours through the issue time. Each hour in the feature stream refers to an observation bin beginning two hours earlier. The module writes `ridge.csv` before opening the test ledger. The code checks forecasts by solving centered normal equations and indexing the raw archive separately. With fitted models fixed, it perturbs the full feature suffix and the evaluation labels and event tags at nine time cuts. The forecast prefixes and coverage must stay unchanged, while controls deliberately reading the next feature or a test label must change. This is a check on the supplied model only. No test can certify the provenance of an arbitrary forecast file alone.

## Read the output

- `pairs.csv` contains the measured RMSEs and A minus B gap, with a second set of fields prefixed by `paired_` for directly shared dates. Negative favors A. A common count of zero has blank errors. The `native_strict` pair changes the fallback rule while keeping the fits fixed. `strict_ridge` and `native_ridge` compare the respective tree with an independently fitted Dst-only model.
- `changes.csv` gives the change in the native minus strict gap when both switch from persistence to Dst-only Ridge as fallback. Each draw uses the same calendar blocks on both sides of that comparison.
- `states.csv` partitions each measured policy score by direct issuance, before fallback. The four signed contributions sum to the policy **MSE** difference in nT². All scheduled targets on this D2 grid are measured.
- `ridge.csv` contains the three-column prediction submission. `receipt.json` records hashes, time checks and agreement of the two Ridge computations. The script preserves the existing scores and adds a new comparison.

For a cross-check, compare the strict tree with the Dst-only predictions using the standard scorer.

```sh
python -B reproduce/run_calendar.py compare --run .replay/calendar --task dst-grid --a .replay/calendar/dst-grid/examples/strict_tree.csv --b .replay/d2-robustness/ridge.csv --out .replay/strict-vs-ridge.json
```

## Results on this historical calendar

| A minus B | Common measured | Common gap (nT) | Policy gap (nT) and 95% interval |
| --- | ---: | ---: | ---: |
| Native minus strict, persistence fallback | 8,055 | 0 | −0.694 [−1.148, −0.271] |
| Native minus strict, Ridge fallback | 8,055 | 0 | −0.160 [−0.309, −0.036] |
| Strict minus Ridge, persistence fallback | 8,055 | −1.196 | −0.485 [−0.971, +0.047] |
| Native minus Ridge, persistence fallback | 8,760 | −1.178 | −1.178 [−1.679, −0.798] |

The paired change in the native minus strict gap is +0.533 [+0.204, +0.898] nT. Excluding the 26 targets assigned to the May 2024 episode gives +0.419 [+0.166, +0.785] nT. The native minus strict gap with Ridge fallback is then −0.098 [−0.200, −0.023] nT.

For strict tree versus Ridge the common gap has interval [−1.742, −0.756] nT. On all measured dates the common issues contribute −46.036 nT², while the Ridge-only issues contribute +23.853 nT². Those 705 cases offset about half of the strict tree's measured squared-error advantage. The point ranking survives, but the fallback interval spans zero. These are comparisons on previously studied periods with public labels. They provide no evidence of historical receipt times for the exact data versions or of generalization to unseen storms.
