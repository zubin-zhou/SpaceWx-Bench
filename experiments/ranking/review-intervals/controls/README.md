# Which rule settles first place with one more measurement?

[Follow-up design](design.md) · [Original experiment](../README.md) · Result tables

**A simple median rule ties the empirical rule on D3 at midnight.** The original width comparison uses forecasts only. Length and empirical mass also use observed errors. We therefore ran three controls with access to the same information. All six rules choose an hour before seeing the hidden values. Success requires that, after restoring its true value, each backup policy has a guaranteed winner regardless of all remaining missing values in the specified range.

| Task | Unresolved | Width | Unresolved width | Median margin | Separate lengths | Joint length | Empirical | Best possible |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| D3 at 00 UTC | 443 | 179 | 178 | 262 | 257 | 257 | 262 | 262 |
| D3 other 23 phases | 19,275 | 5,320 | 5,498 | 8,715 | 8,660 | 8,671 | 8,744 | 8,849 |
| D1 Wind | 1,189 | 149 | 150 | 296 | 160 | 164 | 297 | 298 |
| D2 Dst | 8,590 | 288 | 289 | 311 | 307 | 307 | 311 | 317 |

* **Unresolved width** discards policies that already have a winner when summing gap widths.
* **Median margin** provisionally sets the candidate to the median of all visible readings in the same panel and phase. For each policy, take the largest guaranteed margin of any entry against its nearest rival. Choose the candidate that maximizes the smaller of these two margins. Scoring uses the actual reading. The provisional value never enters a score.
* **Separate lengths** maximizes the sum of the fractions of the measurement range that settle each policy. Joint length maximizes the fraction that settles both at the same value. When only one policy was unresolved, the two choices agreed in all 9,819 cases across all specifications.
* **Best possible** is the ceiling with access to every hidden measurement, computed by trying each one.

At midnight 162 windows had one policy unresolved and 281 had both unresolved. Separate and joint length settled exactly the same windows. At other D3 phases, joint length gained 14 and lost three relative to separate lengths. Compared with the median control, it gained 36 and lost 80. Knowing a typical reading matters more here than integrating over the entire range. These comparisons support testing whether recovery could help. They do not establish one universally best selection rule.

The study reuses overlapping 7-day and 27-day masks, fixed forecasts and the full weights of the measured subset. On nonoverlapping starts within each duration, only 41 D3 midnight windows were unresolved. Width, joint length and median margin settled 20, 25 and 26. On D2 only one of 44 could be resolved with an actual reading. Reuse of observations, visible measurements after a mask and later forecast inputs makes these retrospective cases unsuitable as independent trials or live data collection tests.

## Reproduce

After the [original decision run](../README.md#reproduce), use its exact selections to compare the three controls. The first step needs a new output directory. The second reads the selection digest and checks the earlier rows. If necessary, supply the same `--cache` as in the original decision study.

```sh
python -B experiments/review-intervals/controls/run.py choose --run .replay/audit --decisions .replay/decisions --out .replay/controls
python -B experiments/review-intervals/controls/run.py score --run .replay/audit --decisions .replay/decisions --out .replay/controls
```

The checks reconstruct separate lengths from all crossings and the median selections with integer arithmetic for all 443 primary unresolved cases. The scorer verifies all 400 rows of previous counts. It also checks each selected reveal against the complete winners. `initially_unresolved_policies=0` denotes the combined result for one or two unresolved policies. No already-decided case counts as a gain. `days=0` pools both durations. `disjoint` chooses nonoverlapping starts separately for each duration.

To rebuild the figure, install Matplotlib and run the following command.

```sh
python -B experiments/review-intervals/plot.py --summary .replay/decisions/summary.csv --controls .replay/controls/summary.csv --out .replay/review-intervals
```
