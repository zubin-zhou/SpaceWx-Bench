# V12 Frozen

Both test windows use the upstream risk fit trained before testing. The forecast deadline limits the observation times used in each history. The Kyoto provisional Dst series was processed later. R1 uses archived real-time solar wind in its Proxy arm, with retrospective Dst in both arms. D2 and R1 do not establish real-time availability of every input.

## Choose a starting point

| Goal | Archive in the [download directory](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/kits) | Run inside the extracted folder |
|---|---|---|
| Forecast ranks and storm warnings | SpaceWx-Bench-Frozen.zip | `python -B run.py --out results --all-pairs` |
| SUVI and LASCO C2 evaluation | SpaceWx-Bench-Images.zip | `python -B run.py --out results` |
| Enter a forecast or replay a warning | SpaceWx-Bench-Start.zip | `python wxbench.py doctor` then `python wxbench.py coverage` |
| Train a D7 predictor on CPU | SpaceWx-Bench-ML.zip | `python train.py` |

Use a new output folder. Install requirements.txt once for each standalone evaluation. Frozen and ML use Python 3.11. For Images, use Linux and Python 3.10. To refit the five SUVI submissions and recompute outage bounds, install requirements-train.txt and g++ with C++17, then run `python -B run.py --out full --bounds --train`. The inner SUVI archive also accepts custom models. Table 24 and LASCO C2 Table S1 use stored predictions. The C2 comparison is a historical diagnostic. Neither archive includes a raw image archive or raw Kyoto records. See the enclosed sources and terms.

## Expected results

* Tables 3 and 23 use the expanded and initial rosters, respectively. At the primary block length, Holm correction separates 580 of 1,190 and 263 of 585 predictor pairs. The initial D7 roster separates one of 21 pairs.
* The proxy replay matches 127 distinct quiet validation targets. Bulletin covers 29 of 104 storms at 1,080 false-alarm hours. History covers 30 at 897. The two-run bounds for History minus Bulletin are [−6, 5] storms and [−81, 429] hours of utility. Read policy.csv, limits.csv, events.csv and paired.csv inside Frozen. In the starter, use `python wxbench.py paper --resample --out ../results` to regenerate the tables. Add `--all-pairs` to check all 110 OMNI service comparisons.
* For SUVI, see the Images README for the mapping to Figure 6 and Tables 24, 25 and S3. For LASCO C2, the two base services cover 29 and 30 storms. Adding the image features lowers both counts to 16.
* R1 is storms, R2 is radio flux and R3 is flares. A user's OMNI submission has a different feed and model from the Proxy comparison above. Keep the validation cap, lead times and exposure fixed when comparing services.

The default score panels are analysis/frozen/panels.csv. The annual-update comparator in Table S2 is a sensitivity analysis. Some supporting studies under analysis and experiments use study-specific fits or annual updates. Use the two standalone archives and the commands above for manuscript results. Rebuilding from original records separately requires the permissions and provider inputs described in SOURCES.md.
