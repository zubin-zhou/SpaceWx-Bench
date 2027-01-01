# From a forecast to a warning

**Replay IDs.** R1 pairs D7 storm alerts, R2 replays D6 radio flux and R3 replays D5 flare days. The stable protocol codes are T1, T3 and T2, respectively. Use the [migration table](TASKS.md#commands-and-compatibility) for older results.

For a first model use the [ML kit](../examples/ml/README.md). For the scored forecast and CSV route use [the starter](START-HERE.md). To interpret an R1 result, record the learner, input set, feed, validation rule, event rule and calendar together.

## What may change during testing?

**Frozen evaluation (paper default).** Fit the upstream risk model before testing and reuse it in both test years. Use the [Frozen kit](FROZEN.md) for the main D7 and R1 results, including the R1 control without Dst (Tables 7 and 20). Steps 3–4 below describe only the annual-update comparison (Table 11).

1. D1 and D2 have four and three annual folds. Fit separately using the supplied training and validation partitions. D3 holds out the destination spacecraft in each direction. D4–D7 each have one chronological split. Keep all scheduled calls, including gaps. Scores use the registered targets with outcomes.
2. For the fixed D7 comparison, fit on 2023 and select on 2024. Freeze the entrant before the first test prediction. Do not update its parameters, cutoffs or feature transforms from 2025–26 outcomes. All entrants can use the same precomputed classifier score. An entrant trained on later labels needs a separately identified rolling comparison. The open historical scorer checks submissions, not training provenance.
3. **Annual comparison only.** The upstream score is an input. The provider-side simulation refits one classifier per lead before each issue year using complete OMNI2 histories and Kp from column 39. It uses the preceding eleven calendar years up to 5 December of the last year, with the final target starting on 4 December at 18 UTC. This controls observation time. It cannot establish the vintage of every operational feed. GFZ verification labels do not train the test-period updates.
4. **Annual comparison only.** For a 2026 update, 2,287 training target times per lead intersect the union of D7 test targets from 2025. Requiring the same lead gives 2,287 at 24 h and 2,279 at 48 h. The classifier receives none of the target outcomes it is currently predicting. A claim of fully independent test labels for the entire pipeline would be inappropriate.
5. R1 pairs 4,824 targets across 24 and 48 hours. Submit a probability for every eligible version (8,311 validation + 21,557 test = 29,868). The runner chooses the newest survivor or applies the registered reserve. It removes each lost file wherever used. Neither model nor rule learns during an outage. [CSV details](REPLAY.md).

## What makes two lost files consecutive?

Use the scheduled time in each exported files CSV. R1 and R3 use 12-hour slots, R2 uses 24-hour slots. Each window starts afresh. Within a window, a lost file starts a run if the previous file survived or the two scheduled times are not exactly one slot apart. An existing archive gap consumes no loss budget. For example, if the 12:30 UTC bulletin is absent from the archive, losing both surrounding 00:30 UTC bulletins costs two files and two runs. The gap breaks run continuity but does not erase earlier file choices needed for scoring.

The first file has no predecessor. For subsequent files the export marks a gap with `break_before=1`. To check the R1 counts in Appendix E, split the file list at those flags. Within an uninterrupted block of L files there are C(b−1,h−1) × C(L−b+1,h) ways to remove b files (b > 0) in h nonempty runs, plus one way to lose nothing. Multiply the counts across blocks and sum over allocations within the window limits.

| R1 window | Block lengths | File cap | Exactly two runs at the cap | Up to two runs within the cap, including no loss |
|---|---|---:|---:|---:|
| 2025 | 21, 310, 186, 118, 27 | 33 | 5,182,409 | 94,797,086 |
| 2026 | 212, 25, 305 | 27 | 3,128,346 | 45,189,129 |

From a full checkout with Python 3.11 and NumPy 2.2.6, run the following offline check. It prepares R1, R2 and R3, derives gap positions from the exported times and independently recomputes all four R1 counts.

~~~sh
python tests/test_bench.py BenchTest.test_replay_preparation_from_checkout BenchTest.test_run_counts_at_a_gap
~~~

## Reading the comparisons

| Question | Feed | Validation at 5% | Evidence |
|---|---|---|---|
| Does adding a history change event coverage? | Proxy (Q) | Matched | Tables 6 and 8A |
| How does the observation product matter? | Retrospective OMNI (A) | Matched | Table 6 |
| Does allowing unused slots matter? | Each feed separately | Joint ceiling | Table 21 |
| How many orders survive shared loss? | OMNI, extended services | Joint ceiling | Tables 19 and 8B, R1 in Tables 9 and 23 |

Matched uses exactly 127 of 2,559 quiet validation targets across leads with deterministic tie handling. Joint ceiling permits unused slots and uses a strict threshold. Both freeze cutoffs on validation. Neither enforces a 5% test false alarm rate. The separate 5% file cap concerns outage size. A timely hit requires at least 12 hours before onset. Report distinct storms H and quiet hours F together. Utility U48 = 48H − F is in hours.

### Service names and archived identifiers

| Paper name | Meaning | Archive |
|---|---|---|
| Bulletin | Forecast Kp and lead | B |
| Probability | Bulletin plus classifier score | S |
| History | Bulletin plus 24 hourly bins | R |
| Both | History plus classifier score | SR |

For [policies.csv](../analysis/decisions/policies.csv), prefix the arm with Q_ or A_ and select equal (matched) or legacy (joint ceiling). The proxy uses archived operational streams. OMNI is retrospective. Even Bulletin and History depend on the score if no bulletin survives.

For the OMNI ridge outage frequencies in Appendix E.2, use **Probability** (Fusion, Combined), **Bulletin** (Bulletin) and **Score only** (Measurements, Always Native, Always_cal). Score only fits score and lead and keeps that prediction even without a bulletin. It uses neither raw history nor a bulletin. These comparisons use the joint ceiling. The linked walkthrough also calls the OMNI combined ridge Fusion. In particular, Combined is not the four-input-set label Both.

The [extended comparison](../analysis/evidence/strict.csv) identifies learners and services rather than input sets. Its Patch is a different experiment from adding history to the Patch Transformer in Table 7.

| Table 19 service | Code | Description |
|---|---|---|
| Reserve | fallback | Lead-specific logistic calibration of measurement log odds, even on covered calls |
| Linear | linear | Logistic regression including forecast Kp |
| Hinge | hinge | Logistic regression with hinge features |
| Tree | tree | Boosted trees |
| MLP | mlp | Multilayer perceptron |
| Residual | residual | Residual network |
| Tabular | tab | Tabular network |
| Patch | patch | Patch encoder |
| Variable | invert | Variable encoder |
| Tabular + text | text | Tabular network with text |
| Patch + text | multi | Patch encoder with text |

Older guides call Reserve Base. [The five all-version models](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/models/train.py) train on eligible editions. Keep these IDs unchanged in machine-readable submissions.

## Reproduce the refresh control

From a full checkout, use Python 3.11 and [these dependencies](../examples/ml/requirements-scalar.txt). Set up the [verified local proxy inputs](../analysis/history/REBUILD.md) in a private folder. Use the study produced by the prepare step or the study directory of a completed proxy trial.

~~~sh
python -B analysis/freeze.py --source ../inputs --study ../study
~~~

The [control](../analysis/freeze.py) reproduces the 2025 and 2026 classifiers, then uses the pre-test 2025 fit for both test years. It keeps earlier training features, validation cutoffs, ridge penalties, calendars and calibration fixed. It checks all four matched proxy references before interpreting the results.

| Proxy ridge | Annual H / F | Frozen H / F | Changed alerts on intact calls |
|---|---|---|---|
| Bulletin | 29 / 1077 | 29 / 1080 | 1 |
| History | 30 / 894 | 30 / 897 | 1 |
| Probability | 25 / 1035 | 24 / 1095 | 37 |
| Both | 30 / 894 | 30 / 897 | 1 |

If the reserve were used on every paired test call, seven Bulletin and six History flags would change, all on quiet targets. Their bulletin predictions never use the classifier. Thus file losses cannot change the comparison between the two classifier schedules for storm hits, although they may do so for false hours and utility. This retrospective sensitivity check does not test a new calendar.
