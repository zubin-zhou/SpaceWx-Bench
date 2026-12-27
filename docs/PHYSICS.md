# Reproduce the physical controls

[Download the Physics ZIP](../kits/SpaceWx-Bench-Physics.zip) · [Paper](../paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Find other results](REPLAY-MAP.md)

Extract the ZIP. Use a new output directory and Python 3.11. The default calculation uses NumPy and SciPy. After installation it runs offline on a CPU. It checks the internal file hashes and writes `results/verified.txt` when the requested tests pass.

~~~sh
python -m pip install -r requirements.txt
python run.py --out results
~~~

| Paper | What to inspect | Expected result |
|---|---|---|
| Table 3 | `results/roster/sets.csv` | Simultaneous comparisons keep 44 of 120 entries with 28-day or orbit blocks. No leading pair is resolved within the original seven rosters. |
| Additional D6 analysis | `results/d6.json` | Adding two spatial models to the D6 roster gives 25 entries on 1,004 target days. The HMI improvement over Direct27 survives adjustment across 300 pairs. HMI and SUVI both remain. |
| Figure 4 and Table 25 | `results/radio.json` and `data/solar/panels.json` | On 981 R2 issues with fallback, an HMI location correction reduces mean absolute error from 9.934 to 9.354 sfu. Total unsigned flux alone changes error by −0.003 sfu. |
| Appendix F.3 | `reference/transfer.json`, `reference/transport.json`, `reference/patch.json` | On 331 separate issues in 2023, the interval against Direct27 includes zero. Keeping yesterday's flux while rotating the regions gives a different control. The pixel experiment uses a single region. |
| Section 5 and Appendix F.3 | `reference/outages.json` | With up to 49 reports lost in two runs and no magnetic change on a lost report, the worst difference is −0.429 sfu. Recompute it using `--regions` and `--bounds`. |
| Table 22 and Appendix D.4 | `results/ranges.json`, `results/fixed`, `results/partial` | Under the same fixed wind model, synchronized cutoffs save at least 63 false hours. Different plasma and magnetic cutoffs can reverse this margin. Both solvers agree on 96 endpoints. |
| Additional flare analysis | `data/flare/flare.csv`, `reference/flare.json` | On 598 days, the vector model warns of 5 of 22 flare days against 3 for ridge, with 17 versus 11 false days. Both difference intervals include zero. Matching the actual validation counts gives the same test counts. |

## What counts as new evidence?

D6 scores a fixed roster on target dates. R2 scores reports with all three leads present on an issue date. The HMI feature uses the east–west distribution of unsigned magnetic flux across active regions. It tests a correction to a strong scalar forecast. The effect of raw image intensity beyond region summaries, the value of extra EUV channels and performance on later dates are distinct questions. The transfer sample remains separate. The 2023 satellite views share the same dates.

The [R1 Wind kit](FROZEN.md#r1-control-without-dst) refits at different cutoffs. Physics keeps the two-hour fit and calibration fixed while moving the input clocks. Both tests omit Dst. The propagation of solar wind from L1 to Earth, the age of an allowed observation and the time a data center received it are different quantities. The bounds describe possible margins, without estimating how often delays occur.

## What the ZIP contains

Offline checks start from grouped loss totals, paired bootstrap distributions and service probabilities. The `reference` directory contains the additional model and schedule summaries. The runner can also refit from the pinned [Start](../kits/SpaceWx-Bench-Start.zip), [Offline](../kits/SpaceWx-Offline.zip) and [Images](../kits/SpaceWx-Bench-Images.zip) packages. Use the ZIP's README, DESIGN, IMAGES and SOURCES documents for step-by-step recovery, methods and terms. A raw rebuild needs authorized upstream access and the exact historical bytes. It can stop if an archive changes.

Courtesy of NASA/SDO and the AIA, EVE, and HMI science teams. See [SDO rules](https://sdo.gsfc.nasa.gov/data/rules.php). HMI source records, daily magnetic features and individual HMI forecasts are omitted. Retain [benchmark credits](../SOURCES.md), including GFZ's CC BY 4.0 attribution for Kp, the Canadian solar radio flux program and NOAA GOES-R, SWPC and NCEI. Provider terms remain in effect.

## Integrity

[Paper-pinned ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/120a1f46d3a1243df90ab3b622c8349d46b982d5/kits/SpaceWx-Bench-Physics.zip) · SHA-256 `1aa707684350a6aefc0fb9dc2241b5d3279c29557a1dbd83d07e6899616ef760`
