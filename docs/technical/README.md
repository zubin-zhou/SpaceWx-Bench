# SpaceWx-Bench technical reference

[Read the technical reference](SpaceWx-Bench-Technical-Reference.pdf) · [Check the primary results](../../analysis/README.md) · [Input access](../ACCESS.md) · [Terms](../../SOURCES.md)

The paper gives the main comparisons and their supporting evidence in Appendices A–G. For current task scores and independent checks use the [paper tables](../../analysis/paper/README.md). This companion collects model configurations, alternative protocols, the search algorithms and additional evaluations. Choose a question to go directly to the relevant files.

| Paper | Question | Technical reference | Code and evidence |
| --- | --- | --- | --- |
| A | Which copies were available during fitting and at issue? | §1, p. 1 | [Edition controls](../../experiments/controls/README.md) · [Inputs and options](../../experiments/resource/) |
| B | Which models use the same history? | §2, p. 2 | [Model matrix](../../experiments/findings/matrix.csv) · [Settings](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/models/README.md) |
| C | What does the coverage rule remove? How much does imputation explain? | §3, p. 4 | [D2 joins](../../experiments/comparisons/external/README.md) · [D3 transfer](../../experiments/forecast-audit/README.md) |
| D | What changes if the fallback, validation threshold or fitted service changes? | §4, p. 5 and Table S1 | [R1 controls](../../analysis/matched/README.md) · [Joint calibration](../../experiments/unified/stability/README.md) |
| D–E | What if a hit has to cover the onset bin, or more runs are allowed? | §5, p. 8 and Table S2 | [Grid](../../experiments/unified/stability/out/summary.csv) · [Pair tracking](../../experiments/unified/stability/out/tracking.csv) · [Caps and notice](../../experiments/findings/sensitivity.csv) |
| E | Can weaker bounds certify the same comparisons? | §6, p. 10 | [Exact replay](../../experiments/certify/README.md) · [Cost records](../../experiments/unified/decision/out/efficiency.csv) |
| D–E | What happens when a service is chosen for a later window? | §7, p. 11 and Table S3 | [Selection](../../experiments/unified/decision/README.md) · [Time resampling](../../experiments/unified/time/README.md) |
| E | How do these rules transfer to radio flux, power demand and cyclone intensity? | §8, p. 12 and Table S4 | [Forecast links](../../experiments/findings/README.md) · [External evaluations](../../experiments/unified/README.md) · [Source records](https://github.com/zubin-zhou/SpaceWx-Bench/tree/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/external) |
| F | How can I enter a model or rerun an analysis? | §9, pp. 12–13 | [Starter](../../kits/SpaceWx-Bench-Start.zip) · [Examples](../START-HERE.md) · [Input checks](../../analysis/matched/README.md) |

## Read the comparisons on the correct calendar

* The three policies in the earlier technical study share a validation allowance. Their two test windows contain 64 and 40 storms. Combined gains 16 and loses 19 relative to Always Native. Against Bulletin it gains one and loses two. The Native fallback control in §4 switches routes on empty lists and therefore answers a different question.
* The 110 comparisons in the earlier study come from eleven services and two windows. Holding the dates fixed, the change from separate to shared losses raises the strict hit count from 13 to 28. Across time resamples, none of the 28 passes the 95% retention criterion. For the frozen fit, Table 8B reports 16 and 26 strict comparisons, respectively. See Table 23 for resampling. In the output files T1, T2 and T3 correspond to R1, R3 and R2.
* The selection example in §7 makes a new choice each February. Its 2026 evaluation excludes January and contains 33 storms. For the 40-storm comparison and file counts in Table 10 use [the full calendar](../../analysis/matched/results/r1_census.csv), with design up_to_two and metric U.
* The D6 adaptation in Table 18 uses 81 daily measurements without a bulletin. Its history, training target and validation choices differ from the primary model roster. Compare the [losses by lead](../../analysis/matched/results/d6_scores.csv) before pooling.

## Verify the printed values

Run these from the full checkout. The first command uses only the Python standard library. It reads the released tables, checks the matched D2 contrast and D6 means, checks the Linear comparator, assembles the sensitivity and time results, and verifies the provider rebuild receipts. The other two commands use Python 3.11 and NumPy 2.2.6.

~~~sh
python docs/technical/verify.py
python analysis/audit.py intervals
python analysis/audit.py matched
~~~

For a full replay from forecast options, choose a new output directory and keep its path the same for both commands.

~~~sh
python analysis/audit.py warnings --out ../warnings
python analysis/matched/replay.py ../warnings
~~~

For an independent ridge rebuild on D1–D3 follow the [provider workflow](../../analysis/matched/README.md). It requires matching input editions. The verification script checks archived numerical receipts and never downloads observations.

To build the technical reference, extract its source in a separate directory. Run pdfLaTeX, BibTeX and pdfLaTeX twice more on main. All formatting files are included. Hashes for the bundle and the verification script are in [SHA256SUMS](SHA256SUMS).
