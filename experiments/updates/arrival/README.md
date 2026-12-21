# What remains of an update when different files can arrive late?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Study design](protocol.md) · [Additional controls](controls.md) · [Tables](../../support/companions/arrival) · [Archive sources](../../../docs/UPDATE-SOURCES.md) · [Radio sources](../../generalization/radio/sources.md)

Run from the main repository with Python 3.11 and NumPy 2.2.6. Use the original LF files. Each output must be new. The commands need no network or model weights.

~~~sh
python -IBS experiments/arrival/flow.py menus
python -IB experiments/arrival/bounds.py menus estimates
python -IB experiments/arrival/audit.py menus estimates audit.json
python -IB experiments/arrival/family.py menus estimates/summary.csv family.csv
python -IB experiments/arrival/controls.py predict menus/menu.jsonl forecasts.json
python -IB experiments/arrival/controls.py score forecasts.json c72098165d4b818b8b0a74eb1af82611ef26a02b5bf6873df3c72640a1638e3e estimates/summary.csv alternatives
python -IB experiments/arrival/check_controls.py forecasts.json alternatives verified.json
~~~

## Which changes can the missing clock explain?

At a fixed deadline we compare using a bulletin to denying it to a service with the same fallback. For radio we also compare the midpoint forecast to the observation printed in the same file. If a report misses the decision both services take the same action. The contrast on that day is zero. Publication timestamps are proxies. A file that is delayed keeps its contents. This exercise cannot reconstruct lost reports, identify undocumented vintages or assign likelihood to a pattern of delays.

The menu is frozen before scoring. At budget b seconds, an eligible file with slack s can be made late exactly when s < b. Enumerate every subset of these files within the day. Keep one choice for all eight Kp bins. Sum daily extrema because a file cannot be ambiguous at two different daily deadlines separated by 24 h for b ≤ 3 h. For a common delay, evaluate the aggregate at 0 and all s+1 up to b. Count the smallest number of delayed files by retaining the greatest adverse move at each attainable cost after each successive date. All comparisons use integer losses until the final division. Each endpoint is marginal. An adversarial choice can depend on archived outcomes when calculating a bound. A forecast never receives these choices as predictors.

- In `summary.csv`, `missing` counts days with no valid new pair or slot. `issued` counts those eligible at zero extra delay, including values identical to the comparator. `changed` counts changed predictions, including individual Kp bins. Divide `numerator` by `scale` and `cells` for the scheduled loss change. A blank threshold indicates that the cap was insufficient. An initial tie uses the first attainable nonzero sign.
- In `curve.csv` and `grid.csv`, divide loss columns by `denominator`. `fixed` applies exactly that delay to all files. The common and file bounds permit delays **up to** that time. Relaxing each Kp bin separately gives outer bounds. Do not equate `ambiguous` with changed outcomes.
- `family.csv` checks both periods together over the 14 comparisons for each. It uses shared calendar block draws and a centered maximum standardized error, separately at 28 and 56 days. We added this after seeing the pointwise results. The 2026 prefix has only ten 28-day blocks or five 56-day blocks. Bands are descriptive.
- The additional [radio forecasts](controls.md) check a narrower question. The family has 54 contrasts at each block length. Withheld dates contribute zero to loss **differences**. Absolute MAEs are for issued pairs only. Different delay curves would be needed for controls with historical inputs.

The independent route implementation checks the fixed estimates, 896 curve positions, 4,550 small schedules and the earlier eight matched contrasts. The controls check reconstructs predictions from the original dated tables and verifies the 135 paired scores and 432 interval endpoints. This is an author-run audit. All analyses reuse historical data. Retain the provider credits and the limitations on date and availability evidence.
