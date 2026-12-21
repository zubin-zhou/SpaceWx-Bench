# Can one late report change all the scores?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

A solar bulletin contains today's measurement and forecasts for three days. A method uses the report at three leads. If a sensitivity test removes that report to overturn one comparison and needs the very same report on time to overturn another, the combined explanation cannot have happened.

**Try to overturn ten gains by half their original size.** On this calendar every gain can be overturned that far separately. A single delivery history cannot do it. The example takes just five public CSVs and the Python standard library. It explains why the link between a prediction and its source file matters even when the scores are known.

Small offline kit · All settings · [Submit predictions](PARTICIPANT.md) · [Numbers and limits](EVIDENCE.md) · [Rebuild and extend](REPLAY.md) · [Data credits](SOURCES.md)

## See the contradiction without an optimizer

Extract the small kit to a short writable path. Leave `data/inputs.zip` closed. In the extracted root use CPython 3.11.

~~~sh
python -IBS audit/why.py data/inputs.zip
~~~

1. At a 23 UTC decision allow at most 3,542 seconds of extra delay per report. Each comparison subtracts the error without a field from the error with that field. Negative means the field helped. A missed report gives both rules the same backup, so their error difference on that date becomes zero.
2. **Separate histories.** To hurt a comparison as much as possible, keep the positive differences and zero out the negative ones. For the least reversible of the ten comparisons the opposite gap reaches 55.75% of the original magnitude.
3. **One history.** Just consider the three leads of the observation-history regression H. Sum their differences *before* deciding whether their report should be late. On 404 decision dates the contributions include both signs. The largest possible sum of the three reversed mean gaps is 2.01894 sfu. To cross half in all three requires more than 2.22545. This already rules out all ten.

This example concerns recorded forecasts on fixed dates. The level of delay comes from the printed issue clock. The conflict survives the retained verification alternatives, but some time-block omissions remove it. A 50% threshold describes the geometry of this example. It has no prescribed operational meaning.

## Run the full comparison

Use fresh output directories. The second command installs two hash-locked dependencies into your active environment. An offline wheelhouse also works.

~~~sh
python -IBS audit/run.py data quick
python -m pip install --require-hashes --only-binary=:all: -r audit/requirements.txt
python -IB audit/run.py data numerical --mode replay
~~~

| Question | Start here |
| --- | --- |
| How many late files suffice? | `quick/matched/comparison.csv` compares uniform delays, continuous interruptions, separate and joint budgets. |
| How far could the gaps move? | `quick/size/limits.csv` gives feasible and certified limits, including panels where separate checks suffice. |
| Does the result survive a new composition of dates? | `numerical/sensitivity/omissions.csv` and `numerical/stability/bands.csv` retain failures. |
| Can I rebuild the joint intervals without original physical measurements? | `numerical/intervals/stress.csv` rebuilds all 174 positions at both block widths from sums and counts. |
| Can I score my own method? | The [paired bulletin example](PARTICIPANT.md) starts from version-specific features and ends with checked budgets. |

For a source checkout, replace `audit/` by `experiments/audit/` and `data` by the matching `companions/audit/data` in main. The programs use the adjacent `joint` directory. Nothing is fetched at run time.

**Scope.** Use standard paired scores for one fixed set of predictions. Use this benchmark when testing a change to an information set, an available backup, a shared outcome or a shared delivery history. The results are retrospective. This is an exploratory extension with no new training or time period. A timestamp proxy cannot establish end-user receipt.
