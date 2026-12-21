# Helios transfer with missing inputs and outcomes

This extension tests two fallback rules at a +24 h lead. It preserves the [frozen design](protocol.md), including a new target archive in the reverse transfer direction, and reports a second model contrast on each schedule. Inputs are public NASA historical files. A [local freeze record](freeze.json) identifies the code and source metadata before scoring. The record is not a public preregistration.

## Scope and provenance

* **Helios 2 → Helios 1.** Train on 71 valid examples in two complete Helios 2 orbits ending before August 1977. Evaluate five complete Helios 1 orbits from 23 January 1978 to 31 August 1980. The earlier study used Helios 1 plasma only in 1974–1976. We obtained the later files after fixing the protocol and checked all four 1977–1980 annual products against the earlier 2015 NASA SHA-1 inventory. The new target dates are separate from this fit, but the missions share solar activity, and Helios 2 data from overlapping dates have been studied. The target archive is new relative to the earlier study manifest. No claim of independence across solar cycles or real-time receipt is made.
* **Helios 1 → Helios 2.** Preserve the prior 92-example fit and the same six test orbits. The earlier masking study scored only the strict roster and pooled several leads. Here we restore the full geometry-based +24 h schedule, including days without a usable latest speed. This is a secondary retrospective check.

The [source lock](archive-lock.json) lists all 16 URLs and hashes. Credit NASA SPDF, the Helios mission and the plasma team led by R. Schwenn. See the [Helios 1](https://spdf.gsfc.nasa.gov/pub/data/helios/helios1/merged/he1mgd.txt) and [Helios 2](https://spdf.gsfc.nasa.gov/pub/data/helios/helios2/merged/he2mgd.txt) data descriptions and [HelioWeb](https://omniweb.gsfc.nasa.gov/coho/helios/heli.html). Radial speed is reconstructed from hourly speed and two angles. Provider terms apply to the inputs. Our code reads the original files locally.

## Reproduction

Use Python 3.11 at the repository root with unused cache and output directories. A previously verified cache can be reused. Downloading the provider files is the only network step after dependency installation.

```sh
python -m pip install numpy==2.2.6 cdflib==1.3.3
python -B experiments/coverage-robustness/external/fetch.py --cache .replay/helios-cache
python -B experiments/coverage-robustness/external/replay.py prepare --cache .replay/helios-cache --out .replay/helios-transfer
python -B experiments/coverage-robustness/external/replay.py score --cache .replay/helios-cache --out .replay/helios-transfer
python -B experiments/coverage-robustness/external/check.py --cache .replay/helios-cache --out .replay/helios-transfer
```

Keep original source line endings (LF) when comparing the frozen hashes. Running `prepare` builds the geometry rosters, trains only on earlier source orbits, generates direct forecasts with timestamps and seals the results. The `*-local.csv` files include measurements for fallback and should stay local. During `score`, the lagged values used by later issues may overlap earlier targets. A separate `check.py` reconstructs each forecast from a truncated 24-hour prefix, changes post-cutoff values, and tests that reading the target from that prefix fails. Its second parser and scorer check forecasts, RMSE, MSE bounds and sampling intervals conditional on the schedule and fit. They do not prove the compliance of arbitrary outside forecasts.

## Interpreting the results

A is a one-lag autoregression (AR) issued whenever the last allowed speed exists. B is either the identical AR under stricter history requirements (`strict`) or a four-feature model (`ridge`) with those requirements. Either fallback applies to both sides when needed. The last-speed rule uses 400 km/s only when the last value is absent. The table shows A minus strict AR. Negative favors A. Each measured target orbit receives equal weight.

| Evaluation mission | Scheduled / measured | Direct shared / added, measured | Fallback | Measured RMSE gap (km/s) | Full-calendar MSE gap bounds ((km/s)²) |
| --- | ---: | ---: | --- | ---: | ---: |
| Helios 1 | 441 / 389 | 308 / 30 | 400 | −1.218 | [−385.47, +318.06] |
| Helios 1 | 441 / 389 | 308 / 30 | Last, then 400 | −1.110 | [−447.56, −26.48] |
| Helios 2 | 491 / 365 | 267 / 54 | 400 | +0.175 | [−2868.48, +2443.08] |
| Helios 2 | 491 / 365 | 267 / 54 | Last, then 400 | −1.433 | [−1982.21, +547.78] |

On Helios 1, five missing hours have different AR policy forecasts. The measured ordering stays the same. Only the last-speed fallback resolves the full-calendar ranking if each unknown speed is in [125, 1000] km/s. With just five orbits the sampling intervals are descriptive. On Helios 2, the measured sign changes but both full-calendar rankings remain unresolved. Neither direction reproduces a switch between two certified opposite winners.

See `summary.csv` for all eight comparisons. The `fallback_shift` column subtracts the gap under 400 from the gap under the given rule. Sampling intervals for this difference use identical orbit draws. Read `contributions.csv` for measured counts, weights and within-group contributions to the total MSE difference, and `orbits.csv` for leave-one-orbit-out sensitivity. The conditional bounds use one common unknown value on each missing date with the full roster's orbit weights. They are distinct from sampling intervals.
