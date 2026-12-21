# Which single measurement could decide first place?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Plan before computing the new decisions](design.md) · [Worked example](../../support/examples/shared-verification/README.md#which-one-could-settle-both-rankings) · Published counts · [Try your own forecasts](../../support/reproduce/CALENDAR.md#prioritize-missing-verifications)

Suppose a forecast comparison has several missing measurements. Someone can check a single record. **Is there any possible reading that would settle the winner under each of two fallback policies?** If so, which record should they look for? The answer can differ from the choice that removes the most uncertainty about numerical gaps.

## The test

For each policy and proposed winner, take each rival's mean squared error minus the proposed winner's. Its lower bound with all missing measurements free inside a box is L. Write the unknown measurement at time h on a −1 to 1 scale, with coefficient v in this gap. Once we recover a reading z at h the lower bound is `L + |v| + vz`. All other missing values remain free. The result is exact because the squared target terms cancel.

For the two nominated winners require all their advantages to exceed 10⁻⁹ in squared units for every completion. Each condition cuts an interval of z. Intersect them at the **same reading**, then take the union over pairs of winners. If the union is empty at every target, no choice or value can settle both rankings with one verification under those assumptions. This is a stronger requirement than a winner being [possible under some completion](../../generalization/time-transfer/README.md).

* **Length** picks the target with the largest fraction of its range that settles both rankings. This is optimal for a uniform reference over possible values.
* **Visible distribution** picks the target whose union contains the largest fraction of readings visible outside this window. Ties use length, total width reduction and then time.
* **Width** selects by the [total reduction of marginal gap widths](../../generalization/time-transfer/review/README.md). The first two rules have access to observed errors outside the outage. Width uses no verification values. The reference fractions are diagnostics, with no claim to approximate actual recovery probabilities.

## Results

[Controls with the same information](controls/README.md) test whether a simpler rule suffices. At D3 midnight, using the visible median to select an hour settles all 262 attainable cases, matching the visible distribution and exceeding length by five. Separate and joint lengths settle the same 257.

Hide the measurements in each 7- or 27-day window, retaining the original forecasts, histories and weights. A new decision means both policies have guaranteed winners after restoring one real value and at least one policy lacked a guarantee before restoration. Count every start separately.

| Panel | Windows | Unresolved | Impossible with one | Best after seeing values | Width | Length | Visible distribution |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D3 at midnight | 3,308 | 443 | 136 | 262 | 179 | 257 | 262 |
| D3 other 23 UTC phases | 91,882 | 19,275 | 7,614 | 8,849 | 5,320 | 8,671 | 8,744 |
| D1 Wind | 1,342 | 1,189 | 581 | 298 | 149 | 164 | 297 |
| D2 Dst | 17,520 | 8,590 | 7,476 | 317 | 288 | 307 | 311 |

!At midnight, 307 of 443 unresolved outages could be settled in principle and only 262 using the actual values. Selecting with the visible median or distribution settles all 262. The share resolved differs across tasks.

The right panel divides by all initially unresolved windows, including those where no single reading could help. In the 443 unresolved midnight windows, single-target decisions are possible for some reading in 307 and for some **actual** reading in only 262. Length succeeds in 78 windows missed by width and loses none. Against the stronger 400-only width baseline (196), the corresponding counts are 61 and zero. At other D3 hours the length rule gains 2,851 and loses 12 against that baseline. Its gains need not transfer to another sample.

**Dependence and sensitivity.** Windows, phases and source forecasts overlap. Taking disjoint windows separately within each duration leaves 41 unresolved midnight D3 windows. Width, length and the visible distribution settle 20, 25 and 26. With disjoint starts on D2 only one of 44 unresolved windows can be settled using its actual readings, and all three methods find it. D1 and D2 use sensitivity ranges [0,100] and [−600,200] nT. Doubling the endpoints changes D1 length gains from 164 to 112, with 259 gains from the visible distribution out of 260 attainable. Neither field cap is a physical guarantee. Forecast inputs may retain information about a hidden reading. This tests missing verification, with no simulation of input outages.

**Actual gaps.** Of the 100 full D3 schedules, 23 already have both winners. In 61 no single target could settle both even at the most favorable value. Only 16 have some possible reading that would work, covering 40 distinct Solar Orbiter hours. Neither genuine Wind specification permits such a gain. Actual observations could be missing altogether. A [parent archive screen](support/README.md) stopped at a duplicate-epoch conflict. A separate time index finds a time stamp in just one of the 40 candidate hours. No missing benchmark label is restored.

## Reproduce

After the [CPU workflow](../../support/reproduce/VERIFY.md) run this command with the same Python 3.11 environment. The study itself requires no additional downloads.

```sh
python -B experiments/review-intervals/run.py --run .replay/audit --out .replay/decisions --reference experiments/review-intervals/reference.json
```

Use `--cache` if you stored the raw input cache elsewhere. Start with an unused output directory. The example and unit tests run separately with NumPy. The figure uses Matplotlib.

* `choose.py` seals the selection arrays before scoring. It reads visible gaps outside the masked block, with separate prefix and suffix sums. The check removes or poisons hidden values in 1,038 probes. The detailed files ending in `-local.npz` stay local.
* `score.py` restores each of 5,853,191 candidate measurements directly and checks the interval prediction. It cross-checks 768 previous result rows. The counts include sensitivity specifications and multiple uses of the same reading.
* `verify.py` rescales the stored binary64 values and group weights into integers and tests the strict inequalities by cross-multiplication. It checks the structural classification for all masked and genuinely incomplete schedules. It also verifies the two new selection rules exactly at all unresolved midnight and genuine cases, with the specified numerical tie tolerance.
* `by-phase.csv` and `summary.csv` separate overlap checks, duration, phase and box specification. `days=0` pools both durations. `natural.csv` reports what could change with genuine gaps. In a schedule already settled the fraction column is blank. In an unresolved schedule zero means no measurement can settle both rankings by itself.
