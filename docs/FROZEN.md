# Reproduce the frozen evaluation

For the two-run [false-alarm endpoints](../paper/table8a/README.md), use the original Frozen ZIP without extracting it.

For the warning study, use the [storm depth and shared warning kit](WARNINGS.md) for Figure 4 and Tables 9–10. For the historical panels and tie check, see the [replay map](REPLAY-MAP.md). The [Physics supplement](PHYSICS.md) covers Figure 4 and the Table 3 candidates in the original benchmark preview, magnetic maps and the two product clocks.

[Choose a download and read the arrays](ML.md) · [Find a paper result](REPLAY-MAP.md)

Both test windows use the upstream risk fit trained before testing. The forecast deadline limits the observation times used in each history. The Kyoto provisional Dst series was processed later. R1 uses archived real-time solar wind in its Proxy arm, with retrospective Dst in both original arms. The warning study removes Dst throughout R1, including the fallback. D2 and R1 do not establish real-time availability of every input.

For all seven arrays and the original proxy use [Quickstart](../examples/quickstart/README.md). Its [Inputs archive](INPUTS.md) leaves 17 external OMNI2 files. The pinned paper kits remain unchanged.

## D3 and R1 training

[Download D3 and R1 refits](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Offline.zip) (55.5 MB, Python 3.11). Extract to a short path. From the folder containing run.py:

~~~sh
python -m pip install -r requirements.txt
python run.py
~~~

D3 runs offline. R1 downloads 92 SWPC and 14 OMNI2 files from NASA and regenerates the hourly arrays. Read the [provider terms and cache instructions](OFFLINE.md) first. Use --task D3 or --task R1 to select one task. Use --offline with a complete cache.

* D3 uses the original 14 spacecraft files and two trajectory tables. Check results/D3/run/primary.csv for 101.140010 km/s.
* R1 retrains from four hourly solar wind fields and Kp labels. Check results/R1/policy.csv for 29 versus 26 storms at 1,077 versus 777 false hours. For minute-level reprocessing and the R1 service with Dst use the original provider route. D2 remains unchanged.

## Choose a starting point

| Goal | Archive in the [download directory](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/kits) | Run inside the extracted folder |
|---|---|---|
| Forecast ranks and storm warnings | SpaceWx-Bench-Frozen.zip | `python -B run.py --out results --all-pairs` |
| SUVI and LASCO C2 evaluation | SpaceWx-Bench-Images.zip | `python -B run.py --out results` |
| Enter a forecast or replay a warning | SpaceWx-Bench-Start.zip | `python wxbench.py doctor` then `python wxbench.py coverage` |
| Train a D7 predictor on CPU | SpaceWx-Bench-ML.zip | `python train.py` |

Use a new output folder. Install requirements.txt once for each standalone evaluation. Frozen and ML use Python 3.11. For Images, use Linux and Python 3.10. To refit the five SUVI submissions and recompute outage bounds, install requirements-train.txt and g++ with C++17, then run `python -B run.py --out full --bounds --train`. The inner SUVI archive also accepts custom models. Table 24 and the separate LASCO C2 diagnostic use stored predictions. For a C2 refit, run `python c2/check_frames.py frames --fetch` and then `python run.py --out full-c2 --frames frames` in Images. The C2 comparison is a historical diagnostic. Neither archive includes a raw image archive or raw Kyoto records. See the enclosed sources and terms.

## R1 control without Dst

The default command scores both input sets. Root outputs retain the original replay with provisional Dst. In `r1_no_dst/` read policy.csv (all four services), limits.csv (127 quiet targets per service), events.csv (onsets and notice), paired.csv (exact shared-loss endpoints) and comparison.csv (History minus Bulletin and its change across inputs). The last file is generated at run time using 3,000 paired circular 27-day block resamples within windows. The final contrast subtracts the margin with Dst from the margin without Dst using identical draws.

Without Dst, Bulletin covers 29 storms at 1,077 false-alarm hours and History covers 26 at 777. The two-run coverage margin ranges from −8 to +3. The two fits share the same bulletin predictor. Each uses its own refitted fallback, including for Bulletin. Loss bounds describe feasible outages, not sampling intervals. Archived solar wind remains a proxy for receipt at issue time.

### Wind cutoffs without Dst (Table 20)

[Download R1 Wind](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-R1-Wind.zip) (0.5 MB). Extract the ZIP, install NumPy with `python -m pip install -r requirements.txt`, then run `python run.py --out results`. This independent supplement uses saved probabilities and needs no provider downloads. For a full refit from processed inputs, place the existing [Offline archive](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Offline.zip) next to run.py, install requirements-refit.txt and run `python refit.py --offline SpaceWx-Offline.zip --out rebuilt`.

The 2, 4 and 6 h cutoffs are measured back from issue. Both services share a fallback refitted at each cutoff. The upstream risk model stays fixed during testing. All services use 127 quiet validation targets out of 2,559. Bulletin covers 29 storms with 1,077 false hours at each cutoff. History covers 26, 27 and 27 with 777, 840 and 900 false hours. The last two settings share only 23 warned storms. At 6 h the paired interval for hours saved includes zero. This retrospective sensitivity test imposes operational constraints without assuming that any specific delay occurred.

### Optional refit from provider files

Run in the Starter or repository root with Python 3.11. For offline scoring use the Frozen ZIP above. To retrain from scratch, point INPUTS at the directory containing the 14 annual OMNI2 files (2011 through 2024) and all 92 SWPC plasma and field gzip files in [the input manifest](../analysis/history/data/input_manifest.csv). The manifest includes URLs, filenames and digests. The script checks decompressed SWPC bytes. Provider revisions can prevent an exact rebuild.

~~~sh
python -m pip install numpy==2.2.6 pandas==2.3.3 scikit-learn==1.7.2
python -B analysis/r1_no_dst.py --inputs INPUTS --out wind
~~~

The refit uses only OMNI2 columns 24, 23, 16 and 8 and the Kp label in column 38 (zero-based). Dst in the provider files is never selected. No separate Kyoto files or primary proxy study are required. The risk model uses 96 wind features, and History uses 42 summaries including wind missingness. Training and validation use historical fits. Both test windows share the fit ending on 4 December 2024. Compare wind/{policy,limits,events,paired}.csv to the corresponding Frozen r1_no_dst records. The four services use the same Kp labels, report editions and deadlines as the primary replay.

## Expected results

* Tables 3 and 14 use the expanded and initial rosters, respectively. At the primary block length, Holm correction separates 580 of 1,190 and 263 of 585 predictor pairs. The initial D7 roster separates one of 21 pairs.
* The proxy replay matches 127 distinct quiet validation targets. Bulletin covers 29 of 104 storms at 1,080 false-alarm hours. History covers 30 at 897. The two-run bounds for History minus Bulletin are [−6, 5] storms and [−81, 429] hours of utility. Read policy.csv, limits.csv, events.csv and paired.csv inside Frozen. In the starter, use `python wxbench.py paper --resample --out ../results` to regenerate the tables. Add `--all-pairs` to check all 110 OMNI service comparisons.
* For SUVI, see the Images README for the mapping to Figure 6 and Table 24. For LASCO C2, the two base services cover 29 and 30 storms. Adding the image features lowers both counts to 16.
* R1 is storms, R2 is radio flux and R3 is flares. A user's OMNI submission has a different feed and model from the Proxy comparison above. Keep the validation cap, lead times and exposure fixed when comparing services.

The default score panels are analysis/frozen/panels.csv. The annual-update comparator in Table 11 is a sensitivity analysis. Some supporting studies under analysis and experiments use study-specific fits or annual updates. Use the two standalone archives and the commands above for manuscript results. Rebuilding from original records separately requires the permissions and provider inputs described in SOURCES.md.
