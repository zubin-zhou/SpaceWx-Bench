# Plug in one model without sharing code

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The scorer compares your update with the reading in the **same** daily report. The question is whether adopting your rule lowers mean absolute error over three equally weighted leads. One file can miss at 23 UTC, and is then available on subsequent days. Shared losses revert to the same older reading on a miss.

1. Run the export command in [the quick start](README.md). The 3,012 scheduled target and lead keys appear in decision order. Only the timing, report hash, latest reading, issued forecast and backup are provided. The export path does not load the verifying series.
2. Keep every column unchanged and append one column named `estimate`. Write the prediction in sfu as a nonnegative decimal with up to nine integer digits and ten fractional digits. There must be one row for every key and no extras. When `document` is empty, copy `backup` exactly as the estimate. `my_rule.py` gives a standalone example with no project imports. It uses half the current change after clipping the change to [−3,3] sfu. Use `--method reference` to tie the baseline or `--method midpoint` to reproduce the midpoint control.
3. Issue predictions without accessing subsequent rows. If you fit anything, record a cutoff for all information including training labels and preprocessing. Save the forecast file before running the scorer. Specify any auxiliary dependencies and their release clocks. The example's failure model applies only when the common fallback and the single exposed current report remain valid.
4. Run the score command. The checker refuses missing, repeated, altered and extra inputs or invalid forecasts before opening labels. `result.json` gives the two nominal MAEs and gain thresholds. `gains.csv` can be rescored with any integer budget from 0 through 985. Results are historical sensitivities. The scorer cannot establish from a forecast CSV that a participant has avoided future information.

The 21, 45 and 69 h forecasts all target a nominal 20 UTC reading. A new year can split the uses of a report across two annual models. The service score still treats those uses as linked. The full calendar includes 1,004 targets per lead, 983 usable pairs per lead, 1,006 distinct decisions and 985 exposed reports. Keep unpaired rows. They contribute zero gain.

## Interpreting the controls

* `file` permits at most k distinct late files. The entire row of gains disappears.
* `same_roster` allows at most k distinct files but can discard a subset of leads for each one. This isolates the effect of applying a single file inconsistently.
* `per_lead` lets each column choose its own roster of up to k missing uses. The union can contain more than k files.

These are different uncertainty sets. The choice depends on how forecasts are delivered. Separate delivery paths, independently retried messages or different subscriber deadlines could justify other sets. Count all allowed failures without assigning probabilities to them. Do not pool scores in incompatible units.
