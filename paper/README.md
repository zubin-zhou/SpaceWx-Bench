# SpaceWx-Bench: Evaluating Space Weather Forecasts from Input Data to Storm Warnings

[Paper](SpaceWx-Bench-KDD-2027-preview.pdf) · [Overleaf](SpaceWx-Bench-KDD-2027-Overleaf.zip) · [Starter ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/f626d22454c2cfdda1f650af598f34505afcb1c2/kits/SpaceWx-Bench-Start.zip) · [Pinned analysis](https://github.com/zubin-zhou/SpaceWx-Bench/tree/f626d22454c2cfdda1f650af598f34505afcb1c2/analysis) · [Submit your forecasts](../EVALUATION.md) · [Source terms](../SOURCES.md)

## Check a result

The paper source, offline starter and checkout all support the four checks below. Start at the root of any of them with Python 3.11 and NumPy 2.2.6.

~~~sh
python analysis/audit.py
python analysis/audit.py intervals
python analysis/audit.py matched
python analysis/evidence/check.py
~~~

| Paper | Evidence and expected result |
|---|---|
| Tables 1–3, Figure 2 | [Model comparisons](../analysis/evidence/README.md) cover 87 scores. At the primary block lengths, 24 of 70 common-feature and 263 of 585 open pairs are distinguishable within tasks. |
| Figure 1, Figure 3, Table 4 | [Forecasts](../analysis/evidence/forecast.csv) use both leads in fitting. The one-field logistic reference in Table 4 fits the primary lead only. Compare the [two directions of fusion](../analysis/evidence/effects.csv). |
| Figure 4, Tables 5–6 | [Storm onset records](../analysis/evidence/onsets.csv). Against Measurements, Fusion adds 16 detections and loses 19. Against Bulletin it adds one and loses two. |
| Figures 5–6, Table 15 | [Storm minima](../analysis/evidence/event_scores.csv) and [13 input changes](../analysis/evidence/inputs.csv). Seven help both models, five move them in opposite directions and one hurts both. |
| Table 7, Section 7 | [Counts](../analysis/matched/results/r1_census.csv), [strict orders and file IDs](../analysis/evidence/strict.csv), [time sensitivity](../analysis/evidence/orders.csv). The Linear vs Tabular comparison in 2026 narrows from [−1, 9] to [1, 6] hits. |
| Table 8, Section 8 | [Submission workflow](../EVALUATION.md). The worked example uses its own thresholds and imputes missing outlooks. Compare 24-hour loss with two-lead warning value. |
| Figure 7 and Appendices A–F | [Probability bins](../analysis/matched/results/r1_bins.csv) and [technical reference](../docs/technical/README.md). The appendix gives derivations and provider verification receipts. |

## Rebuild decisions from the original forecast options

Use the full checkout for these commands. Choose a fresh output location and keep it for the second command.

~~~sh
python analysis/audit.py warnings --out ../warnings
python analysis/matched/replay.py ../warnings
python docs/technical/verify.py
~~~

The first two commands reconstruct the three services, count file sets and replay selected endpoints. The third checks the archived appendix tables. See the [input workflow](../analysis/matched/README.md) for D1–D3. The [layout check](layout.json) covers this PDF.
