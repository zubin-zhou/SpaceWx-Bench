# Does the service still improve if a bulletin is late?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

One forecast file can serve several lead times. A delivery failure at one receiver affects **all uses at that decision**. A table of lead-specific errors loses that fact unless it preserves the mapping back to the file. This study adds executable action tests and two time periods to [SpaceWx-Bench](https://github.com/zubin-zhou/SpaceWx-Bench).

[Download the standalone study](../../../kits/studies/SpaceWx-Bench-Action.zip) and extract once. The commands below start in the folder containing `action` and `data`. Use a new output directory for each run. All computations after installation are offline.

## Start with two reports

```sh
python -IBS action/bundle.py action/demo.csv -k 1
```

Two reports give gains of (+3, −1) and (−1, +3) at two leads. Positive means lower error with the update. With at most one whole report late, the worst average gain is +0.5. If each lead can lose a different report it is −0.5. Edit a copy to put the two +3 gains in one row and the two −1 gains in the other. The per-lead scores are unchanged. Now one whole lost report really can reverse the gain. The tool also reports how many distinct reports are needed to erase the gain, including equality, and how many are needed for a strict loss. Null means no such budget.

Use this tool on your own loss differences with any number of leads. Put one file per row. `exposed=1` allows that file to miss. An empty lead is unscheduled. A zero gain is a scheduled tie and counts in the denominator. The gain must drop to zero on a miss. Multiple files per decision, multiple fallback steps or shared verification values need a richer action ledger. See the [multi-file scorer](../../ranking/audit).

## Score your own forecasts

```sh
python -IBS action/participant.py export data schedule.csv
python -IBS action/my_rule.py schedule.csv mine.csv
python -IBS action/participant.py score data mine.csv my_results -k 10
python -IBS action/bundle.py my_results/gains.csv -k 10
```

Replace the middle command with a program that appends `estimate` in solar flux units (sfu). [The interface guide](PARTICIPANT.md) explains how to avoid leakage. The three-lead example needs only CPython 3.11 and the standard library. The example rule improves by 0.2188 sfu on average, yet all three tests require 147 files for erasure. A gap in the worst loss need not change this decision.

## Recompute the study

Start a clean CPython 3.11 environment on Windows or Linux x86-64. Use the environment's Python in both commands. The installation requires the two pinned wheels or a local wheel cache.

```sh
python -m pip install --only-binary=:all: --require-hashes -r action/requirements.txt
python -IB action/run.py data replay
```

The checker fits 336 annual regressions, reconstructs the issued views, freezes forecasts and choices, then scores. It recomputes the delay curves, validation costs, archive clocks, bootstrap comparisons and witness bounds. It solves the regressions again by a different numerical method and uses independent programs to check the decisions. Compare `replay/complete.json` with `action/expected.json`. Environment and floating point residuals belong in `environment.json`. They are excluded from the result hash. No GPU, model checkpoint, optimizer, access token or external service is needed.

## Where to look

| Question | Path below `replay/results` |
|---|---|
| How many whole reports can be late? | `gains.csv` and `curves.csv`. Start with recent, H-to-H_plus, all. |
| Could a lead-specific summary answer this? | `links.csv` and `month.csv`. Try k=200 on the 981 complete recent files. |
| Does the finding transfer to earlier years? | `gains.csv` for earlier, year and omit_year. Check `leave-block.csv`, `gains-56.csv` and `within-gains-56.csv`. |
| When does a different validation sample affect future choices? | `d2-periods.csv` and `d2-years.csv`. The chosen rules and histories are in `../choices`. |
| Does the choice of archive matter? | `matched.csv`, `confirmation.csv`, `channel-ranges.csv`, `third.csv`, `clock-impact.csv`. |
| Can one failure pattern explain ten reversals? | `all-ten.csv`. This is a different question from retaining a positive mean gain. |

See [findings and definitions](RESULTS.md), [inputs and credits](SOURCES.md), [historical replay details](METHODS.md), [design](DESIGN.md), [clock rules](CLOCKS.md), [budget controls](CONTROLS.md), [third archive](THIRD.md), [information diagnostic](LINKS.md) and [its correction](ERRATUM.md). These are retrospective studies of the released panels. The links support bounded claims about possible histories. They do not recover actual user receipt times or certify performance in an unseen era.
