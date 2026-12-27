# Does a forecast update still help if a bulletin goes missing?

Start with two historical choices. Then try a different prediction function or bring a new set of reports. The [paper](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/paper), [results](RESULTS.md), [method](METHOD.md), [training guide](TRAIN.md) and [credits](CREDIT.md) describe the experiment. The data concern already inspected dates. All receipt scenarios are hypothetical.

## Two minutes with Python

Use CPython 3.11. In the repository, work in `experiments/linked`. The [self-contained kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Bench-Linked.zip) has the same layout. Extract to a short path and work in `experiments/linked` there. The input is `../../kits/SpaceWx-Bench-Decisions.zip`. Leave this inner archive intact. The following commands use only the standard library.

~~~sh
python -IBS quick.py
python -IBS claims.py
~~~

1. Read the row with 33 in the first column. An evaluator adding one missing file at a time would predict a gain of +0.307. Removing the same 33 files everywhere they occur yields −1.131 in a worst case. A policy that demands a positive gain would decline the update.
2. In the next period find the row with 5. The separate worst cases suggest −0.044, yet every shared set leaves at least +0.250. That policy would accept.
3. Add `--files` to the first command to inspect the actual lists. These calculations read issue records and fixed model parameters, never a table of answers. They use a second optimization over local score tables. `claims.py` separately checks the published tables and paper values.

A missing file affects all its uses. A row is a scheduled prediction. It still counts after the model switches to a backup. The score here is 1,000 times the drop in squared probability error (Brier loss), averaged separately for 24 and 48 h and then equally. We predict Kp reaching 5 in one three-hour interval. The first issue panel runs from February through December 2025 and the second from January through September 2026. The examples use the printed header, a single clock scenario. Read [all clocks and budgets](results/decisions.csv) before drawing conclusions about other cases.

## Recompute the study

Use a fresh virtual environment with the listed wheel for x86-64 Windows or Linux. The wheel may be installed from a prepared wheelhouse with `--no-index --find-links DIR`. No external service, account, training data download or GPU is used by the replay.

~~~sh
python -m pip install --require-hashes -r requirements.txt
python -B run.py output
~~~

Choose an unused output directory. Leave assertions enabled. The run rebuilds the Kp and solar ledgers, issues and scores the example model, verifies small problems by enumeration, checks reversed optimizations and replays the actual file lists. It re-estimates the storm comparisons from sufficient statistics and verifies the weight files. It then checks all 30 result files against [their digests](RESULT-CHECKSUMS). The independent CPU prediction checks in [data](data/cpu.json) and [route](route/cpu.json) are receipts. Repeating those checks requires the matching hourly data. See [what can be reproduced](TRAIN.md).

To time the nonlinear decision problems separately, run `python -B speed.py output timing.json`. It warms up once and rotates the order over six measurements. It explicitly checks every decision against full optimization. Timings vary by machine. [Windows](timings/windows.json) and [Linux](timings/linux.json) report both time and incremental peak allocations.

## Substitute a Kp model

Copy [example/participant.py](example/participant.py) to `my_model.py`. Keep the two functions. Training receives only the permitted earlier rows for one lead and one clock. The example fits a single convex weight by least squares. It independently reproduces the complete-schedule frozen blend. Change the predictor or its fitting rule to create a different participant. Complete both stages in a new directory for each run.

~~~sh
python -B participant.py issue ../../kits/SpaceWx-Bench-Decisions.zip my_model.py trial
python -B participant.py grade trial SHA256_PRINTED_AT_ISSUE
~~~

The first command prints a digest on the last line. Save it separately and use its literal value in the second command. `predict(row, fitted)` returns one finite probability in [0, 1]. The `native` field is a classifier probability. Divide an available `kp_thirds` by three to obtain the bulletin value. An empty field means absent. Zero is a valid forecast. An empty-bulletin call on the same row supplies both the reference and terminal fallback. Each eligible bulletin for that target gets a separate call, newest first. Use a deterministic function without cross-call state. The interface passes no test labels or later reports. It runs trusted local Python, so it cannot enforce blindness against a participant who reads public answers.

Inspect `trial/entrant/report.csv` for all 18 complete calendars and `trial/entrant/stress.csv` for 48 equal-weight stress cases. The stress analysis includes 24 and 48 h. No bulletin covers 72 h under the task clocks. The paper's calibrated Kp comparison uses matched coefficients and is separate from this plug-in example. [Frozen weight results](results/fusion.csv) illustrate the difference.

## Bring another forecast feed

[example/forecast.json](example/forecast.json) is a constructed two-lead schedule. Supply the calendar and reports before giving the scorer [truth](example/truth.json). Use decimal strings for nonintegers.

~~~sh
python -B book.py seal example/forecast.json issued.json
python -B book.py score issued.json fb3fc0567444fdb34acd0763b605ba2781ff04ba9ad3925f50ac2bc329af3756 example/truth.json -k 2 --lost A --lost B
~~~

The gain is 3/20 with no loss, 1/10 with A alone missing, and −1/20 with A and B missing. Summing their separate damage predicts +1/20. A can be named only once even when it serves several rows. No row may rely on a missing backup. Use `--fast` for a bound or an exact decision without the extra diagnostic optimizations. Report a required strict minimum with `--threshold 0.02` in unscaled score units. The supplied mask tests a scenario. The worst-case calculation ranges over all masks up to the cap regardless of which files you supplied.

- Keep one clock scenario, quantity and scoring rule per book. Scores are Brier for a binary label or MAE for a scalar. Truth is a mapping from target UTC to value. The reference and candidate may change with the selected option.
- Name each version exactly once with its issue and earliest eligible UTC. Each distinct `(series, issue, target)` references an ordered list of options. List the required IDs jointly under `needs`. The first option with all requirements present wins. End with a no-ID fallback. The tool checks chronology, coverage, duplicate IDs, unreachable options, supplied budgets and signature.
- Positive integer weights apply to series means. All **listed** reports belong to the budget universe and must have an eligible use. Build that universe from the intended exposure before comparing services. This small interface assumes permanent loss, at most 12 IDs per decision and a single verified quantity per target. It does not check that an external report actually contains the declared prediction or was received.
- For a return rule, compile the corresponding affected uses directly as in [feeds.py](feeds.py). See [METHOD.md](METHOD.md) for the general problem, integer limits, computational cost and wide dependencies. [exhaust.py](exhaust.py) checks the hand example and invalid inputs.

## Other routes

The [six-task guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/experiments/decisions/START.md) distinguishes scoring a new submission, recomputing aggregate comparisons and rebuilding from sources. The [PyTorch path](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/experiments/ranking/access) uses local OMNI2 files. The [trajectory study](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/experiments/warnings/alerts) explains D3 and warning burdens. These routes are task-specific. The new paired tables cannot grade arbitrary D2 or D3 predictions by themselves.
