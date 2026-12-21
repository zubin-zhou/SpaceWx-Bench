# From a forecast to a warning

For a first model use the [ML kit](../ml/README.md). For the scored forecast and CSV route use [the starter](../START-HERE.md). To interpret an R1 result, record the learner, input set, feed, validation rule, event rule and calendar together.

## What may change during testing?

1. D1 and D2 have four and three annual folds. Fit separately using the supplied training and validation partitions. D3 holds out the destination spacecraft in each direction. D4–D7 each have one chronological split. Keep all scheduled calls, including gaps. Scores use the registered targets with outcomes.
2. For the fixed D7 comparison, fit on 2023 and select on 2024. Freeze the entrant before the first test prediction. Do not update its parameters, cutoffs or feature transforms from 2025–26 outcomes. All entrants can use the same precomputed classifier score. An entrant trained on later labels needs a separately identified rolling comparison. The open historical scorer checks submissions, not training provenance.
3. The upstream score is an input. The provider-side simulation refits one classifier per lead before each issue year using complete OMNI2 histories and Kp from column 39. It uses the preceding eleven calendar years up to 5 December of the last year, with the final target starting on 4 December at 18 UTC. This controls observation time. It cannot establish the vintage of every operational feed. GFZ verification labels do not train the test-period updates.
4. For a 2026 update, 2,287 training target times per lead intersect the union of D7 test targets from 2025. Requiring the same lead gives 2,287 at 24 h and 2,279 at 48 h. The classifier receives none of the target outcomes it is currently predicting. A claim of fully independent test labels for the entire pipeline would be inappropriate.
5. R1 pairs 4,824 targets across 24 and 48 hours. Submit a probability for every eligible version (8,311 validation + 21,557 test = 29,868). The runner chooses the newest survivor or applies the registered reserve. It removes each lost file wherever used. Neither model nor rule learns during an outage. [CSV details](REPLAY.md).

## Reading the comparisons

| Question | Feed | Validation at 5% | Evidence |
|---|---|---|---|
| Does adding a history change event coverage? | Proxy (Q) | Matched | Table 5, Table 7A |
| How does the observation product matter? | Retrospective OMNI (A) | Matched | Table 5 |
| Does allowing unused slots matter? | Each feed separately | Joint ceiling | Table 20, last four rows |
| How many orders survive shared loss? | OMNI, extended services | Joint ceiling | Table 19, Table 7B, R1 in Tables 21–22 |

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

The [extended comparison](../analysis/evidence/strict.csv) identifies learners and services rather than input sets. Its Patch is a different experiment from adding history to the Patch Transformer in Table 6.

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

Older guides call Reserve Base. [The five all-version models](../experiments/ranking/reliability/models/train.py) train on eligible editions. Keep these IDs unchanged in machine-readable submissions.

## Reproduce the refresh control

From a full checkout, use Python 3.11 and [these dependencies](../ml/requirements-scalar.txt). Set up the [verified local proxy inputs](../analysis/history/REBUILD.md) in a private folder. Use the study produced by the prepare step or the study directory of a completed proxy trial.

~~~sh
python -B analysis/freeze.py --source ../inputs --study ../study
~~~

The [control](../analysis/freeze.py) reproduces the 2025 and 2026 classifiers, then uses the pre-test 2025 fit for both test years. It keeps earlier training features, validation cutoffs, ridge penalties, calendars and calibration fixed. It checks all four matched proxy references before interpreting the results.

| Proxy ridge | Annual H / F | Frozen H / F | Changed alerts on intact calls |
|---|---|---|---|
| Bulletin | 29 / 1089 | 29 / 1089 | 0 |
| History | 38 / 1077 | 38 / 1077 | 0 |
| Probability | 24 / 984 | 23 / 1008 | 36 |
| Both | 30 / 936 | 29 / 945 | 15 |

If the reserve were used on every paired test call, three Bulletin and four History flags would change, all on quiet targets. Their bulletin predictions never use the classifier. Thus file losses cannot change the comparison between the two classifier schedules for storm hits, although they may do so for false hours and utility. This retrospective sensitivity check does not test a new calendar.
