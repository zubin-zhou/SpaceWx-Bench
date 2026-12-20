# SpaceWx-Bench: Evaluating Space Weather Forecasts from Input Data to Storm Warnings

[Paper](SpaceWx-Bench-KDD-2027-preview.pdf) · [Overleaf](SpaceWx-Bench-KDD-2027-Overleaf.zip) · [Starter ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/4739f19063047c54f11fb9e952ec521a73766fa9/kits/SpaceWx-Bench-Start.zip) · [Pinned analysis](https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/analysis) · [Submit your forecasts](../EVALUATION.md) · [Source terms](../SOURCES.md)

## Trace a storm

Run **python analysis/history/replay.py --out storms** with Python 3.11 from the extracted starter, the Overleaf source or the checkout. Open **storms/index.html** to inspect all 104 events. Compare four fixed services. At 8.2 hours of credit per hit, History ties Bulletin. At 18 hours it ties the service with both additions. The latter crossing is the price of seven extra hits for 126 more false hours. The comparison excludes a service that never alerts. The [guide](../analysis/history/README.md) distinguishes replaying published records from fitting the underlying models.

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
| Figure 1 | On 21 April 2025, History gave 48 hours of notice. [Event records](../analysis/history/data/event_effects.csv) show 12 of its 17 gains gave over a day of notice. |
| Tables 4 and 16 | The one-field logistic reference fits only the primary lead. [Ridge and logistic additions](../analysis/evidence/effects.csv) pool both leads in training. |
| Figures 4–5, Table 15 | Five [input effects](../analysis/history/data/interaction.csv) differ across models after adjustment. Inspect [storm minima](../analysis/evidence/event_scores.csv) separately from mean error. |
| Figure 6, Tables 5–6 | [History and warnings](../analysis/history/README.md) explains the decision curves. See [service totals](../analysis/history/data/services.csv) for all four proxy options and [coverage by lead](../analysis/history/data/lead_decomposition.csv) for overlap. Against proxy Bulletin, ridge History adds 17 storms and loses two. It covers ten more storms at 48 hours, three more at 24 hours and repeats two fewer detections. The cost rises by 123 false hours. [The event records](../analysis/history/data/notice.csv) include both products and the original scalar control. |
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
