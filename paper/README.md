# SpaceWx-Bench: Forecast Accuracy and Event Coverage in Space Weather Prediction

[Read the paper](SpaceWx-Bench-KDD-2027-preview.pdf) · [Overleaf source](SpaceWx-Bench-KDD-2027-Overleaf.zip) · [Download the offline starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/006b49f358875143b03e07696f58a4dd4efc78d1/kits/SpaceWx-Bench-Start.zip) · [Test your model](../START-HERE.md)

## Reproduce the event comparison

From the extracted starter, paper source or repository root, run the first command with Python 3.11. The second recomputes paired intervals with NumPy 2.2.6.

~~~sh
python analysis/decisions/check.py
python analysis/decisions/check.py --intervals
~~~

Each model flagged 127 of 2,559 quiet validation targets. In the proxy replay, the outlook model covered 29 of 104 storms. Adding observations covered 38. Both warned of 63 distinct active intervals at least 12 hours before onset. The outlook had 34 repeats within storms and the model with observations had 25. The storm on 2 June 2025 accounts for eight of the nine fewer repeats. See [the individual storms](../analysis/decisions/storms.csv) and [the warning and Dst checks](../analysis/decisions/README.md).

At 48 hours of actual notice both models covered 13 storms. The separate common-ceiling comparison allows unequal validation use and gives 23 and 38 hits. Table 6 shows what changes with the input product and a later fit.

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
