# SpaceWx-Bench: Forecast Accuracy and Event Coverage in Space Weather Prediction

[Read the paper](SpaceWx-Bench-KDD-2027-preview.pdf) · [Overleaf source](SpaceWx-Bench-KDD-2027-Overleaf.zip) · [Download the offline starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/949575ba6c07824bf58f1dbea486401847a1023f/kits/SpaceWx-Bench-Start.zip) · [Test your model](../START-HERE.md)

## Trace the first warning

Figure 2 connects the seven forecast tasks to storm warnings, flare alerts and flux updates. Tables 5 and 7 on pages 6 and 7 separate event coverage from sensitivity to missing files. Page 8 shows how to score your own forecasts.

From the starter or a checkout, run the first command with standard Python 3.11. It reads decision records and summarizes the stored bounds. The second command independently solves the two-run problem with NumPy 2.2.6.

~~~sh
python wxbench.py coverage
python wxbench.py coverage --solve
~~~

In the extracted Overleaf package use **python analysis/decisions/coverage.py** with the same optional **--solve** flag. See [file definitions and settings](../analysis/decisions/README.md). To check the separate paired intervals run **python analysis/decisions/check.py --intervals**.

| Question | Comparison | Expected output |
|---|---|---|
| Which events received notice? | Bulletin and History at 127 negative validation targets each | 63 timely intervals each, 29 → 38 events |
| Where did coverage change? | The [104 events](../analysis/decisions/storms.csv) grouped by [duration and intensity](../analysis/decisions/coverage/episodes.csv) | 20 → 30 short events, 9 → 8 longer events |
| Can a common outage remove the lead? | Same dates, up to 5% of bulletins in two runs per year | 1 to 12 more events for History |
| What if the dates carry different weights? | Recompute the lower bound in 999 paired 27-day block draws | 987 positive margins intact, 199 strictly positive under every allowed loss |

The matched replay uses archived operational observations as a proxy. With strict thresholds the same models cover 23 and 38 events. With retrospective OMNI inputs and matched validation use they cover 22 and 16. The separate **storm** tutorial tests an alternative fallback. The count of 199 measures stability across date weights. It cannot tell us how often a real outage occurs.

## Check the sensitivity results

Extract the [paper source](SpaceWx-Bench-KDD-2027-Overleaf.zip) and run **python checks/verify.py** there. The script counts actual notice from the event records and checks summary totals. The checks folder includes the eight file lists, the January 2026 calibration cutoff comparison, D3 coverage and a separate D6 paired comparison. Its README explains how to repeat the flux comparison with a benchmark checkout.

## Follow the evidence

| Paper | Starting point |
| --- | --- |
| Figures 1, 2 and 5 and Tables 5–6 | [Event counts, notice and daily contributions](../analysis/decisions/README.md) |
| Tables 1–3 and Figure 3 | [Forecast calendars and paired scores](../analysis/primary/DESIGN.md) and [evidence guide](../analysis/evidence/README.md) |
| Figure 4 | [Input changes across learners](../analysis/history/data/interaction.csv) |
| Table 4 | [Depth and timing on 24 Dst storms](../analysis/decisions/timing.csv) |
| Table 7A | [Recompute matched bounds](../analysis/decisions/coverage.py) and [inspect stored extrema](../analysis/decisions/coverage/bounds.csv) |
| Table 7B | [Comparisons under shared file loss](../analysis/history/data/methods.csv) |
| Table 8 | [Data retrieval, input versions and model access](../docs/ACCESS.md) |

To typeset the paper, import the source ZIP into Overleaf and select main.tex with pdfLaTeX and BibTeX. [Layout checks](layout.json) refer to the PDF linked above.
