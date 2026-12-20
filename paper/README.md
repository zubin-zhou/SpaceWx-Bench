# SpaceWx-Bench: Forecast Accuracy and Event Coverage in Space Weather Prediction

[Read the paper](SpaceWx-Bench-KDD-2027-preview.pdf) · [Overleaf source](SpaceWx-Bench-KDD-2027-Overleaf.zip) · [Download the offline starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/03692b34eee3be981f3fe6afce4c00f8667d9d65/kits/SpaceWx-Bench-Start.zip) · [Test your model](../START-HERE.md)

## Check a new predictor

Run **python wxbench.py trial --omni --out ../demo** in the starter with NumPy 2.2.6. For the main proxy comparison use **python wxbench.py trial --source ../inputs --out ../proxy** with the [registered files and dependencies](../analysis/warnings/README.md). Both runs verify five outputs against a reversed CSV. Open verified.json for the files attaining the minimum. The proxy run also checks the reversal to 28 versus 26.

## Trace the first warning

Figure 2 follows four forecast calls from two bulletin slots to one storm. [Figure data and scripts](../analysis/tradeoffs/README.md) cover all five figures. Run **python analysis/tradeoffs/check.py** from the checkout or the extracted paper source for the four-learner comparison. Tables 5 and 7 on pages 6 and 7 separate event coverage from sensitivity to missing files. Page 8 shows how to score your own forecasts.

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
| Does the exact validation count decide the gain? | 126, 127 and 128 negative targets | History gains 6, 9 and 9 storms |
| Which new warnings persist? | Shift readings back two or four hours, with and without adaptation | Seven of twelve gains persist throughout. All four paired intervals include zero. |
| Can a common outage remove the lead? | Same dates, up to 5% of bulletins in two runs per year | 1 to 12 more events for History |
| Can the lead reverse at the same file cap? | Allow four runs per year | A shared outage gives 28 versus 26 events |
| Which alert rule earns the largest credit? | Compare the four fixed policies with silence, at equal credit per event | Silence below 1,077/38 hours and History above it |
| What if the dates carry different weights? | Recompute the lower bound in 999 paired 27-day block draws | 987 positive margins intact, 199 strictly positive under every allowed loss |

The matched replay uses archived operational observations as a proxy. With strict thresholds the same models cover 23 and 38 events. With retrospective OMNI inputs and matched validation use they cover 22 and 16. The separate **storm** tutorial tests an alternative fallback. The count of 199 measures stability across date weights. It cannot tell us how often a real outage occurs.

## Follow an event across the alert rules

Use Python 3.11 and NumPy 2.2.6 in a checkout, the starter or the extracted paper source. Use new output names.

~~~sh
python analysis/warnings/tradeoff.py --out ../curve
python analysis/warnings/decision.py --out ../choices
python analysis/warnings/stress.py --out ../bounds.csv
~~~

Open **../curve/report.html** locally to inspect each service at 231 validation allowances. Expand the event list to see what happens when measurements arrive late. The CSV tables give both test windows and pointwise intervals. The next command compares four services with issuing no warnings. The last solves Table 7A on the original dates and 999 paired draws for each run limit.

For an independent tally using standard Python, run **python checks/recount_curve.py** from the paper source. To enter your own model, use the [matched replay guide](https://github.com/zubin-zhou/SpaceWx-Bench/tree/03692b34eee3be981f3fe6afce4c00f8667d9d65/analysis/warnings). The starter supports Python models and CSV submissions with packaged OMNI probabilities. Only fitting the proxy model requires 154 registered inputs locally.

## Check the sensitivity results

Extract the [paper source](SpaceWx-Bench-KDD-2027-Overleaf.zip) and run **python checks/verify.py** there. The script counts actual notice from the event records and checks summary totals. The checks folder includes the eight file lists, the January 2026 calibration cutoff comparison, D3 coverage and a separate D6 paired comparison. Its README explains how to repeat the flux comparison with a benchmark checkout.

## Use your own predictor

Run these commands from the extracted starter. The Python example and its CSV repeat should agree. The example covers 23 storms at 894 false hours, against 22 and 846 for Bulletin on the same retrospective inputs. In changes.csv, inspect notice times before and after losing one common list that minimizes the event difference. See endpoints.csv for those file IDs.

~~~sh
python wxbench.py matched --omni --model analysis/warnings/example.py --out ../example --stress
python wxbench.py matched --omni --csv ../example/options.csv --out ../csv --stress
~~~

## Follow the evidence

| Paper | Starting point |
| --- | --- |
| Figure 5 and Appendix D | [Four learners](../analysis/tradeoffs/README.md) and [ridge coverage, cost and delayed inputs](../analysis/warnings/README.md#explore-the-main-result-offline) |
| Figures 1 and 2 and Tables 5–6 | [Event counts, notice and daily contributions](../analysis/decisions/README.md) |
| Tables 1–3 and Figure 3 | [Forecast calendars and paired scores](../analysis/primary/DESIGN.md) and [evidence guide](../analysis/evidence/README.md) |
| Figure 4 | [Input changes across learners](../analysis/history/data/interaction.csv) |
| Table 4 | [Depth and timing on 24 Dst storms](../analysis/decisions/timing.csv) |
| Table 7A | [Recompute matched bounds](../analysis/decisions/coverage.py) and [compare all three outage designs](../analysis/warnings/README.md) |
| Table 7B | [Comparisons under shared file loss](../analysis/history/data/methods.csv) |
| Table 8 | [Data retrieval, input versions and model access](../docs/ACCESS.md) |

To typeset the paper, import the source ZIP into Overleaf and select main.tex with pdfLaTeX and BibTeX. [Layout checks](layout.json) refer to the PDF linked above.
