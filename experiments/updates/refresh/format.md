# Reading the loss data

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The decision task uses a CSV. For other analyses, [arrays.json](arrays.json) describes each axis of 43 arrays, with shapes, data types and file digests. Run `python -B experiments/refresh/describe.py` to check them. NumPy opens every file with `allow_pickle=False`. For example, to check all full-year tree comparisons at 48→24 h

~~~python
import json
from pathlib import Path
import numpy as np

root = Path("experiments/refresh")
axis = json.loads((root / "arrays.json").read_bytes())["axes"]
with np.load(root / "data/panel/losses.npz", allow_pickle=False) as a:
    count = a["n"][:-1].sum()
    def score(view):
        total = a["squares"][:-1, :, axis["estimator"].index("tree"),
                              axis["view"].index(view), :].sum(axis=(0, 1))
        mean = total / count
        mean[:2] = np.sqrt(mean[:2])
        return mean
    print(count, score("h48_24D") - score("h48_24W"))
~~~

The answer in `target` order is approximately 147800 and [−.15123, .03560, .000810, −.007161]. Losses are **sums**. Divide by the matched count, then take the square root for Dst and Kp. Empty blocks store zero count and zero sum. Splitting at a boundary, comparing models or repeating a target under a different mask does not add independent measurements.

## Under data

| Directory | Data | Interpretation |
|---|---|---|
| `panel` | `clocks.json`, `seals.json`, `summary.json` | Annual cutoffs, training and issue identities, view checksums, model receipt hashes and array definitions. |
| `panel` | `cells.csv` | Loss sums for each year, lead pair, older completeness state, block, release group, learner and task. `early` means `v+4` is before 5 December of that year. `base,D,W,B` correspond to old, D added, W added and both added. |
| `panel` | `losses.npz` | `n`, `events`, `squares` and `controls` by block. `subset_*` gives annual totals for eight disjoint 72,48,24 h completeness patterns (1 means complete) plus three overlapping checks. `excluded` counts windows by the number of entry hours excluded using the latest offered Dst history. |
| `policy` | `choices.csv`, `views.json`, `policy.json` | Earlier sample sizes, fallback use, pooled and status probabilities, separate-task choices, extrema and validation regret. Yearly input digests and rule identity allow a fresh implementation to be checked. |
| `diagnostics` | `diagnostics.npz` | `sums` and `samples` for the [nested events](diagnostics.md). `E_O` is the entry fit scored against occupancy, `direct_*` is the label change holding the fit fixed and `after_*` uses the order projection. `order` counts violations and sums the changes in two scores. `hidden` counts natural and added omissions. `loss` and `D` give losses with applied W gaps and unchanged D. |
| `resilience` | `resilience.npz`, `training.csv` | Counts and loss sums under each historical mask. One row per tree training scheme and year gives the number of selected or affected histories and removed values. |
| `transfer` | `segments.npz` | Counts, losses, event counts and visibility for each wind feed, minute gate and lag. `observed` counts scalar positions, up to 96 per target. `segments.json` includes boundary losses by year. |
| `families` | `families.npz` | Losses for the paired three-learner experiment with individual predictions and means. The first three deterministic scores repeat because only the masking procedure uses a seed for those estimators. |

All blocks start at 00 UTC on 1 January plus 28 days times the block number, including short or empty boundary blocks. The time key is the target, so tested inputs predate their block in some cases. Years with 2026 data end before 1 October. January resets remove 24 targets per full annual grid. Further exclusions for short segments are listed under `transfer`. The comparisons use complete scheduled targets under the given trial definition. Missing new inputs alone never remove a scheduled target.

For transfer, `O` denotes OMNI and `M` denotes MagNet. `OI` restricts O to common positions and `MI` uses MagNet values at the same positions. Gates are ordered 45, 1, 60. The delay shifts the newer MagNet window by zero or three hours. Additional masks in `diagnostics` and `resilience` use the actual visibility first, followed by each year from 1975 to 1996. No recorded wind values accompany them.

The files retain enough statistics for the published decisions and block comparisons. They cannot recover individual measurement histories, arbitrary event thresholds, new predictors, arbitrary partitions or a different time ordering. Use [the pinned source workflow](raw.md) for those needs.
