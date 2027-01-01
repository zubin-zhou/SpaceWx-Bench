# What changed the forecast score?

Run `python experiments/comparisons/check.py` from the checkout with standard Python. [Start a model](../../docs/START-HERE.md) · [Reference scores](../findings/README.md) · [Data terms](../../SOURCES.md)

| Question | Compare | Keep fixed |
|---|---|---|
| Does screening change the winner? | [D3 all and complete cases](modern.csv), [orbit weighting](pooling.csv), [other periods](transfer.csv) | Predictions, verification product and model fits |
| Does a model gain from fresher data? | [D1 and D2](windows.csv), [change in model gap](order_shift.csv) | Target, channels and training recipe |
| What does each input add? | [Seven tasks](matrix.csv), [time slices](time.csv), [history baseline](matched_fm.csv) | Eligibility, test calls and loss within each panel |
| Which Kp editions can we recover? | [Clock rules](clock.csv), [file uses](links.csv), [five input sets](kp.csv), [intervals](kp_gains.csv) | Issue and target UTC, eligible versions and verification |
| Where did the gain come from? | [Flare thresholds](flare.csv), [positive and negative days](flare_class.csv), [missing forecasts](zero_rule.csv) | Verified dates within each year |
| Did warnings improve? | [From scores to alerts](translation.csv), [backups](backup.csv), [flux histories](history_gain.csv), [choice costs](regret.csv) | Eligible routes, common file loss and event grouping |

Positive gains mean less error. The modern file reports reference minus model. In matched_fm, delta is TimesFM minus the original history regression. That reference differs from the task ridge with its own missing data handling. Matrix signs follow the windows column. The full Kp calendar has 9,664 calls, 9,656 with a D4 target and 9,648 in lead pairs. Counts of file references in links.csv differ from counts of unique files. R2 filename overlap there uses verified days only. In backup.csv, first_only means the first preference, the newest eligible edition. Flare cycles start at zero. In transfer.csv solo and psp are destination probes, 26 marks the later segment, h2 is the historical Helios 2 check. These follow-ups use known historical data.

[Test the effect of external coverage and reconstruct edition choices](external/README.md).

## Rebuild from released inputs

From an empty working directory run the following with Python 3.11 and NumPy 2.2.6. Replace CODE with the absolute path to this directory's code subfolder. Outputs go to results. These scripts use the full checkout, need no provider downloads and leave source data unchanged.

    python CODE/links.py
    python CODE/kp_join.py
    python CODE/flare_levels.py
    python CODE/ablation.py
    python CODE/protocol.py
    python CODE/community.py

The last script records local timings, with the schedule keys in memory. Timing varies. The Kp fit retains training gaps on 19 calls whose projections differ from the training view. Regressions select penalties on validation only. For the auxiliary M thresholds, the NOAA blackout field is a predictor. The label comes from edited peak classes. A missing label is never a negative.

## Optional refits

Use the [model workspace](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/models/README.md) for checked D1–D3 ledgers, private arrays and splits, and the [modern model instructions](../findings/code/README.md) for the sibling code/runs directory. Provider files and trained weights are separate. From the models workspace run CODE/factorial.py with LightGBM installed, then CODE/fit_windows.py and CODE/windows.py. The first script stores restricted and full ridge and tree predictions. Run CODE/protocol.py again to include the D4 severity breakdown. New intervals use 2,000 paired draws of 28-day blocks within target years. D3 takes a square root after averaging within-orbit mean squared errors across orbits, then averages the two seed scores. External transfer and earlier replay summaries are supplied as aggregate checks. They are outside the offline refits.
