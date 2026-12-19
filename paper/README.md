# SpaceWx-Bench: Evaluating Space Weather Forecasts from Input Data to Storm Warnings

[Paper](SpaceWx-Bench-KDD-2027-preview.pdf) · [Overleaf](SpaceWx-Bench-KDD-2027-Overleaf.zip) · [Starter ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/08b9f71e7b86513715f8ad1c87a9c1062ffaf0c7/kits/SpaceWx-Bench-Start.zip) · [Pinned analysis](https://github.com/zubin-zhou/SpaceWx-Bench/tree/08b9f71e7b86513715f8ad1c87a9c1062ffaf0c7/analysis) · [Submit your forecasts](../EVALUATION.md) · [Source terms](../SOURCES.md)

## Check a result

The paper source, offline starter and checkout all support the five checks below. Start at the root of any of them with Python 3.11 and NumPy 2.2.6.

~~~sh
python analysis/audit.py
python analysis/audit.py intervals
python analysis/audit.py matched
python analysis/evidence/check.py
python analysis/history/check.py
~~~

| Paper | Evidence and expected result |
|---|---|
| Tables 1–3, Figures 2–3 | [Model comparisons](../analysis/evidence/README.md) cover 87 scores. The paired tests distinguish 24 of 70 common-feature and 263 of 585 open comparisons within tasks. |
| Figure 1, Table 4, Table 16 | [The June event](../analysis/evidence/example.csv) compares the two archival policies. The one-field logistic reference fits only the primary lead. [Ridge and logistic additions](../analysis/evidence/effects.csv) pool both leads in training. |
| Figures 4–5, Table 15 | Five [input effects](../analysis/history/data/interaction.csv) differ across models after adjustment. Inspect [storm minima](../analysis/evidence/event_scores.csv) separately from mean error. |
| Figure 6, Tables 5–6 | [History and warnings](../analysis/history/README.md) gives a guided comparison. Against proxy Bulletin, ridge History adds 17 storms and loses two, with 123 additional false hours. [The event records](../analysis/history/data/notice.csv) include both products and the original scalar control. |
| Tables 7–8 | [Attainable margins](../analysis/history/data/linked_bounds.csv) on the fixed dates and [method comparisons](../analysis/history/data/methods.csv) for the separate 11-service study. |
| Section 8 | [Evaluate a model](../REPLAY.md). The archival bulletin example follows the effect of switching the fallback and selecting both thresholds again. |
| Figure 7 and Appendices A–F | [Probability bins](../analysis/matched/results/r1_bins.csv) and [technical reference](../docs/technical/README.md). The appendix gives derivations and provider verification receipts. |

## Rebuild decisions from the original forecast options

Use the full checkout for these commands. Choose a fresh output location and keep it for the second command.

~~~sh
python analysis/audit.py warnings --out ../warnings
python analysis/matched/replay.py ../warnings
python docs/technical/verify.py
~~~

The first two commands reconstruct the three services, count file sets and replay selected endpoints. The third checks the archived technical results. [Rebuilding from source observations](../analysis/history/REBUILD.md) requires the registered inputs. See the [input workflow](../analysis/matched/README.md) for D1–D3. The [layout check](layout.json) covers this PDF.
