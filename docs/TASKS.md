# Task registry

[Use one model for D7 and R1](REPLAY.md) · [Check the history study](../analysis/history/README.md) · [Access the data](ACCESS.md)

**Replay IDs.** The paper labels D7 storms R1, D6 radio flux R2 and D5 flares R3. For compatibility, the frozen starter, CLI and stored results use R1/KP, R3/D6 and R2/D5, respectively. Use the command examples as written. The matched flare fit uses CLI key R2 (paper R3). The all and matrix commands use the wider development fit.

The identifiers below separate shared-outage evaluations, forecast development and external checks. They do not designate independent datasets. Join records only within the same schedule and calendar hash.

| Code | Shared-outage evaluation | Stored key | Reference comparison | Exposure |
|---|---|---|---|---|
| R1 | Geomagnetic warnings, Kp ≥ 5 | KP | Timely event hits, 24 and 48 h leads | 9,648 calls, 64 and 40 events |
| R2 | Solar radio flux, F10.7 | D6 | MAE at 21, 45 and 69 h | 981 complete issues, 2,943 forecasts |
| R3 | Solar flare warnings, X1+ | D5 | One hit per UTC day, three eligible updates | 605 scheduled days, 598 verified, 22 positives |

R1 and R3 share some versions of the same NOAA product. R2 uses a distinct daily report. R1 and R3 cover partial 2025 and 2026 windows. R2 pools targets from January 2024 through September 2026. See [file coverage](../experiments/unified/scope/out/coverage.csv).

## Commands and compatibility

Run the [numbered core](../experiments/unified/README.md) with Python 3.11 and NumPy 2.2.6. Use a fresh folder for each run.

~~~sh
python benchmark.py core --out numbered
python benchmark.py demo R2 --out example
~~~

R1 and R2 use the KP and D6 calculations. R3 uses entrant-matched training for its learned references. D5 selects the broader development fit. Both use the same calendar. The core table has explicit code and fit columns. Reports preserve the stored keys and record the fit protocol. The matrix and all commands retain the development fit. The paper uses the matched R3 fit. See the [time-block study](../experiments/unified/time/README.md) for the 366 pair, score and window combinations. The [multi-score study](../experiments/unified/scope/README.md) expands R1 from six to eleven services and evaluates additional references separately.

## Development and external checks

| Code | Forecast development | Stored key for the development CLI |
|---|---|---|
| D1 | Wind magnetic field magnitude | D1 |
| D2 | Geomagnetic indices and disturbance targets | D2 |
| D3 | PSP and Solar Orbiter radial wind transfer | D3 |
| D4 | Bulletin Kp by target bin and day | D4 |
| D5 | Flare probability updates | D5 |
| D6 | Radio flux by target and lead | D6 |
| D7 | Joint Kp probability development | KP |

Use D7 in the starter, start.py and analysis/primary/bench.py. The lower-level development CLI uses KP. The [13 development splits](../experiments/development/manifest.csv) have different eligibility and call counts from R1–R3. For example D7 has 9,664 test calls before R1 pairs both leads. See [development cards](DATASETS.md).

| Code | External check | Source |
|---|---|---|
| E1 | Daily peak load | NYISO |
| E2 | Cyclone intensity and first threshold crossing | NHC, eastern Pacific |

See [external annual tests](../experiments/ranking/reliability/README.md) and [storm coverage](../experiments/unified/transfer/out/ep_coverage.csv). These checks have their own lead structures and entry rules. They do not contribute to R1–R3 counts.
