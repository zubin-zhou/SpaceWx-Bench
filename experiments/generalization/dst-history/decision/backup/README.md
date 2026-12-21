# Does the choice of backup matter more than the validation rule?

On 26,296 test issues in 1976–84 the full-service rule appears to gain 2.182 nT over choosing on common dates. Simply changing the tree's backup reduces this difference to 0.005 nT, with a 95% interval spanning zero. In both later periods, the selectors agree in every quarter under the native backup. These are the same historical issues throughout.

!The early Dst gap shrinks to almost zero when native tree routing replaces persistence. A fixed native tree has the lowest early error.

**Common** minimizes past MSE when the strict tree issued alongside Dst-only Ridge. **Service** includes the other validation dates using a declared backup. We deploy both decisions on the entire next quarter under the **same** backup. This is an analysis of the decision rule, conditional on an available backup. The original data are retrospective and do not establish delivery times.

## Changing the backup without changing the fit

We used four plans on all 92 quarters. The [design](design.md) followed the known persistence, Ridge and simulated delivery results. The early native forecasts and these selections were computed afterwards.

* **P** repeats the last allowed Dst value. We reproduce the [original results](../README.md).
* **R** uses Dst-only Ridge. When the tree abstains both candidates then serve identical forecasts. The full validation MSE gap equals the paired gap times the paired fraction, with identical choices in all 92 quarters.
* **N** routes incomplete inputs through the same trained tree. It gives the predictions of an always-issued native tree. We retain the strict mask to define Common. Both selectors still agree on what the tree predicts whenever it issues directly. Training used only complete histories.
* **V** chooses the backup with the lowest MSE on tree abstentions in the validation window. Both selection rules use that choice in the next quarter. V selects N in 30/36, 32/48 and 8/8 quarters. In the early period the remaining six use R. No plan changes validation dates, history cutoffs or primary models.

## What changed?

| Test | Backup | Choices differed | Service wins | Common | Service | Always tree | Always Ridge |
|---|---|---:|---:|---:|---:|---:|---:|
| 1976–84 | P | 27/36 | 26 | 23.583 | 21.401 | 24.035 | 21.401 |
| | N | 6/36 | 5 | 21.015 | 21.010 | 20.915 | 21.401 |
| | V | 4/36 | 4 | 21.044 | 20.999 | 20.955 | 21.401 |
| 1998–2009 | P | 17/48 | 5 | 19.428 | 19.389 | 19.440 | 19.654 |
| | N | 0/48 | 0 | 18.869 | 18.869 | 18.857 | 19.654 |
| | V | 0/48 | 0 | 18.912 | 18.912 | 18.900 | 19.654 |
| 2024–25 | P | 2/8 | 0 | 24.079 | 24.374 | 24.079 | 24.585 |
| | N | 0/8 | 0 | 23.329 | 23.329 | 23.329 | 24.585 |
| | V | 0/8 | 0 | 23.329 | 23.329 | 23.329 | 24.585 |

RMSE in nT pools test issues before taking roots. The tree column uses the backup indicated in each row. Wins count quarters with lower Service error. All 12 results including the Ridge identity are in summary.csv.

* **Primary sensitivity.** With N in 1976–84, Service minus Common is −0.005 nT [−0.102, +0.108]. Changing from P to N shifts that contrast by +2.176 nT [+1.350, +3.008]. Annual resampling uses paired whole years and fixed selections. With circular two-year blocks the shift interval is [+1.263, +3.170].
* **Counts and magnitude.** With N, Service wins five of six changed quarters but loses by 1.27 nT in 1978 Q3. With P in 1998–2009 it wins only five of 17 and still has a slightly lower pooled RMSE. These results reflect both frequency and size of errors.
* **Simple alternatives.** With V the early difference is −0.046 nT [−0.111, 0]. Always using the tree with N gives the lowest point error among the fixed choices in each period. A fixed choice identified in hindsight does not guarantee superiority elsewhere. Check the actual backup before inferring the value of changing a validation rule.

## Reproduce

In the [locked CPU environment](../../../../support/reproduce/VERIFY.md), after the main replay, run from the repository root. The table checker with `--follow-ups` runs these same two commands.

```sh
python -B experiments/dst-history/decision/backup/run.py all --run .replay/audit --out .replay/backup
python -B experiments/dst-history/decision/backup/check.py --run .replay/audit --out .replay/backup
```

The first command also supports separate `predict`, `choose` and `score` stages in that order using the same output folder. If the original data or references were cached separately, add `--inputs PATH` or `--expected PATH` to both commands. No new downloads are required. The checker reads fixed-width OMNI2 records, reconstructs early trees and verifies the later predictions, decisions and pooled summaries. The two implementations share the original model specification and software libraries. The full public results include the early native forecasts, choices, test aggregates and platform checks. Observations and persistence values stay local.

To regenerate the figure separately, install NumPy and Matplotlib and run `python -B experiments/dst-history/decision/backup/plot.py --results .replay/backup --out .replay/figures`. Only `summary.csv` and `quarterly.csv` are needed.
