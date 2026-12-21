# Three full days before the UTC day begins

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Forecast the **largest numerical Kp** in the eight 3 h bins of a UTC day at 72, 48 and 24 h before midnight. For example, the three origins for 10 May 2024 are 7, 8 and 9 May at 00 UTC. This is a separate target from a specific bin in [D4](../../kp/protocol.md). No forecast of the day’s maximum supplies a subdaily forecast.

The [NOAA SWPC outlook](https://www.spaceweather.gov/products/27-day-outlook-107-cm-radio-flux-and-geomagnetic-indices) gives a largest daily Kp in whole numbers. We link 205 transmissions of the WEKOUT product from [IEM](https://mesonet.agron.iastate.edu/), including reprints and corrections, to the 1,369 target days in 2023 through September 2026. The combined service prefers the maximum of the latest eligible [shorter-range trajectory](../seven/protocol.md). That maximum is a proxy defined here. We do not claim that the forecast center optimized it for this loss. The weekly value is used when no such trajectory is eligible. Both printed time and a release proxy must pass. For details see the [protocol](protocol.md), [calendar notes](curation.md), [reprints](editions.md) and [credits and terms](../../../docs/UPDATE-SOURCES.md). We retain only numerical forecasts. The archive cannot establish individual receipt.

## Try a submission

From the project root or the top of the portable ZIP, Python 3.11 or newer with the standard library suffices.

```sh
python -IBS experiments/outlook/submit.py --template --out plan.csv
python -IBS experiments/outlook/submit.py --demo --out sample.csv
python -IBS experiments/outlook/submit.py --submission sample.csv --out example-run
```

The demo submits Kp 4 at 72 h, submits 5 one second late at 48 h and abstains at 24 h. The expected trace is 4, 4, 5. The demo contains no evidence of skill.

Keep the seven columns in order. Write timestamps as `YYYY-MM-DDTHH:MM:SSZ`. Omit rows for abstentions. Supply only a header to abstain everywhere.

| Column | Value |
|---|---|
| `origin_utc`, `target_utc`, `start_h` | Unchanged template key. At most one row per key. |
| `latest_input_utc` | Last information availability, no later than the origin and posting. Use `fixed` only for a genuinely constant prediction independent of data. |
| `posted_utc` | When the forecast could be used. A posting at the origin counts. A later one may enter only at a later cutoff. Post before the target day. |
| `edition_id` | Stable identifier for one forecast release. Use 1–80 ASCII characters beginning with a letter or digit, followed by letters, digits, periods, underscores or hyphens. Never give different input times, release times or values for the same edition and target. Reusing an edition across targets requires the same times. |
| `peak_kp` | Finite point estimate in [0,9], in Kp units. Do not multiply by three. Consecutive predictions from one model may use new IDs only for new editions. |

The CLI checks consistency, not the validity of a model’s provenance. Document training and time availability. Historical test labels must never be used to fill gaps, select a submitted policy or tune hyperparameters. On a missed deadline the scorer reuses the latest eligible earlier **origin** for that day and otherwise uses 3. The official weekly and shorter-range forecasts are a separate comparison. Do not edit existing result directories. Use a fresh path each time.

The program writes `reference.csv` and `decisions.csv` and seals them in `issued.json` before loading verifying indices. `scores.csv` gives the participant’s errors and alert counts, matched reference MAE and participant minus reference error on each support. Direct counts an on-time row for that origin. Service includes earlier rows and fallback. `actions.csv` compares rules on the whole schedule, separately for each service. The short-only rule is the same archived comparator in both. The primary product is definitive GFZ Kp. DGD uses NOAA estimated Kp as a retrospective check.

## Interpret the research tables

The following commands require the pinned CPU dependencies. The audit reconstructs the choices, event counts, deletion ranges, block intervals, action costs and optimality regions with separate implementations.

```sh
python -B experiments/outlook/impact.py peak-tables
python -B experiments/outlook/check.py peak-tables peak-check.json
python -IBS experiments/outlook/test_submit.py --out peak-tests --tables peak-tables
```

* `decisions.csv` records the available editions, peak in **thirds**, and age in seconds from printing to the decision. The printed-only columns count joins that would change identity or include a still-ineligible file. They never feed a forecast. `timing.csv` summarizes these counts.
* `daily.csv` gives complete service and direct support for each policy. `deltas.csv` is combined minus comparator MAE in Kp. `previous` refers to the preceding deadline on the same day. A missing interval denotes insufficient paired variation. The raw gap divided by the tabulated divisor and support gives the mean.
* `patterns.csv` gives all eight alert patterns ordered 72, 48 and 24 h. `early.csv` separates extra actions from earlier action on the same day. `from0` means no action if skipping 72 h. Other prefixes give the action time without the earliest opportunity.
* `actions.csv` counts the first action by lead and outcome. `repeat` requires two positive decisions. `distinct` requires two positive file identities. `edition` also collapses reprints with a shared printed issue and week. Distinct reports can still be dependent. The columns `vertices` and `area_exact` describe the closed part of the unit square in which this rule minimizes realized loss within the listed menu. Each vertex is formatted as `cost:decay` using exact fractions. Equivalent planes share their entire region. A point or line is a tie with zero area. No region measures the frequency of a type of user.
* `losses.csv` compares rules under nine cost and protection scenarios. Pay `c` per action, one unit per missed event and an additional `d/2` on a hit at 48 h or `d` at 24 h. Thus total loss is `misses + c * actions + d * late_twice / 2`. The reference case for `cost_per_day` in `actions.csv` uses `c = 1/5` and `d = 1/2`. The costs are illustrative. No claims about an actual warning center, economic benefit or individual safety follow.

For clean temporal separation, `2026-Jan28` starts 28 January and shares no selected file with 2023–25. It overlaps the January–September 2026 panel. The two main panels share three selected files. An interval is descriptive and conditional on the records and policies. No training or optimization is performed on these cases. The region diagram is a retrospective summary.

To rebuild the weekly rows from raw messages, run `python -B experiments/outlook/weekly.py CACHE rebuilt.csv --download` with requests installed. Omit the flag to use existing ZIPs. Then run `python -IBS experiments/outlook/source_audit.py CACHE rebuilt.csv check.json`. The archive member identities, including reprints, must match `sources.json`. Later changes at the provider are not substituted automatically.
