# What changes a forecast comparison?

[Try the starter](../../docs/START-HERE.md) · [Task definitions](../../docs/TASKS.md) · [Methods and reruns](code/README.md)

From the repository root, run `python analysis/tools/benchmark.py tables --out tables` and `python experiments/findings/check.py`. Both use only the standard library. The former reconstructs 102 displayed scores in 13 rows with a source index. The latter checks the comparisons below. Use a fresh directory for output.

## Forecast quality

[Full comparison](matrix.csv) · [Individual fits and aggregates](scores.csv) · [Paired differences](contrasts.csv) · [Annual scores](annual.csv) · [Flux comparisons](solar_hac.csv)

Read columns within their input group. The history ridge and frozen models see the same target history. The task models can use other variables. Direct27 and Direct81 extend the radio history. The channel_attention and patch controls are separate from iTransformer and PatchTST. A blank means unavailable. Model families have different training regimes. These are retrospective comparisons with previously seen test results.

## What a file changes

[Three deletion policies](links.csv) · [Pairs](link_pairs.csv) · [Examples](witness.csv) · [All allowed budgets up to 49 files](exact.csv)

In a seven-service extension to R3, a missing current report gives 100 sfu. If only a previous observation is missing, row deletion incorrectly retains it. Linked replay selects the registered alternative. The terminal control instead discards the entire call. For two runs of 24 and 25 files in either order, 10,715 of 287,840 placements change the top service between row and linked scoring. This is a fraction of specified placements. The default four-service R3 comparison is separate.

## Warning decisions

[Per-pair bounds](pairs.csv) · [Thresholds](calibration.csv) · [Matched allocations](matched.csv) · [Archive differences](archive.csv) · [Alert costs](costs.csv) · [Switch points](frontier.csv)

Positive margins favor a. Divide by den. Endpoints refer to zero-based file indices within the relevant task and period in [the file calendar](../unified/matrix/out/files.csv). Sign zero includes ties and cases that change direction. A missing IEM slot relative to NCEI records an archive difference. It gives no evidence of a failed delivery. The alternative schedules in matched.csv preserve each service's count of validation negatives alerted at either lead. They change the allocation across leads.

The two partial test windows share fitted models. The 110 R1 comparisons reuse events. The [earlier windows](history_summary.csv) evaluate fixed rules. The [power scenarios](power.csv) condition on independent discordant signs. They cannot establish the cause of unstable rankings.
