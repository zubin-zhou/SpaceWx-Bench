# SpaceWx-Bench: Forecast Accuracy and Event Coverage in Space Weather Prediction

[Read the paper](SpaceWx-Bench-KDD-2027-preview.pdf) · [Overleaf source](SpaceWx-Bench-KDD-2027-Overleaf.zip) · [Download the offline starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/006b49f358875143b03e07696f58a4dd4efc78d1/kits/SpaceWx-Bench-Start.zip) · [Test your model](../START-HERE.md)

## Read the comparison

Table 1A gives the seven task calendars. Table 1B pairs six related resources with the questions tested here. Section 2.3 explains which cases enter each comparison, which forecasts were available and how the loss of a shared bulletin can affect several warnings for one storm.

## Reproduce the event comparison

From the extracted starter, paper source or repository root, run the first command with Python 3.11. The second recomputes paired intervals with NumPy 2.2.6.

~~~sh
python analysis/decisions/check.py
python analysis/decisions/check.py --intervals
~~~

Each model flagged 127 of 2,559 quiet validation targets. In the proxy replay, the outlook model covered 29 of 104 storms. Adding observations covered 38. Both warned of 63 distinct active intervals at least 12 hours before onset. The outlook had 34 repeats within storms and the model with observations had 25. The storm on 2 June 2025 accounts for eight of the nine fewer repeats. See [the individual storms](../analysis/decisions/storms.csv) and [the warning and Dst checks](../analysis/decisions/README.md).

At least a day before onset, the models cover 29 and 37 storms. At 48 hours both cover 13. Over both years, the lead for History ranges from 1 to 12 storms when both services lose the same bulletins, up to 5% in at most two runs per year. Table 20 compares these results with the original ceiling, which permits unequal validation use.

## Check the sensitivity results

Extract the [paper source](SpaceWx-Bench-KDD-2027-Overleaf.zip) and run **python checks/verify.py** there. The script counts actual notice from the event records and checks summary totals. The checks folder includes the eight file lists, the January 2026 calibration cutoff comparison, D3 coverage and a separate D6 paired comparison. Its README explains how to repeat the flux comparison with a benchmark checkout.

## Follow the evidence

| Paper | Starting point |
| --- | --- |
| Figures 1, 2 and 5 and Tables 5–6 | [Event counts, notice and daily contributions](../analysis/decisions/README.md) |
| Tables 1–3 and Figure 3 | [Forecast calendars and paired scores](../analysis/primary/DESIGN.md) and [evidence guide](../analysis/evidence/README.md) |
| Figure 4 | [Input changes across learners](../analysis/history/data/interaction.csv) |
| Table 4 | [Depth and timing on 24 Dst storms](../analysis/decisions/timing.csv) |
| Table 7 | [Comparisons under shared file loss](../analysis/history/data/methods.csv) |
| Table 8 | [Data retrieval, input versions and model access](../docs/ACCESS.md) |

To typeset the paper, import the source ZIP into Overleaf and select main.tex with pdfLaTeX and BibTeX. [Layout checks](layout.json) refer to the PDF linked above.
