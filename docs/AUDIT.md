# Forecast and warning comparisons

[Download SpaceWx-Audit.zip](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Audit.zip). Extract it, enter SpaceWx-Audit and use Python 3.11 in a fresh environment.

```bash
python -m pip install -r requirements.txt
python run.py
```

Expect four PASS lines and a results directory. Use `python run.py --out repeat` to run again. The scorer refuses an existing destination and checks the bundled files before scoring. Only NumPy 2.2.6 is needed after installation. The run uses CPU and requires no account, network, training or downloads. Use the experiment names when an earlier paper preview has different numbering.

| Experiment | Open first | Inspect next |
|---|---|---|
| Outage and date robustness (Table 8) | table8.csv | pair_checks.csv, pairs.csv |
| 45 h solar flux (Figure 3) | figure3.csv | flux_losses.csv |
| Dst first crossings (Table 4) | table4.csv | validation.csv, storm_notice.csv |
| Equal false-alarm hours (Table 7B) | table7b.csv | costs.csv, summary.json |

### Outages and dates

Each row of pairs.csv represents a metric, window and unordered pair. The 27-day circular block design uses 999 resampled calendars per window. R1 uses the same frozen pre-test OMNI fit in both windows. R2 pools dates across one period. R3 counts two windows. For each metric the respective totals are 110, 6 and 12. H counts timely hits. Brier and MAE favor lower losses. A positive advantage_a always favors service a.

The strict Gaps test requires worst_margin > 0 for the intact leader under shared outages on the original dates (5% file cap, up to two runs). Dates requires that leader to win on at least 950 intact calendars. Ties do not count. Both is their intersection. Joint requires passing Gaps and leading under every allowed outage on at least 950 calendars. A blank robust_wins means the pair failed Gaps. The R3 hit row has no eligible pair, so Joint is NA. R1 hits give 26, 16, 14 and 0.

This step reclassifies pairs from archived worst margins and win counts. It does not regenerate the optimization or resampling. Repeated dates share file states. For a separate computational check of the R1 hit margins, use the [Frozen kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/ce3f2b7836239f92a49a72140aee6cde40ab8880/kits/SpaceWx-Bench-Frozen.zip) with `python run.py --out bounds --all-pairs` and inspect omni-bounds.csv, metric H. Match on year and unordered model pair. The earlier annual-update experiment uses different R1 inputs.

### Solar flux

flux.npz contains 981 paired issue dates, availability and per-date absolute errors in sfu. Columns are matched ridge, full ridge, three ridge + Surya seeds and Direct27. This single-band SUVI comparison uses five minutes for processing and 389 eligible training calls from 2,192. It differs from the 15-minute replay. Missing images use full ridge. Average losses across seeds, then dates. Subtract the unrounded Surya mean before rounding. The matched and history-only differences are +0.260 and -0.594 sfu.

### Storm alerts

For each annual fold, take the minimum over eight leads per method (median, tenth percentile, ridge, persistence). Lower scores indicate stronger storms. For a test minimum x, ecdfYYYY stores the number of quiet validation minima at or below x in that fold. With n quiet validation windows, the strict comparison x < sorted_scores[floor(n/20)] using zero-based indexing is equivalent to ecdfYYYY <= floor(n/20). Ties at the first excluded score stay out. The validation file reports the budget and archived count used. The rank representation lets the scorer apply this rule without shipping Dst readings.

alerts.npz stores 8,760 issue records in year order. Eligibility requires the latest reading above -50 nT. Quiet requires all eight verification targets above that threshold. The intersection has 7,523 windows. Nonzero event IDs mark calls before hourly onset whose next 24 hours include the first three-hour grid crossing. Notice is in hours. Take the earliest qualifying alert per storm. Zero in storm_notice.csv means no timely hit before onset. Retain 83 storms including nine without a verifiable crossing. Both Chronos-2 rules warn of 14 at least 12 hours ahead with ten in common. This replay uses frozen ranks and target masks, not a new model fit.

### Matched costs

The three storm banks are unchanged from the [warning kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/ce3f2b7836239f92a49a72140aee6cde40ab8880/kits/SpaceWx-Warnings.zip). The scorer uses intact Bulletin and History probabilities without provisional Dst. Alternate the ranked 24 h and 48 h validation lists, starting at 24 h. Resolve ties by the fixed date key and count each quiet target once. Fit 25 through 255 flags among 2,559 quiet validation targets. Freeze thresholds for testing. Each flagged quiet interval costs three hours. For each pooled test cost retain the largest budget per service and join on hours. The 35 rows are retrospective comparisons using overlapping events.

Positive deltas mean more coverage or earlier alerts for History. Mean notice uses only common hits. At 777 hours the validation budgets are 94 and 127 and coverage is 21 and 26. Across all matches History increases 12 h coverage in 27, strong-storm coverage in zero and mean notice in six.

### Provenance

The bundle contains derived scores and evaluation records from SpaceWx-Bench, including NOAA SWPC reports and solar flux, GOES SUVI, NASA OMNI, GFZ Kp and Kyoto provisional Dst evaluations. Provider observations and model weights are unnecessary for this scoring stage. Source terms and access instructions for upstream products are in [PROVIDERS.md](https://github.com/zubin-zhou/SpaceWx-Bench/blob/ce3f2b7836239f92a49a72140aee6cde40ab8880/PROVIDERS.md). Keep the ZIP and its checksum together to reproduce this version.

ZIP SHA-256: `8cdad17737b907ac4347104a2f9d6a51cee46fb45b9a9c73ea07b1faa8721e31`
