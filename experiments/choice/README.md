# Which service still wins, and which warnings survive?

This is the Kp decision study in [SpaceWx-Bench](https://github.com/zubin-zhou/SpaceWx-Bench). Every service gets the same missing bulletin files. It must still return a probability for every scheduled decision. Work in `experiments/choice` after cloning or extracting the complete kit. Keep the parent folders for the full analysis.

## Replay one list

Use 64-bit Python 3.10+ and NumPy. Python 3.11 and NumPy 2.2.6 were tested. The following commands work offline. Start a fresh directory for each output.

```sh
python -m pip install numpy==2.2.6
python check.py
python replay.py
python replay.py --panel fixed-year26 --case unchanged --out audit
python replay.py --panel fixed-year25 --lost 153 154
python replay.py --panel fixed-year26 --seventh
python replay.py --list
```

- The default removes five files in two runs. Hinge wins narrowly over MLP in 2025, yet detects 20 of 64 events against MLP's 26 on **that same list**.
- In the second case Residual still ranks first in 2026. Its timely detections fall from 22 to 16 of 40. Inspect `audit/services.csv`, `files.csv`, `targets.csv`, `events.csv` and `run.json`. Blank event leads mean no matching alert. A negative lead means the first matching alert arrived after onset.
- File indices start at zero in each panel. `--lost` accepts an empty list or any distinct valid indices. The CLI states whether a list is within the 5% cap and two strict runs. A purely descriptive case such as `archive` can be outside those limits.
- `--seventh` adds the example entrant. In 2026 the first change then requires only three files. Use `--seventh --list` to see available cases.

The inputs, fitted services, observations and cases are public. Model selection uses historical validation. This is retrospective evaluation. Archive timestamps do not establish delivery, and a derived alert is not an official warning.

## Compare alerts with a simple bulletin rule

The [operating comparison](OPERATING.md) asks whether a fitted service improves on alerting whenever the numerical bulletin reaches Kp 5. Each lead uses that rule's false-positive count on **covered validation negatives** as an upper limit. Every method takes the same action when no bulletin survives. This is a separate, retrospective comparison. It keeps official warnings outside the analysis.

```sh
python compare.py
python compare.py --case third-run --out interruption
python compare.py --panel fixed-year26 --case fewest --terminal silent
```

The default uses the rolling fit and a common Base action. On the 2026 February–September panel, Linear and the numerical rule both detect 5 of 33 events without losses. Across the two-run family Linear retains every event the rule detects and gives 2–8 fewer false starts, with no more false hours. The second command relaxes the run limit to three. An 18-file example gives Linear fewer false starts but three extra false hours. The third command chooses the smallest paired difference in timely detections for the selected fixed service.

See [cutoffs](results/operating.json), [policy and paired bounds](results/operating.csv), [two archives](results/operating_archive.csv), [operating controls](results/challenge.csv) and [run limits](results/runs.csv). In the controls, `free` allows arbitrary positions at the same cap and `any` allows every subset. The [coverage decomposition](results/composition.csv) instead diagnoses transfer of the original 5% cutoffs.

## Select a model before evaluation

| Family | Fit the second stage | Choose and set cutoffs | Evaluate |
|---|---|---|---|
| `fixed` | 3 Jan–31 Dec 2023 | 4 Feb–31 Dec 2024 | `fixed-year25` from 3 Feb to 31 Dec 2025 and `fixed-year26` from 3 Jan to 30 Sep 2026 |
| `rolling` | 3 Jan 2023–31 Dec 2024 | 3 Feb–31 Dec 2025 | `rolling-later` from 3 Feb to 30 Sep 2026. Compare `fixed-later` on identical targets |
| `portable` | Same as rolling, bulletin age and Kp only | Same as rolling | `portable-later` and `portable-oct` from 3 to 31 Oct 2026. No native input |

Dates describe target bins in UTC. Each split retains the two leads on the same bins. The 1 February freeze after a fit or selection year is exclusive for retained versions. Fixed refers to the second stage. The underlying classifier updates annually. `fixed-year26-held` keeps the 2025 native fit. Reusing 2025 to select the rolling map leaves the fixed analysis intact. The October forecasts and choices were fixed before joining their labels. This short, changed-input check is not a prospective replication.

Use the [initial design](DESIGN.md), [later decision checks](EXTENSIONS.md), [coverage counts](bank/coverage.csv), [validation choices](results/seal.json) and [clock evidence](data/clocks.csv). The file protection and additional episode analyses below were also developed after seeing the primary results. No external registration is claimed.

## Add one service with a CSV

For **comparable public scores**, run `python entrant.py fair --predictions p.csv --out scores` after preparing predictions. Add `--against other.csv` for another local service. No compiler is needed. Open scores/index.html. The [same submission steps](../fair/README.md) work for flare days with a separate input calendar.

Use the conditional checks below when the research question requires preserving ranks. The added service can change which lists preserve them.

Work in `experiments/choice` in the full checkout or extracted kit. Use Python 3.11 and NumPy 2.2.6. Each output directory must be new. The fixed and rolling schedules are separate tasks.

**Try it without compiling.** This trains a small frequency model on the supplied training rows and replays a list. Open `sample-view/index.html` offline and switch between English and Chinese.

~~~sh
python entrant.py joint --demo --panel fixed-year25 --lost 175 535 --out sample-view
~~~

**Bring a model.** Prepare the data, write one CSV and run the scorer. Replace the example command with your own fitting and inference code. Start a Visual Studio developer terminal on Windows or provide `c++` on Linux for full searches.

~~~sh
python entrant.py prepare --out data
python entrant.py example --data data --out p.csv
python entrant.py score --predictions p.csv --joint --compare linear --out mine
~~~

Open **mine/joint/index.html**. For just the warning analysis run `python entrant.py joint --predictions p.csv --compare linear --out warnings`. For just the intact ranking use `score --nominal` instead of `score --joint --compare linear`. The default score command still produces the seven-service ranking study.

| Step | Contract |
|---|---|
| Fit | Use train.csv only. Fit separately by lead on the latest covered calls. Use native probability and bulletin Kp as the only predictors. IDs, split and times are keys. The example shrinks Kp-specific frequencies toward that lead's training prevalence with ten pseudo-observations. |
| Predict | Predict queries.csv pointwise, including all older options. Write exactly `id,p` with one finite probability in [0,1] for every ID. UTF-8, any order. Missing, unknown or repeated IDs fail. The scorer supplies Base on each exhausted chain. |
| Validate | The evaluator reads the submission once and sets lead-specific cutoffs from intact validation negatives. `validation.json` stores the digest, thresholds and intact choice before joint search. Test labels are publicly recoverable. Report fitting dates, features, tuning, seeds, compute and prior exposure. The evaluator cannot verify training provenance. |
| Inspect | View absolute detections alongside net losses. Read the [joint report guide](../boundary/README.md#read-a-joint-report). The event example for a fixed roster need not survive adding a new model. |

| Policy | Fit | Validate | Tests | Option rows |
|---|---|---|---|---:|
| fixed | 2023 | 2024 | fixed-year25, fixed-year26 | 29,868 |
| rolling | 2023–24 | 2025 | rolling-later (Feb–Sep 2026) | 20,441 |

For the update, repeat preparation and scoring with `--policy rolling` on both commands. Refit with the new train.csv. The example reads the requested data directory. The two ID spaces are distinct. Do not reuse a prediction file across policies.

~~~sh
python entrant.py prepare --policy rolling --out later
python entrant.py example --data later --out new.csv
python entrant.py joint --policy rolling --predictions new.csv --compare linear --out updated
~~~

- **Service.** By default the joint analysis measures the supplied entry, or Linear without a submission. Use `--service selected` for the lowest intact validation Brier loss among the core and submitted services. In an exact tie the first in the listed order is selected. `--service mlp` and other named services are also available.
- **Rosters.** The entry joins each protected order. Fixed uses the five paper rosters. Rolling uses the six core services plus any entry. Set `--roster core` to use only the core and any entry on either schedule. Brier ties in integer units must remain tied. The frequency example duplicates an existing control in two rosters.
- **Interruption.** The default is up to two strict runs. Set `--runs 1` for one. Use `joint --panel PANEL --lost ID ...` with your CSV to check a particular list, even if it changes rank. Do not combine manual replay and `--compare`. Command-line IDs refer to that panel's eligible calendar.
- **Paired test.** `--compare linear` tests simultaneous outcomes under one shared list for both services, including bounds on the difference in timely counts. This is a different question from comparing independently optimized lists. Use a second service distinct from the first.

## Regenerate the study

Use a C++17 compiler (g++, clang++ or MSVC `cl` in a developer prompt) and a little-endian system. Set `--cxx` if needed. The scripts never fetch observations as part of reproduction.

```sh
python src/audit_sources.py
python reproduce.py --small --out smoke
python reproduce.py --ranks --out ranks --jobs 3
python reproduce.py --out complete --jobs 3
```

`check.py` checks hashes, calendars, timestamps, selection and released examples. `audit_sources.py` reconstructs the evidence and target tables from the input kit and October records. `--small` tests the four compiled programs' build, three solvers against 96 exhaustive small problems, 48 event and protection cases, 16 calendars for the numerical reference and the CSV interface. `--ranks` stops after the validation seal and ranking tables. The complete run rebuilds the decision, warning, protection and transfer tables. Allow several minutes on a CPU. `run.json` records elapsed time and reference comparisons. Timing tables and the cross-platform fit diagnostic are outside this equality test.

For a fresh CPU fit install PyTorch, scikit-learn and threadpoolctl alongside NumPy. Run `python src/train.py new_bank` or `python reproduce.py --out refitted --refit --jobs 3`. See [environment](bank/runtime.json), [fit costs](bank/cost.csv), [search costs](results/scan_cost.csv) and [platform comparison](results/platform.csv). Exact rankings refer to the fixed forecast bytes. Small differences in refitting can change near-tie counts. The kit starts at the archived native probability. Rebuilding the upstream solar wind classifier requires provider inputs and the [parent protocols](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/REPRODUCE.md).

For an optional source audit only, `src/archive.py inputs cache new_inputs` and `src/archive.py verification cache new_labels` take separate output folders and require requests. Run each with Python. They can fetch the fixed October bulletins and annual GFZ file into a local cache. Changed provider editions fail the digest check. The numerical records and identity checks are already in the kit.

## Read the evidence

| Question | Start with | How to read it |
|---|---|---|
| Who can win? | [Validation](results/validation.csv) · [Test](results/front.csv) · [Regret](results/regret.csv) | Filter `roster=6`, `clock_rule=strict` and `score=brier`. Positive `margin` means a strict win is possible. `regret` compares to the best method on the same list. `worst` is the largest absolute loss. |
| Which list was used? | [Cases](results/lists.json) · [All service scores](results/replay.csv) | `switch` is a shortest change of winner. `unchanged` minimizes timely detections while the leader still wins. `pair` and `retained` stress the validation choice with two files and the full cap respectively. |
| Which events are vulnerable? | [Event details](results/event_detail.csv) · [Joint limits](results/event_limits.csv) · [New event definitions](results/sensitivity.csv) | `lost` counts original hits that disappear, `missed` counts all misses, `worse` includes shorter notice. `quiet24` requires 24 quiet hours between events. `peak7` restricts evaluation to episodes reaching seven, keeping Kp ≥ 5 as the prediction target. |
| How concentrated is a failure? | [File counts](results/inclusion.csv) · [Switching lists](results/concentration.csv) · [Protection sets](results/protection.csv) | `rank_k`, `warning_k` and `both_k` are the minimum numbers of files that must survive to protect first place, every original timely warning for the named service, or both. `worst_lost` uses the particular `rank_ids` shown. These hindsight covers are not online recommendations. |
| What if the policy changes? | [Dominance](results/sensitivity_dom.csv) · [Fallback](results/branch_dominance.csv) · [Seven services](results/seventh.csv) · [Constant actions](results/constant_actions.csv) | `old_better` counts lists where the original Brier leader has no more misses, false starts or false hours than the new winner, with at least one strict gain. Price-based comparisons in [trade](results/trade.csv) are illustrative. |
| What transfers? | [Budget choices](results/alarm_selection.json) · [Later performance](results/alarm_transfer.csv) · [Intervals](results/intervals.csv) | An allowance is per lead on validation negatives. Later rates can exceed it. The paired block intervals concern nominal fixed-fit differences only. |
| What differs across archives? | [Routing](results/recovery.csv) · [UTC trace](results/changed_events.csv) · [Locations](results/placements.csv) | The two sources are copies of one product. Recorded differences do not identify a real outage. |

**Units and identifiers.** Lower Brier × 1,000 is better. `gt01`, `gt10` and `gt25` count wins by more than 0.01, 0.10 and 0.25. Scores use squared errors rounded to 10⁻¹⁰. In search tables a four-integer `*_id` encodes start, length, second start, second length. In replay, event and protection tables `index` or `*_ids` list actual zero-based indices. See [the file ledger](data/clocks.csv) for timestamps. No list count is a probability.

**Warnings.** The primary cutoff allows at most 5% false-positive bins per lead on validation. An event is a complete run of positive three-hour bins. A timely alert must predict a positive bin in it at least 12 h before onset. The CLI credits either lead and merges consecutive alerted negative targets into false episodes. Three hours per such bin measures target coverage. In `services.csv` the `merged_` fields use this union. Unprefixed false counts and the illustrative `cost3` sum the lead-specific services.

**Reuse.** Retain [source credits](CREDIT.md). Project code is under the MIT license. The data providers retain their own terms.
