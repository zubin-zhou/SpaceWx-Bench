# Forecast and warning evaluation

Use [the task table and runnable commands](../README.md). A forecast ID identifies a prediction target. Append -R for a service replay where available. D1-R scores flare days, D2-R scores radio flux and D7-R scores storm events.

## Models

A forecast adapter receives a task ID and returns candidate training functions. Each fits the training partition and returns a predictor. Validation selects the candidate. Preserve predictions/seal.json and the adjacent parent physical.json for rescoring. The submission task and file hashes must match. D1 and D2 support --suvi with image assets.

## Replays

Fit a service predictor using the training and validation schedules. Predict each eligible replacement bulletin. Use both for D7-R and D1-R, then pass the two result roots to joint. Storm false alarms are measured in hours and flare false alarms in quiet days. For D2-R a positive negative-MAE margin favors your prediction over trend.

## Reproduction

Each study writes a separate directory. Verification uses pinned source hashes before execution. Output IDs describe paper tasks, while opaque sample keys, dates and numerical values retain their original meaning. Two historical D7 input snapshots differ in 2026. Use matching input hashes when comparing scores.
