# Forecast and warning evaluation

Use [the task table and runnable commands](../README.md). A forecast ID identifies a prediction target. Append -R for a service replay where available. D1-R scores flare days, D2-R scores radio flux and D7-R scores storm events.

## Models

A forecast adapter receives a task ID and returns candidate training functions. Each fits the training partition and returns a predictor. Validation selects the candidate. Preserve predictions/seal.json and the adjacent parent physical.json for rescoring. The submission task and file hashes must match. D1 and D2 support --suvi with image assets.

## Replays

Fit a service predictor using the training and validation schedules. Predict each eligible replacement bulletin. Use both for D7-R and D1-R, then pass the two result roots to joint. Storm false alarms are measured in hours and flare false alarms in quiet days. For D2-R a positive negative-MAE margin favors your prediction over trend.

## Reproduction

Each study writes a separate directory. Verification uses pinned source hashes before execution. Output IDs describe paper tasks, while opaque sample keys, dates and numerical values retain their original meaning. Two historical D7 input snapshots differ in 2026. Use matching input hashes when comparing scores.

## Prepare scalar inputs

Use the [data wheel](https://doi.org/10.5281/zenodo.25865498) for the standardized folds. To build the full local scoring calendar, install [scalar dependencies](requirements-scalar.txt) and use an explicit source directory.

| Task | Source passed to --source |
| --- | --- |
| D3 | The folder named wind, or its parent, with the registered Wind files |
| D4 | The COHOWeb and Horizons files with their retrieval receipts |
| D5 | The 16 registered OMNI2 annual files for 2010–2025 |

~~~sh
python -m pip install -r docs/requirements-scalar.txt
python -m spacewx prepare D3 --source PATH --out local/D3
python -m spacewx evaluate D3 --calendar local/D3 --model examples/physical.py --out run-D3
~~~

The preparation step checks the source records and each fold. Keep the local source files and reconstructed calendars under their [provider terms](../SOURCES.md).
