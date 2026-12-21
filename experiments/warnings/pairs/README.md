# Comparing models on one shared list of missing reports

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Quick start](../../../docs/START.md) · [Paired notebook](../../support/examples/notebooks/Paired.ipynb) · [Task protocols](../../../paper/Protocols.pdf) · [Study design](DESIGN.md) · [Source terms](../../../SOURCES.md)

## Reproduce Figure 1 and Table 5

Numbering follows the [technical guide](../../../paper/Protocols.pdf). For the current full-roster paper see the [choice study](../../choice/README.md).

At the extracted starter root with CPython 3.11 and NumPy 2.2.6 run

~~~sh
python -m spacewx paper --out study
python -m spacewx replay study
python -m spacewx compare KP --year 2026 --first joint --second tuned --segments free --out second
python -m spacewx compare D6 --first trend --second midpoint --segments 2 --out radio
~~~

Read summary.csv, report.json and both traces. The model switches to its next eligible input each time the list removes a version. The first model wins when loss(second) minus loss(first) is positive. At up to 33 missing Kp bulletins in 2025 the lowest joint advantage over a fitted mixture is +0.197 in two runs and −0.330 without a run limit. The same two numbers against the matched calibration are −0.232 and −1.131. The competing rule matters. These are conditional historical scores.

## Rebuild Appendix P

Use the complete distribution from its root. Disable optimized mode so assertions run. One CPU thread is sufficient. No accelerator or network is needed. File names after build_inputs.py must be fresh.

~~~sh
python -B experiments/pairs/verify.py
python -B experiments/pairs/verify.py --time
python -B experiments/pairs/build_inputs.py rebuilt-kp
python -B -m spacewx.paired.test
~~~

The first command checks 3,120 small settings by enumeration, checks raw option predictions to 1e−12 and the uncompressed calendar digests, solves both endpoint problems, compares all model submissions on the resulting primary lists at 5%, recalculates bands and rebuilds all warning counts. The optional second command repeats the search comparison. Timings are machine-specific. The third extracts the pinned decision archive, reconstructs the three Kp views, matches the training and test data hashes in [pins.json](../../../spacewx/paired/data/pins.json), and checks the separate verification view. Local forecast hashes can vary across math libraries. All mask payloads and endpoint integers must agree. Windows and Linux internally agreed on the lists, with maximum difference 1.11e−16 across 652,960 Kp option outputs.

To obtain new result directories use run.py NEW, ranking.py NEW RANK, benchmarks.py SPEED, alerts.py ALERTS and subsets.py ALERTS, each in this folder. Keep local changes separate from the checksummed files. The numerical study has its own reconstruction path. The CLI is a smaller model entry point.

## Tables and masks

| File | Interpretation |
|---|---|
| [scores](results/scores.csv), [fits](results/fits.csv), [nominal](results/nominal.csv) | Full-supply losses by lead, training counts and weights, simultaneous block bands for the five primary comparisons. |
| [ranges](results/ranges.csv) | Filter mode=primary for 594 rows. Each clock and period contributes ten Kp pairs at three caps and three run limits. Six D6 pairs add 54 rows. The other 184 rows change fallback, continuity, recovery or retained targets. |
| [masks](results/masks.zip) | For an endpoint key k, read masks[k] as [panel, indices]. Select those zero-based rows from rosters[panel]. Each entry is a version and UTC slot. Key reuse denotes an identical loss list, including the empty set. |
| [first losses](results/crossing.csv), [first runs](results/run_threshold.csv) | The former orients by the nominal leader, scans integer file caps to 10%, and leaves unobserved crossings blank. The latter scans run limits for strict reversals at the 5% file cap. |
| [all models](results/all_models.csv), [regret](results/regret.csv), [random](results/random.csv) | Re-evaluate every rule under every primary endpoint list at 5%. Rank by gain over full calibration or persistence. Worst regret is the largest loss relative to any rival under the same reports. Exploratory uniform draws are synthetic. |
| [strong activity](results/strong.csv) | One omission per cluster, retaining the complete list of eligible versions. See ranges for endpoints and witness keys. |
| [search results](results/comparison.csv), [profile](results/profile.csv) | Joint versus matched under the earlier 270 settings. Link key to the [earlier screens](../../ranking/checks/results/greedy.csv). Speed considers all 15 settings per panel, three timed repeats, separate allocation traces. Warm cached inputs and fits. Exclude independent final replay and disk output. |
| [alerts](results/alerts.csv), [contrasts](results/contrasts.csv), [subsets](results/subsets.csv) | Onsets and false origins use different denominators. Contrast ML is L minus M in 18-hour detection. Score gains are reductions in Brier loss times 1,000. Each series uses its own stated comparison family. |

The separate column minimizes each lead on its own list. Isolated ignores interaction terms and isolated_replayed evaluates its proposal with all dependencies. First_floor and second_floor optimize against the same baseline on potentially different masks. Their difference is not a lower bound on the direct comparison. Values are shown in Brier units times 1,000 for Kp and sfu for radio. Divide endpoint integers by den. Inputs are issued before verification. File losses are permanent unless indicated. The previous state is suppressed when a lost D6 release would otherwise enter a later trend. A loss of the current report produces a common emergency value of 100 sfu.

## Data boundaries

The Kp starter is a derived view of [the decision inputs](../../../kits/SpaceWx-Bench-Decisions.zip) and the [eligible report rules](../../linked/feeds.py). D6 uses the starter's versioned radio data. The six compressed prediction files are little-endian float64 in issued row order, then sorted model key, then option order including the terminal output. Each begins with a 32-byte SHA-256 of roster, slots and features. Training targets for these Kp fits precede January 2025. The January embargo and each original issue cutoff still apply. No observation collection after the project cutoff.

The Dst reconstruction uses [calendar totals](agg/blocks.csv), [paired hits](agg/paired.csv) and [calibration checks](agg/cuts.csv). M supplies the training mean with position flags, L restores the last visible reading and H supplies the day. P is the smoothed empirical rate. Quiet origins require 24 visible values above −50 nT. Thresholds are recomputed for that population from the prior calendar year. Rebuilding the aggregates themselves requires authorized original data, the exact earlier prediction bundles and [the Dst procedure](../../ranking/checks/README.md). Use the original numerical environment, place storm.py and lock.py from ../checks/mask on the import path, and run quiet.py CACHE M_FITS L_FITS H_FITS RECEIPTS_JSON NEW_FOLDER. The bundle and prediction hashes must match [the recorded fits](../../ranking/checks/mask/data/receipts.json). Never redistribute original restricted measurements or local per-origin forecasts.

The analysis is retrospective. Neither the block intervals nor exact bounds estimate field availability. No independent user trial was conducted. Keep the [source credits](../../episodes/CREDIT.md) and [radio attribution](../../records/solar/SOURCES.md).
