# Warning losses by outage budget

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Compare your forecasts across KP, D5 and D6](../../certify/README.md) · [Simple bounds, joint scores and candidate lists](../../certify/RESULTS.md).

A single upstream file can affect several models, forecasts and backups. Compare them on the same calendar. The cap is a **maximum**, including zero. Each run has a strict 12-hour step (24 hours for D6). At most two runs may be missing. The public comparison allows ranks and false alarms to change. Use the [conditional audit](../../boundary/README.md) to hold them fixed.

## Explore offline

In the checkout or [extracted kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Bench-Choice.zip) run either command with Python 3.11 and NumPy 2.2.6. Choose a fresh output path. Open index.html and switch between English and Chinese. No compiler, network or accelerator is needed.

~~~sh
python experiments/cost/profiles.py KP --out storms
python experiments/cost/profiles.py D5 --out flares
~~~

Move the slider to cap missing files. The orange dot marks the minimum detections. The displayed file list attains this minimum. The last table column independently maximizes false coverage. The paired range compares two services on one list at a time, even if their separate minima use different lists. Base is called fallback in CSV files.

## Compare your forecasts

Follow [prepare and example](../../fair/README.md#submit-one-or-two-models) for the selected task. Attach one or two matching id,p probability files to profiles.py. The second is optional. The built-in comparator is Linear for KP and latest for D5. Use training data only for fitting. Predict every backup option. Never reuse D5 or rolling IDs on a different calendar. New entries leave reference scores unchanged.

~~~sh
python experiments/cost/profiles.py KP --predictions p.csv --against q.csv --out compare
python experiments/cost/profiles.py D5 --predictions daily.csv --out report
~~~

Use --rate 1, 5 (default) or 10 for the validation false-positive limit. KP also accepts --policy rolling. Specify rolling at preparation and evaluation. The paired difference is first minus second. Positive means more detections or more false coverage respectively. These models issue forecasts from pointwise inputs, with no online learning from the missing sequence.

## Rebuild the study

~~~sh
python experiments/cost/test_response.py
python experiments/cost/rebuild.py --out response
~~~

The second command trains the matched combinations on CPU. It writes probabilities for three training variants on both calendars, reproduces 21 files and checks 144 standard Kp endpoints against the previous implementation. Timing is measured afresh. For example, submit response/fixed-burst.csv via --predictions. [Study plan](PLAN.md) and [exploratory checks](EXTENSION.md) describe the scope. All test windows had already been inspected.

| Where to look | What it measures |
|---|---|
| [Curves](tables/curves.csv) · [paired gaps](tables/pairs.csv) · [file IDs](tables/calendars.json) | Every integer cap up to 5% at the main setting. Filter rate=5, runs=2 and rule=continuous-any. Other settings give the two endpoints. Hours count each negative three-hour target once. A false hour total differs from a number of alerts. |
| [Severity](tables/severity.csv) · [peak values](tables/events.csv) · [same-list replay](tables/crossplay.csv) | Low, middle and strong mean observed event peaks in [5,6), [6,7) and [7,9]. Forecasts still target Kp at least five. Each source gets its own minimizing list with the smallest file count. Replay every model on that list. Event times are followed by notice in hours. Peak values are stored in thirds. |
| [Break-even values](tables/cost.csv) · [updates](tables/update_cost.csv) | Score = hits + bonus × strong hits − cost × merged false hours / 24. A tie is the first weight at which some admissible list erases a strict all-list lead. A zero with no strict lead means superiority failed at the starting weight. Unbounded means the varied penalty cannot erase the lead. The ratios are sensitivity parameters, with no operational price assumption. |
| [Training](tables/training.csv) · [time](tables/timing.csv) · [selection](tables/selection.csv) | The control is the published Linear. Keep its normalization, two inputs, three parameters per lead, optimizer and fixed terminal predictions. Burst removes two consecutive slots in eight, Isolated one in four, Mild two in forty. Average the logistic objective over all phases. The constant terminal loss has zero derivative. Timing includes phase weights, fitting and prediction, excluding common input assembly. |
| [Event identity](tables/identity.csv) · [joint update](tables/updated.csv) · [group omissions](tables/groups.csv) | The per-event range subtracts Linear. Update subtracts the fixed policy at identical targets. Omission removes one quiet group only from scoring. No retuning. |
| [Random scenarios](tables/sample.csv) | For each stated length and exactly two runs, sample 2,000 lists uniformly with replacement. Draw one interior length split and a pair of nondecreasing counts of preceding survivors. Equal counts require a clock gap between runs. Reject runs that cross any internal calendar gap. These are simulations, not observed frequencies. |
| [D5 curves](tables/days.csv) · [first losses](tables/first.csv) · [comparison](tables/days_pairs.csv) | Count false days. Separate first loss of any intact alert from net count loss. Zero intact hits leave time-to-loss fields blank. Seven unknown days excluded. Use [2025](tables/2025.json) or [2026](tables/2026.json) file indices. |
| [D6 errors](tables/radio.csv) · [daily calendar](tables/radio_calendar.json) | Mean absolute error in sfu on 981 complete issues, three leads each. Each entry with a second model minimizes or maximizes the same-list error difference. Loss of the current report invokes 100 sfu. Loss of the prior alone turns trend into midpoint. Only in-calendar files can disappear. See [original protocol](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/experiments/warnings/pairs/DESIGN.md). |

In the paired and severity tables the endpoints can use different lists. Use each row's own witness. Reported times are UTC. Historical availability and validation cutoffs do not determine delivery to a user or the false-positive rate on a later panel. See [source terms](../../choice/CREDIT.md).
