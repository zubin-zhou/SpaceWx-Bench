# Reproduction details for supporting studies

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

**Frozen evaluation.** [Reproduction guide](FROZEN.md) · D7 and R1 use one pre-test risk fit per lead in both windows. The annual-update comparator is a sensitivity analysis.

**Replay IDs.** R1 pairs D7 storm alerts, R2 replays D6 radio flux and R3 replays D5 flare days. The stable protocol codes are T1, T3 and T2, respectively. Use the [migration table](TASKS.md#commands-and-compatibility) for older results.

For grouped studies, [prepare the original study paths](../experiments/README.md#run-a-supporting-study) before running historical commands. The [main CLI](START-HERE.md) runs directly in the checkout.

For the paper, start with the [offline walkthrough](START-HERE.md) or [evidence by table and figure](../paper/README.md#locate-the-evidence). The studies below can use different calendars, model names and thresholds.

[Use one predictor for D7 and R1](REPLAY.md) · [Verify the observation-history study](../analysis/history/README.md) · [Primary scores, paired intervals and warning policies](../analysis/README.md)

Run **python analysis/history/check.py** from the checkout root for the history and shared-outage results. Use **python analysis/audit.py** for the reference scores, **python analysis/audit.py intervals** for the paired comparisons and **python analysis/audit.py warnings --out ../warnings** for the original warning services. The [access guide](ACCESS.md) covers the 249 provider files and two preserved JPL tables needed to prepare D1–D3.

[Rebuild the sample selection, imputation and fallback controls](../experiments/forecast-audit/README.md).

To explore the coverage and bulletin examples, open [Evidence.html](reports/Evidence.html) locally or run python experiments/comparisons/evidence.py from the checkout or python evidence.py from the extracted starter. For training from provider data see the [Dst reproduction guide](../experiments/comparisons/external/README.md). These checks use different inputs.

[External coverage and latency checks](../experiments/comparisons/external/README.md) · [Audit model and input gains](../experiments/comparisons/README.md) · [Compare warning services](reports/Explore.html) · [Rebuild the paper results](../experiments/findings/README.md) · [Use your own model](START-HERE.md)

[Run the starter](START-HERE.md) · [Notebook](../examples/walkthrough.ipynb) · [Versions and credit](RELEASE.md) · [Paper and reproduction map](../paper/README.md) · [Historical checks](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/README.md)

[Task registry](TASKS.md) · [Scores, outages and physical references](../experiments/unified/scope/README.md)

[Paper and figure guide](../paper/README.md) · [Protocol sensitivity](../experiments/unified/stability/README.md) · [Later decisions](../experiments/unified/decision/README.md)

The small example uses six R1 services. Its stored identifiers T1, T2 and T3 map to R1, R3 and R2. R3 uses training rows matched to entrants. The full study uses eleven R1 services. For the commands below use the repository root and an x64 MSVC tools shell or Linux with GCC.

~~~sh
python analysis/tools/benchmark.py study --out scores
python experiments/unified/time/run_all.py time-out
~~~

[Time blocks, omissions and fixed actions](../experiments/unified/time/README.md) · [Figures and tables](../paper/README.md#locate-the-evidence)

**Start with the [three-task evaluator](../experiments/unified/README.md).** From the full repository root use Python 3.11 and NumPy 2.2.6. Run `python analysis/tools/benchmark.py all --out examples` to compare and replay two sample submissions on KP, D5 and D6. Run `python analysis/tools/benchmark.py matrix --out core` to check the separate 48-pair development comparison with the broader D5 fit. The checkout and current comparison kit use joint KP calibration. KP demo and compare accept --per-lead for separate caps.

## Additional studies and tools

[Ranking reliability, additional services, event definitions and external tasks](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/README.md). From the full repository root run `python experiments/reliability/replay.py trial-reliability` with Python 3.11 and NumPy 2.2.6. This uses archived predictions and external pair tables. The linked instructions describe separate refits and required data versions. Use the full repository for the protocol sweep and annual decision tests.

[Same-window Top-K, Base and threshold checks](../experiments/certify/rosters/README.md) · Run `python experiments/certify/rosters/run.py shortlist-check`.

[Replay the archived gaps and compare intact Top-K](../experiments/certify/replay/README.md) with `python experiments/certify/replay/run.py archive-check`.

[Follow-up tables and all three commands](../experiments/certify/options/README.md). Run `python experiments/certify/options/reproduce.py all trial-all` in the checkout or offline comparison kit. Use Python 3.11 and NumPy 2.2.6.

[Paper evidence and 240 Kp minimum differences](../experiments/certify/shared/README.md) · [Shortlist by objective](../experiments/certify/shared/gates.csv). In the full checkout or comparison kit run `python experiments/certify/shared/verify.py`. The kit includes the model interface and the structured controls.

[Shared outages across KP, D5 and D6](../experiments/certify/README.md#reference-results) · [Results and limits](../experiments/certify/RESULTS.md). Run `python experiments/certify/verify.py` for 96 direct endpoint replays and `python experiments/certify/reproduce.py rebuilt` for the [tables](../experiments/certify/tables/overview.csv).

[Explore detection curves, false coverage and outage-aware training](../experiments/warnings/cost/README.md) on the same calendars.

[Public Kp and D5 comparison](../experiments/fair/README.md) keeps the same outages for every entry. Conditional Kp audits can change the eligible set when the protected roster changes.

[Paper](../paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Study index](../experiments/README.md) · [Checks by component](../experiments/support/examples/tests/README.md) · [Source terms](../SOURCES.md)

## Base tables and interface checks

[Table and figure map](../paper/README.md#locate-the-evidence) · [Full comparison kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip)

Use Python 3.11 with NumPy 2.2.6 from the root of the extracted comparison kit or the checkout. The commands directly verify 96 endpoints, exercise the public interface and regenerate the tables in a fresh directory.

~~~sh
python experiments/certify/verify.py
python experiments/certify/checks.py
python experiments/certify/reproduce.py rebuilt
~~~

## Additional analyses on the same files

The conditional audit below holds selected outcomes fixed. Its feasible lists differ from the public comparison.

[Get the choice kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Bench-Choice.zip) · [Add a model](../experiments/choice/README.md#add-one-service-with-a-csv)

**Conditional warning audit.** Use the full checkout or extract the choice kit. From its root use Python 3.11 and NumPy 2.2.6. The first command directly replays all examples, including the score and backup controls. The second repeats the entire two-run search with a C++17 compiler. Use new output filenames. See the [boundary guide](../experiments/boundary/README.md) to interpret [the reference output](../experiments/boundary/results.json).

~~~sh
python experiments/boundary/check.py --out events.json
python experiments/boundary/check.py --full --out scan.json
~~~

**Across models, shared interruptions and policy updates.** Rebuild [the comparison, screening and paired tables](../experiments/boundary/README.md#rebuild-the-cross-model-and-update-study). The CSV test also checks that submitting existing probabilities recovers their warning bounds. All three commands require C++17. No provider files are needed.

~~~sh
python experiments/boundary/study.py --out study
python experiments/boundary/test_joint.py
python experiments/choice/entrant.py joint --demo --compare linear --out inspect
~~~

Open inspect/index.html locally. For a compiler-free first look, see the [CSV guide](../experiments/choice/README.md#add-one-service-with-a-csv).

**Shortest check.** Run `python -IBS paper/explorer/audit.py` in this checkout, or extract the [small warning kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Bench-Warnings.zip) and run `python audit.py`. Both use the standard library. See [what is verified](../paper/explorer/README.md). The steps below also cover longer outages, model entry and the complete analysis.

Extract the whole choice kit or use this checkout. In the following commands use 64-bit Python 3.11, NumPy 2.2.6 and unused output names. The first block runs offline without training or compilation.

~~~sh
python experiments/choice/check.py
python experiments/choice/replay.py --panel fixed-year25 --lost 175 535 --out retained25
python experiments/choice/replay.py --panel fixed-year26 --lost 100 101 264 265 --out retained26
python experiments/development/ridge/witness.py
python experiments/choice/compare.py --case third-run
~~~

The two lists keep every Brier rank and every false target of the validation choice. **witness.py** checks this at each lead and for five rosters, including the two ridge controls. **compare.py** addresses a separate numerical-rule comparison with new cutoffs. To inspect the same lists visually, download [Choice.html](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/paper/Choice.html).

### Check minimality and the full search

Use a C++17 compiler on a little-endian machine. Run from the same root. The search reads fixed forecast bytes. Three workers are optional.

~~~sh
python experiments/choice/reproduce.py --small --out smoke
python experiments/choice/reproduce.py --out primary --jobs 3
python experiments/development/ridge/verify.py --out entries --jobs 3
python experiments/development/ridge/order.py --out orders --jobs 3
python experiments/development/ridge/short.py --out shortest
python experiments/development/crosswalk.py --out dates.csv
python experiments/development/matched.py --out aligned.csv
~~~

The original six-service run reproduced 56 scientific files byte-for-byte on Windows and Linux with NumPy 2.2.6. It took about 1,082 and 629 seconds respectively, excluding a fresh fit. Twelve additional outputs from the roster, direct and date checks matched across the two systems. See [results and fitting instructions](../experiments/choice/README.md#regenerate-the-study), [extra roster checks](../experiments/development/ridge/README.md) and [fit sensitivity](../experiments/choice/results/platform.csv). A refit on a different software stack can change near-tie counts. The boundary analysis is a separate follow-up on these same data. Cross-platform counts above apply to the original programs. We have no independent external replication.

## Development and task protocols

Table and appendix references below use the [technical guide](../paper/Protocols.pdf), with its own numbering. The starter and the `spacewx paper` subcommand retain the earlier paired study.

Run from a clean root with CPython 3.11. For the NumPy examples use 2.2.6. In the starter, use **python tests/check_starter.py** for the first row. The starter includes the development and outage examples. Use the full repository for the appendix scripts and supporting studies.

| Result to verify | Command | Evidence |
|---|---|---|
| First D5 score | `python experiments/support/examples/tests/check_starter.py` | [Task guide](START.md) |
| Protocol manual, Figure 1 and Table 5 | `python -m spacewx paper --out study` then `python -m spacewx replay study` | [Shared reports](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/pairs/README.md) |
| Appendix O, full checkout | `python -B experiments/checks/verify.py` | [Inputs and checks](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/checks/README.md) |
| Appendix P, full checkout | `python -B experiments/pairs/verify.py` | [All pairs](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/pairs/results/ranges.csv) |
| Training and validation | `python experiments/development/board.py --offline --out board` | [Splits](DATASETS.md) · [Scores](LEADERBOARD.md) |
| Neural comparison | `python experiments/neural/check.py` | [Models and costs](../experiments/neural/README.md) |
| Three shared reversals | `python experiments/stressnet/replay.py --period 2026 --out joint-demo` | [Seed contrasts](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/results/summary.csv) |
| Paired bounds | `python experiments/stressnet/check.py` | [Endpoint lists](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/README.md) |
| Candidate order | `python experiments/stressnet/orders/run_orders.py --out order-check` | [Menu comparison](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/orders/README.md) |

The paired study retains its original training pools. The development splits, neural fits and candidate-order comparisons are follow-up analyses on historical schedules. Use the full checkout to rebuild the auxiliary D6 history with `python experiments/development/history.py rebuilt.zip`.

## Portable workspace

The historical export uses byte offsets from a fixed edition. Download [the archived study checkout](https://github.com/zubin-zhou/SpaceWx-Bench/archive/7da7f681baba21ddf11004156d7cdbb2e50ba82b.zip) and extract it separately. Run the export below from that extracted root, not from the current branch.

For scripts that expect benchmark/, companions/, examples/, reproduce/, scoring/ and weights/ directly under the working directory, export a new folder. This works offline with CPython 3.11 and the complete checkout. It preserves the pinned inputs and the original relative paths. The lightweight starter has its own layout and is unchanged.

~~~sh
python -IBS replay.py export ../spacewx-work
cd ../spacewx-work
python -IBS replay.py
~~~

Run the supporting archive workflows below from that exported folder. The main CLI, paper checks and neural comparisons also run directly in the checkout.

## Full verification

Download the repository, keep its directory layout and run `python -IBS replay.py` with CPython 3.11. The manifest covers all distributed files except itself. Each ZIP is a self-contained numerical study or a named input. Extract studies separately into short, empty paths. Run commands from the extracted root, with a fresh output path each time. The study files and their internal checksums stay together.

## Score a forecast or reproduce the interruption and alert studies

For your own data use the [small kit](../kits/studies/Forecast-Runs.zip) and [field guide](../experiments/episodes/GUIDE.md). For the historical checks download the [standalone archive](../kits/studies/SpaceWx-Bench-Episodes.zip) and extract it. From its root or this repository run the following commands in a Python 3.11 environment.

~~~sh
python -m pip install --require-hashes -r experiments/episodes/requirements.txt
python experiments/episodes/reproduce.py replay
~~~

See the [study guide](../experiments/episodes/README.md) for the two CSV conversions, 18 checked files, stress assumptions, and additional data required to retrain the storm models. The checks include a negative finding on transferring policy selection. The simulation cannot establish actual receipt timing.

## Verify the two main examples

At the repository root, `python -IBS replay.py linked` verifies the manifest, recomputes the Kp examples from archived forecasts, checks the reported study contrasts, tests all 4,824 threshold profiles and inspects two exported decisions. The last steps check a distributed result. To obtain a new minimum directly from the input files use the full numerical procedure below.

For a smaller download, take the [standalone kit](../kits/studies/SpaceWx-Bench-Linked.zip), extract once and keep its inner ZIP intact. Its SHA-256 is `826c1c81b86913ada4d19d574c461c034cfe05add518a2b22e03f82764370659`. The same commands work from the repository root. Use a fresh CPython 3.11 environment and leave assertions enabled.

~~~sh
cd experiments/linked
python -IBS quick.py --files
python -IBS claims.py
python -m pip install --require-hashes -r requirements.txt
python -B run.py output
cd ../onsets
python -B replay.py
python -B check.py
~~~

The first two commands use the standard library. The full run uses NumPy 2.2.6. The [platform checks](../paper/platforms.json) record results from fresh Windows and Linux environments. Verify [30 numerical files](../experiments/linked/RESULT-CHECKSUMS) and the [onset intervals](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/onsets/summary/bands.csv). The D2 replay starts at aggregate statistics. [Hourly prediction and refit instructions](../experiments/linked/TRAIN.md) identify the separate provider inputs needed for each.

The [external reader example](../experiments/support/examples/kp-client/README.md), [interactive threshold audit](../experiments/thresholds/README.md) and [figure data](../analysis/tradeoffs/README.md) are in the repository outside this small kit. The [linked study](../experiments/linked/README.md) explains the two-stage participant API, changing the forecast calendar and replaying arbitrary feasible sets.

## Reproduce the supporting studies

| Study | Procedure |
|---|---|
| [Decisions](../kits/SpaceWx-Bench-Decisions.zip) | Follow the [participant and full replay commands](../experiments/decisions/README.md). The participant uses only the standard library. The full run includes D2 block contrasts and D6 dynamic programming. |
| [Alerts](../kits/studies/SpaceWx-Bench-Alerts.zip) | Follow [METHODS](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/alerts/METHODS.md) to install the locked dependencies and run the matched warning and orbit checks. |
| [Models](../kits/studies/SpaceWx-Bench-Models.zip) | Use the study environment and run experiments/models/replay.py then experiments/models/audit.py. [Weights](../experiments/support/weights) are grouped by evaluation year. |
| [Access](../kits/studies/SpaceWx-Bench-Access.zip) | Run python -IBS experiments/access/start.py for a real-data example. [Training and model adapter](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/access/README.md). |
| [Records](../kits/SpaceWx-Bench-Records.zip) and [Horizons](../kits/studies/SpaceWx-Bench-Horizons.zip) | Use the included README and check scripts for linked uses, UK electricity demand and user weights. [Scoring guide](../experiments/support/scoring/SCORING.md). |
| [Fractions](../kits/studies/SpaceWx-Bench-Fractions.zip) | Six-task input and update decomposition. D3 replay starts at the published orbit cells. Rebuilding the cells also requires restricted inputs. |

The numerical archives are immutable inputs. Use the local files listed below in place of download instructions inside them. Keep all bundled notices. See [task-specific sources and limitations](../experiments/decisions/START.md).

## Study inputs

The [calendar input](../kits/calendar-input.zip) and [ephemerides](../experiments/support/companions/horizons-vectors) supply fixed splits, scoring assets and spacecraft positions. The [calendar workflow](../experiments/support/reproduce/CALENDAR.md) explains which original observations are needed for refits. Use the [locked classifier parameters](../experiments/support/companions/refresh/models) when checking published D2 classifiers.

- [SpaceWx-Bench-Access.zip](../kits/studies/SpaceWx-Bench-Access.zip)
- [SpaceWx-Bench-Action.zip](../kits/studies/SpaceWx-Bench-Action.zip)
- [SpaceWx-Bench-Alerts.zip](../kits/studies/SpaceWx-Bench-Alerts.zip)
- [SpaceWx-Bench-Audit.zip](../kits/studies/SpaceWx-Bench-Audit.zip)
- [SpaceWx-Bench-Conditional.zip](../kits/studies/SpaceWx-Bench-Conditional.zip)
- [SpaceWx-Bench-Deadlines.zip](../kits/studies/SpaceWx-Bench-Deadlines.zip)
- [SpaceWx-Bench-Decisions.zip](../kits/SpaceWx-Bench-Decisions.zip)
- [SpaceWx-Bench-Direction.zip](../kits/studies/SpaceWx-Bench-Direction.zip)
- [SpaceWx-Bench-Fractions.zip](../kits/studies/SpaceWx-Bench-Fractions.zip)
- [SpaceWx-Bench-Horizons.zip](../kits/studies/SpaceWx-Bench-Horizons.zip)
- [SpaceWx-Bench-Increments.zip](../kits/studies/SpaceWx-Bench-Increments.zip)
- [SpaceWx-Bench-Inspection.zip](../kits/studies/SpaceWx-Bench-Inspection.zip)
- [SpaceWx-Bench-Joint.zip](../kits/studies/SpaceWx-Bench-Joint.zip)
- [SpaceWx-Bench-Lead-Audit.zip](../kits/studies/SpaceWx-Bench-Lead-Audit.zip)
- [SpaceWx-Bench-Linked.zip](../kits/studies/SpaceWx-Bench-Linked.zip)
- [SpaceWx-Bench-Models.zip](../kits/studies/SpaceWx-Bench-Models.zip)
- [SpaceWx-Bench-Paired.zip](../kits/studies/SpaceWx-Bench-Paired.zip)
- [SpaceWx-Bench-Radio.zip](../kits/studies/SpaceWx-Bench-Radio.zip)
- [SpaceWx-Bench-Records.zip](../kits/SpaceWx-Bench-Records.zip)
- [SpaceWx-Bench-Recovery.zip](../kits/studies/SpaceWx-Bench-Recovery.zip)
- [SpaceWx-Bench-Refresh.zip](../kits/studies/SpaceWx-Bench-Refresh.zip)
- [SpaceWx-Bench-Stream.zip](../kits/studies/SpaceWx-Bench-Stream.zip)
- [SpaceWx-Bench-Transfer.zip](../kits/studies/SpaceWx-Bench-Transfer.zip)
- [SpaceWx-Bench-Value.zip](../kits/studies/SpaceWx-Bench-Value.zip)

## Additional replay commands

Use the full checkout, Python 3.11 and NumPy 2.2.6. Run from the repository root with fresh destination names. These commands cover the service demos, stability and decision checks, and archive replay.

~~~sh
python experiments/certify/run.py demo KP --out trial
python experiments/certify/verify.py
python experiments/unified/stability/check_lists.py .
python experiments/unified/decision/clean.py . demo
python experiments/reliability/replay.py trial-new
python experiments/certify/checks.py
python experiments/certify/reproduce.py rebuilt
~~~
