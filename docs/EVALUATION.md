# Does your model improve forecasts and warnings?

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

**Replay IDs.** R1 pairs D7 storm alerts, R2 replays D6 radio flux and R3 replays D5 flare days. The stable protocol codes are T1, T3 and T2, respectively. Use the [migration table](TASKS.md#commands-and-compatibility) for older results.

[Score one predictor on D7 and R1](REPLAY.md) · [Verify scalar inputs](ACCESS.md)

Start in the extracted starter or the full checkout. For D4–D7 use Python 3.11 and NumPy 2.2.6. Calculations run locally without a network connection. Choose a new output directory each time.

## Score the intact archive

~~~sh
python analysis/primary/try_forecast.py --out trial
~~~

Open **trial/report/evaluation.md**. The example trains on the earlier Kp outlooks and lead only. It selects a ridge penalty and two alert cutoffs on validation, then writes predictions for both test leads. Expect 4,840 verified primary targets and 4,824 targets with both leads. The example's 24-hour Brier loss is about 0.0444162. The default ridge reference includes a measurement-derived probability and scores 0.0444327. The small positive gain describes a change in inputs. A claim about architecture requires matching the input set as well.

For the same fit with older bulletins and missing files, run **python analysis/primary/try_forecast.py --replay --out linked**. Read **linked/overview.html** and [the replay guide](REPLAY.md). The [history study](../analysis/history/README.md) uses separate measurement products and recomputes the fallback and thresholds.

The example leads the combined ridge by about 0.000024 in Brier loss. It trails the one-field logistic bulletin forecast by about 0.000493, with an interval spanning zero. Look at both comparisons before selecting a model. In this example missing outlooks use the model’s own imputation. The archived Bulletin service uses a shared fallback. These policies can produce different alerts even with the same 24-hour probabilities.

## Enter your own forecasts

~~~sh
python analysis/primary/bench.py template D7 --out test.csv
python analysis/primary/bench.py validation-template D7 --out valid.csv
~~~

Fill only the prediction column of both CSV files. Keep each ID, group and timestamp unchanged. D5 and D7 support validation files keyed by the screened split's group, issue and target. Fit on training rows only and freeze model selection and alert rules before checking test labels. Store a record of your inputs and compute budget with your results. Include the [training and pretraining declaration](RELEASE.md#training-and-pretraining-disclosure). The scorer cannot certify how a submitted prediction was made.

~~~sh
python analysis/primary/bench.py score D7 --csv test.csv --validation valid.csv --out review
~~~

For D7 you may instead specify two externally fixed probability cutoffs with `--thresholds Q24 Q48`. With a test CSV alone, the intact replay transfers the frozen Fusion cutoffs. Only a supplied validation CSV permits checking the entry's validation budget. Forecasts must exceed the cutoff. Validation fixes the largest common negative rank across leads for which the union of alarms covers at most 5% of negative targets. Ties can leave some budget unused. Submitted validation probabilities are your responsibility.

D4, D5, D6 and D7 work offline. For a forecast-only submission, use the same template and score commands with the desired task and omit the validation argument. D1–D3 require their designated provider files and prepared calendars. Use `--calendars PATH` on both commands once the relevant subdirectory is ready. See [calendar access](../analysis/README.md) and [data terms](../SOURCES.md). The **bench.py example** command generates a ridge submission for a self-comparison. A zero gap is expected when both sides are identical.

## Read the report

- **annual.csv** breaks down D7 hits, false hours and utility in the two test windows under the default event rule. Entry is your model. Measurements, Bulletin and Fusion are the three archived services. Silence never alerts. To change the value of an extra warning, multiply hits by your credit in hours and subtract false_hours. With a 48-hour credit the example earns 177 hours and then −15 hours. In 2026 Fusion beats Measurements by 111 hours but trails Silence by 36 hours. These scores use an illustrative credit per storm.
- In the event and warning CSVs, Native denotes Measurements and Combined denotes Fusion. Use **annual.csv** for the absolute values and **warnings.csv** to compare each pair.

- **evaluation.md** explains the comparison. **evaluation.json** stores values and provenance. **paired.csv** compares the entry with ridge on the same verified rows. Positive gain means the entry reduced loss. An interval containing zero leaves the direction unresolved. Nominal two-sided intervals and 80% detectable shifts refer to this pair, conditional on fitted models. Correct for multiplicity if screening several entries.
- The time resampling uses 20,000 draws of nonoverlapping 28-day blocks within each target year, keeping the final short block. The report includes 14- and 56-day checks. D3 samples whole orbits per direction, then averages directional RMSE. D6 retains all leads of a day in one block. Each draw's error is centered at the bootstrap mean. A zero-variation contrast has no estimated detectable shift.
- **binary.csv** contains Brier skill relative to training frequency, average precision (step integration), ROC-AUC, TSS, HSS and contingency counts. Use average precision for tied or constant scores. Linear interpolation of PR points can overstate performance. The probability classification cutoff is the training frequency, inclusive. The report separately compares a logistic forecast trained on the latest single bulletin value with missing values set to the training event probability. Constants in bulletin.json were fitted on valid training-cycle values only, with the screened header cycle 2 for D4 and D5 or a 24-hour lead for D7. Input values are standardized using available training rows. The unpenalized intercept and L2 slope use C=1. The BSS interval uses paired percentiles.
- D7 **warnings.csv** gives gained and lost events, lead time, false hours saved and utility relative to three frozen services. **events.csv** lists the advance warning for each storm. A zero denotes a miss. A hit requires an alert at least 12 hours before onset for an eligible positive bin. The default groups consecutive positive bins. Additional checks join positives separated by fewer than eight quiet bins and restrict matching to onset only. Events touching the required quiet boundary are omitted. False hours count each negative target once. Paired intervals resample circular 27-day blocks within each period, with events attributed to onset days. kp_reference.csv stores two alert bits per target, 1 for 24 hours and 2 for 48 hours. The reference services use the common fallback when bulletins are absent, except Native which always uses measurements. The CSV entry must supply its own prediction on every scheduled call.
- D5 additionally reports days flagged at any of the first three cycles, with trained ridge as reference. This uses the D5 development split. The separate R3 study has a different training contract. D6 reports MAE by lead. For shared file losses, use the [linked D7 and R1 replay](REPLAY.md) or the [option-level reference](../experiments/certify/README.md). A single test CSV does not encode alternative inputs.
- D2 **storms.csv** uses observed hourly episodes defined by Dst at or below −50 nT, split after gaps over 24 hours. Strong episodes reach −100 nT. Peak errors use the three-hour verification grid within each observed window. Timing includes only episodes with a distinct observed and predicted minimum and at least two points. The report separately checks all grid predictions against −100 nT and scores risk using negative Dst. These retrospective windows do not measure operational warning lead time.

[Scoring guide](../analysis/README.md) · [Data sources](../SOURCES.md) · [License](../LICENSE)
