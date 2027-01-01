# Paper results at a glance

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

**[Four offline comparisons](AUDIT.md)** · [Download the CPU kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Audit.zip). Recompute pair robustness (Table 8), solar flux errors (Figure 3), storm alerts (Table 4) and 35 matched costs (Table 7B) with one command. Use experiment names for earlier previews.

**Storm depth and shared warnings.** [Run the warning study](WARNINGS.md) for the rolling versus pre-onset comparison, the event definition and the choice of a shared bulletin. For Figure 4 and Tables 9–10 of the warning study run `python run.py --full --out replay` in the warning kit. For Tables 6–7 use the Frozen results in `r1_no_dst/`. The Frozen output root uses provisional Dst.

**Historical comparisons and ties.** Extract the [historical kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Historical.zip) for Figure 9 of the warning study. From its directory install `numpy==2.2.6` and `matplotlib==3.10.8` on Python 3.11 and run `python historical.py draw`. Expect a 2.05 sfu reduction for D6 and D2 ranks of 83.3% and 52.2% for the direct tree in 2023–2025. The bundled README explains how to refit from provider files. To check the 100 tie orders run `python ties.py SpaceWx-Bench-Frozen.zip` with the unopened [Frozen ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/9fb55450dabac3818c31fe871b017a276c7aba9c/kits/SpaceWx-Bench-Frozen.zip) in the same folder.

The numbered entries below follow the original benchmark preview.

[Provider downloads](../PROVIDERS.md) are required for the optional historical extensions (early DAYTDF, cross-archive F10.7 and British electricity). Restore those inputs locally before running the affected studies.

## Reproduce the paper

Extract each ZIP separately. Use Python 3.11 and run the commands in the extracted folder. For Physics, Frozen and Checks, install dependencies with `python -m pip install -r requirements.txt`. Use a fresh output directory for each run.

| Question | Download and command | Expected result |
|---|---|---|
| Can we separate the leading forecasts? | [Start](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · `python analysis/roster/compare.py` | 580 of 1,190 pairs differ after Holm correction. No top pair separates in any of the seven tasks. |
| Does magnetic position improve radio flux forecasts? | [Physics](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Physics.zip) · `python run.py --out results` | MAE falls from 9.934 to 9.354 sfu across 981 forecasts (5.8%). The 2023 interval includes zero. |
| Which storms receive timely warnings? | [Frozen](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/b3a9cea218f0059564f8d70ba9d6b565ec240fb7/kits/SpaceWx-Bench-Frozen.zip) · `python run.py --out results --all-pairs` | Without Dst, History saves 300 false-alarm hours and covers three fewer storms. With provisional Dst it saves 183 hours and covers one more. |
| What if both services lose the same files? | [Start](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · `python wxbench.py coverage --solve` | With provisional Dst the two-run coverage margin ranges from −6 to +5 storms. |
| Do frozen encoders with one SUVI band improve on scalar history? | [Checks](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Checks.zip) · Generate features locally as described in the ZIP, then run `python verify_results.py results --encoders` | Table 26 gives 9.927 and 9.950 sfu for Surya and SDOFMv2. Neither clearly improves on 9.901 sfu. |
| Does using all nine AIA bands change the result offline? | [AIA ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-AIA.zip) · `python audit.py` checks the published summary. Follow the linked protocol for a full refit. | [Section 4.3 and F.4](AIA.md) · 939 common dates. The one-band and nine-band MAEs are 9.744 and 9.789 sfu with separate penalties. Joint selection reverses their order. |

### Supplementary results

The [offline AIA channel comparison](AIA.md) uses 939 dates and images processed after the deadline. Download the FITS files and generate all image features locally before refitting. Table 26 and the Checks kit retain the original SUVI replay.

Checks verifies five output files by default. The two encoder checks require NOAA frames and model assets. Follow the Checks README and use `--encoders` for all seven. The Images kit scores stored C2 forecasts by default. Use its `--frames` option to refit from SOHO imagery. A successful run writes `results/verified.txt`.

| Analysis | Outputs | Starting point |
|---|---|---|
| Frozen SUVI probes, Table 26 | selection.json and scores.json | Refit ridge readouts from pooled features. Frame keys are in frames.csv. Feature extraction and model pretraining are outside the offline run. |
| HMI by lead and year | radio.json | Paired daily loss differences for the main and 2023 calendars. Positive gain means lower error. Use Physics for the underlying correction. |
| Strong storms and observation ages | fixed.json and bounds.json | Recount alerts by storm and solve for variable ages. The no-Dst replay covers eight versus six strong storms at the matched 5% budget. |
| 24 versus 72 hours of history | out.json and histout.json | Resample squared errors by calendar block or orbit for the primary fit and roster sensitivity. |

The public kits contain derived records. Raw magnetograms, provider archives and pretrained weights remain with their providers. See [source terms](../SOURCES.md) and [Physics](PHYSICS.md) for reconstruction requirements. Compare ZIP hashes with [the distribution manifest](../experiments/support/SHA256SUMS).

### Other tables and figures

[Choose a ZIP and install dependencies](ML.md). Run each command from its own extracted folder with a fresh output directory. Paths below are relative to that folder. Linked tables are stored evidence in the repository.

| Paper | Run or inspect | Where to check |
|---|---|---|
| Tables 1–3, 14 and Figure 3 | Frozen `python run.py --out results --all-pairs` | results/roster/summary.csv and [scores](../analysis/frozen/primary.csv). Expanded 580/1190 pairs, initial 263/585 |
| Table 8A, two runs | [False-alarm replay](../paper/table8a/README.md) | Annual endpoints and file lists. History saves 63 to 264 hours. |
| Figures 1–2 and Tables 6–8, 20 | Frozen with `--all-pairs` | results/events.csv, policy.csv, limits.csv and paired.csv under results. Bulletin/History cover 29/30 storms at 1080/897 false hours |
| Tables 7 and 20, no Dst | Same run, results/r1_no_dst/ | policy.csv and comparison.csv. 29/26 at 1077/777 hours. Change in margin −4 storms, interval [−10, 2] |
| Table 20, no Dst at 2, 4 and 6 h | [R1 Wind](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-R1-Wind.zip) · `python run.py --out results` | summary.csv, events.csv and contrasts.csv. History covers 26, 27 and 27 storms with 777, 840 and 900 false hours. |
| D3 and control refits | Offline `python run.py` | results/D3/run/primary.csv and results/R1/policy.csv |
| Table 3, Figure 4, Tables 22 and 25, Appendices D and F | [Physics](PHYSICS.md) · `python run.py --out results` | 44 retained, R2 change −0.580 sfu, 96 wind endpoints |
| Tables 17 and 4 | Inspect [input gains](../analysis/history/data/interaction.csv) and [timing](../analysis/decisions/timing.csv) | Historical studies |
| Figure 5 and Table 7 | Starter `python wxbench.py tradeoff --out ../curve` | Compare with Frozen checks/curves.csv |
| Figure 6, Table 24 | Images `python run.py --out results` | results/table24-replay.log and results/score/scores.json. For SUVI refits and bounds see [additional requirements](FROZEN.md) |
| Additional C2 diagnostic | Same Images run | Stored forecast scores in c2/scores.json. See [C2 refitting instructions](../PROVIDERS.md#supplementary-images) |

Frozen checks saved predictions. Offline rebuilds hourly data locally from [NASA downloads](OFFLINE.md) before refitting the Dst-free control. The original R1 and D2 retain retrospective Dst. [Source reconstruction](ACCESS.md) · [Further appendix checks](../paper/README.md)
