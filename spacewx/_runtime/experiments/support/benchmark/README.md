# SpaceWx-Bench scoring protocol

[Six tasks and target definitions](../../decisions/START.md) · [Calendar and submission commands](../reproduce/CALENDAR.md) · [Bulletin tasks](../reproduce/UPDATES.md) · [Shared reports](../scoring/SCORING.md)

Use the fixed issue roster for each task. Keep the fallback when an input is unavailable. Record the number of targets with verification separately. Compare two submissions on the same schedule and disclose changes in the scoring population.

- [D1 and D3 issue calendars](issue_grid/README.md)
- [D2 storm forecast roster](dst_grid/README.md)
- [Example classifier and bulletin](../../decisions/README.md)
- [Public data and provider terms](../../../SOURCES.md)

## Score a new model

Use the [submission workflow](../reproduce/CALENDAR.md#submit-a-forecast). Start with a blank issue template. Keep the issue time and target time fixed when attaching predictions.

## Compare two models

Use the [paired comparison](../examples/compare-d3/README.md) and report how many predictions share measured outcomes. Preserve the same fallback when comparing policies.

### D3 multi-horizon comparison

Use [both transfer directions](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/time-transfer/README.md). Check that each target and its input history lie on the same orbit. The [distance audit](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/alerts/METHODS.md) holds the fitted mapping fixed when comparing readings.
