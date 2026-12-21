# How much of a forecast update should count?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This retrospective extension of SpaceWx-Bench asks what changes when a user can accept part of a revision. All actions in a pair refer to the same target at the same deadline. Earlier forecasts and protocols remain fixed. The four tasks isolate different difficulties in interpreting an update.

| Task | What the comparison isolates | What the evidence limits |
|---|---|---|
| D1, Wind magnetic magnitude | How replacing a missing forecast differs from revising an existing one | A stronger backup removes most of the measured benefit on newly covered dates. |
| D3, radial solar wind speed | A newer measurement versus a different prediction map | Even a positive observed gain can lose its sign under plausible missing outcomes. |
| D4, planetary Kp | Level, hourly pattern and warning counts | A lower average error can coincide with fewer storm-day hits and fewer false alarms. |
| D5, daily X-class event | How forecast sharing and uncertain labels affect the utility of a probability revision | A guaranteed interval of revision weights in one period fails to generalize to the other periods. |

Read [the numerical findings](RESULTS.md), [the example for your own model](CERTIFICATE.md) or [the table dictionary](TABLES.md). This is a research resource. The simulated availability assumptions and printed or WMO clocks cannot establish individual receipt. No method is recommended for safety decisions.

## First run

The offline kit contains the public inputs, results, software and source notices. Unzip into a new short directory, open its root and run the following commands in a fresh CPython 3.11 environment on x86-64 Windows or Linux. The install is the only step needing a package source. Use `--no-index --find-links WHEELS` with a local wheel directory for an offline install.

```sh
python -m pip install --require-hashes -r experiments/fractions/requirements.txt
python -IB check.py out
```

Allow roughly 200 MB of free scratch space. Keep the output outside a published checkout. The command checks the archive inventory, validates 49 original result files, and produces 34 table files including D4/D5 rows from mixed tables. It reconstructs all 102 bulletin estimates and all 72 physical estimates in the widest family, at two uncertainty settings. The 72 physical estimates use 429 annual or orbit groups. The public calculation uses stored simulated-panel maxima for the joint intervals. Detailed Wind/spacecraft rows and their resampling variability require the original archives. See `out/receipt.json` for the exact replay level. See `out/labels/summary.json` for the exact D5 fractions.

To use a source checkout instead, set `FULL` to a checkout of the matching `main` branch, and run this command at the source root with the same interpreter. On Windows substitute the actual directory for `FULL` in these examples.

```sh
python -IB experiments/fractions/run.py out --reference FULL/companions/fractions/reported
```

For a small example without NumPy go to [the participant interface](CERTIFICATE.md). From the directory containing this README, `python -IBS regroup.py FULL/companions/fractions/reported/groups.csv grouped` also recomputes the service summaries, absolute-loss endpoints and leave-group checks without external libraries.

## Original observation replay

For this optional path use the source and materials checkouts. The [input lock](inputs.json) pins the parent commits and the original compressed and extracted file identities are checked by the parent code. Use the inherited source terms. Do not commit local observation files, reconstructed backups, participant inputs or joined outcomes. The kit alone cannot recreate a withdrawn historical file.

Use the CPython 3.11 wheel lock under `reproduce/wheels/requirements-c2-linux64.lock` or `requirements-c2-win64.lock` in the source checkout for the full scientific stack. Prepare the fixed split ZIP (SHA-256 `4d4a0ff1c7d8a08c4a4bbb20f7fdbdffdd2ae160ea62df0e364162d94470b9ba`) and the original input cache using the core instructions. `CACHE` needs the `wind` and `spacecraft` directories including receipt files. Check for the 219 original Wind files, 14 annual spacecraft files and two trajectory tables. Updated data editions must fail the lock.

```sh
python -IB experiments/fractions/run.py raw-out --reference FULL/companions/fractions/reported --materials FULL --cache CACHE --kit CORE.zip
```

This mode refits without Dst or a previous model run. It regenerates the 6,063 scheduled physical forecasts and compares the new values with the original public projection within 2×10⁻¹⁰. After that check, the reference evaluation retains the original published floating-point values. Observation-derived fields must be restored from source. The complete extracted prediction and verification digests and grouped sums must match. A second parser computes independent solutions of the linear models from the locked observations and ephemerides.

For an exact reproduction of all 49 tables, add `--registered DIRECTORY` to this command, with a new output path. This directory contains `predictions.csv` and `evaluation.csv` from the [original registered study](../../support/reproduce/UPDATES.md), including the unused Dst rows stored by that workflow. Only that final mode requires the historical four-task ledger. It is an additional check of byte identity, beyond the smaller raw-input reconstruction. A failure to recover a historical NASA version should be reported separately from score replay.

## Provenance and audit trail

- [Design](DESIGN.md), [input lock](inputs.json), [first pass record](progress.json), [follow-up](FOLLOWUP.md), [second pass record](second.json) and [last checks](STRESS.md) show what was known at each stage. These internal timestamps do not constitute independent registration.
- [Data and licenses](../../../SOURCES.md) and [bulletin attribution](../../../docs/UPDATE-SOURCES.md) cover NASA and mission data, JPL, GFZ, NOAA and the IEM archive. All inputs use the original cutoffs. Do not substitute today's files.
- [Checks, exceptions and recovery](REPLAY.md) describe the implementation, repairs, package reconstruction and limitations. Reported tables are grouped by stage. The archived 2020–22 IEM gap is retained throughout. An absent report does not imply no operational forecast existed.
