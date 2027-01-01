# Task registry

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

**Frozen evaluation.** [Reproduction guide](FROZEN.md) · D7 and R1 use one pre-test risk fit per lead in both windows. The annual-update comparator is a sensitivity analysis.

[Use one model for D7 and R1](REPLAY.md) · [Check the history study](../analysis/history/README.md) · [Access the data](ACCESS.md)

R1, R2 and R3 identify the original replays. T1, T3 and T2 identify the corresponding stored protocols.

The identifiers below separate shared-outage evaluations, forecast development and external checks. They do not designate independent datasets. Join records only within the same schedule and calendar hash.

| Code | Shared-outage evaluation | Stored key | Reference comparison | Exposure |
|---|---|---|---|---|
| R1 | Geomagnetic warnings, Kp ≥ 5 | KP | Timely event hits, 24 and 48 h leads | 9,648 calls, 64 and 40 events |
| R2 | Solar radio flux, F10.7 | D6 | MAE at 21, 45 and 69 h | 981 complete issues, 2,943 forecasts |
| R3 | Solar flare warnings, X1+ | D5 | One hit per UTC day, three eligible updates | 605 scheduled days, 598 verified, 22 positives |

R1 and R3 share some versions of the same NOAA product. R2 uses a distinct daily report. R1 and R3 cover partial 2025 and 2026 windows. R2 pools targets from January 2024 through September 2026. See [file coverage](../experiments/unified/scope/out/coverage.csv).

## Commands and compatibility

Edition 2026.12.26.3 aligns the public commands, adapters and score folders with the paper. For previous results, first check the edition and the forecast target. Do not relabel a file based only on an R number.

| Target | Current replay | Forecast | Protocol |
|---|---|---|---|
| Kp storms | R1 | D7 | T1 |
| F10.7 radio flux | R2 | D6 | T3 |
| X-class flare days | R3 | D5 | T2 |

For a custom adapter, update the checks inside **fit(task, train, validation)**. R2 returns flux in sfu. R3 returns a probability. Remove any catch-all branch for an unknown ID. Consult **entry.json** for the forecast, protocol, reference and number of options. Read study-specific protocol codes before comparing feeds.

~~~sh
python wxbench.py catalog
python wxbench.py replay --tasks R2 R3 --out ../solar
~~~

The radio example uses 5,886 options and compares negative MAE against Trend. The flare example uses 8,869 options across validation and testing and compares warned days against Latest. The test-only counts in the catalog exclude validation options.

Run the [numbered core](../experiments/unified/README.md) with Python 3.11 and NumPy 2.2.6. Use a fresh folder for each run.

~~~sh
python analysis/tools/benchmark.py core --out numbered
python analysis/tools/benchmark.py demo R2 --out example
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

Use D7 in the starter, analysis/tools/adapter.py and analysis/primary/bench.py. The lower-level development CLI uses KP. The [13 development splits](../experiments/development/manifest.csv) have different eligibility and call counts from R1–R3. For example D7 has 9,664 test calls before R1 pairs both leads. See [development cards](DATASETS.md).

| Code | External check | Source |
|---|---|---|
| E1 | Daily peak load | NYISO |
| E2 | Cyclone intensity and first threshold crossing | NHC, eastern Pacific |

See [external annual tests](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/README.md) and [storm coverage](../experiments/unified/transfer/out/ep_coverage.csv). These checks have their own lead structures and entry rules. They do not contribute to R1–R3 counts.
