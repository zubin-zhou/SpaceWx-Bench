# Rebuild the offline warning explorer

From the root of a matching checkout, use Python 3.11 and NumPy 2.2.6. The output filename must be unused.

~~~sh
python paper/explorer/make.py replay-local.html
~~~

Open the resulting file in a browser. All forecasts, cutoffs, target values, reference cases and the English and Chinese interface are embedded. The page works offline. Select a year and roster, then use a built-in example or enter zero-based bulletin IDs. The same missing set is applied to the two leads and every service. For each service compare score, rank, timely detections, false episodes and false hours, then inspect individual events. The fixed validation choice is Linear.

[Choice.html](../Choice.html) is the ready-to-use version. On GitHub download the file and open it locally. It replays particular lists. Minimum file counts and bounds come from the separate [exact search](../../experiments/choice/README.md) and [five-roster checks](../../experiments/development/ridge/README.md). Source attribution, archive dates and reuse terms are in the [study credits](../../experiments/choice/CREDIT.md).

## Verify uniqueness with the standard library

[Download the quick check](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Bench-Warnings.zip) for the offline page and verification script in one ZIP. Run `python audit.py` from the extracted folder. From the root of a full checkout use the following commands.

~~~sh
python -IBS paper/explorer/audit.py
python paper/explorer/audit.py --bank --out verified.json
~~~

The first command uses only Python 3.11. It reads the embedded JSON without executing page code or importing the study scorer. For each option it decodes the integer loss and alert bit, reconstructs events and compares all 34 distinct pairs occurring in a common roster. It checks twelve-hour continuity from the timestamps. It uses no saved cases or expected scores to select lists.

**Why the filter works.** An event can lose its timely warning only when every file supplying its initially timely decisions disappears. If a timely decision already used the fallback it cannot disappear. If fewer than two events could be lost, the list cannot reduce the count by two. For all remaining lists the script follows the first surviving option at each affected decision. This also counts new detections and recoveries from backups.

| Year | Files | Lists | Possible | Ordered | Equal | Merged | By lead |
|---|---|---|---|---|---|---|---|
| 2025 | 1 | 662 | 0 | 0 | 0 | 0 | 0 |
| 2025 | 2 | 218,791 | 105 | 15 | 3 | 3 | 1 |
| 2026 | 1 | 542 | 0 | 0 | 0 | 0 | 0 |
| 2026 | 2 | 146,611 | 37 | 0 | 0 | 0 | 0 |
| 2026 | 3 | 290,524 | 677 | 0 | 0 | 0 | 0 |
| 2026 | 4 | 432,293 | 3,017 | 12 | 1 | 1 | 1 |

Each row fixes an exact list length. **Possible** passes the necessary filter. **Ordered** loses at least two net detections by Linear and preserves every within-roster ordering. **Equal** adds equality of false episode count and hours. **Merged** also preserves the exact set of false targets after combining both leads. **By lead** preserves them separately. This establishes minimum length and uniqueness at that length. The [full search](../../experiments/development/ridge/README.md) bounds the maximum loss over all permitted lengths.

The second command also needs NumPy and a full checkout. It checks target truth, dates, file priority, validation choice, cutoffs, losses and alerts against the frozen forecasts for the six primary services. The additional entries use encoded fixed losses in both modes. Verify their source predictions with the entrant and ridge scripts. All checks use the same historical records.
