# Paper results at a glance

[Choose a ZIP and install dependencies](ML.md). Run each command from its own extracted folder with a fresh output directory. Paths below are relative to that folder. Linked tables are stored evidence in the repository.

| Paper | Run or inspect | Where to check |
|---|---|---|
| Tables 1–3, 23 and Figure 3 | Frozen `python run.py --out results --all-pairs` | results/roster/summary.csv and [scores](../analysis/frozen/primary.csv). Expanded 580/1190 pairs, initial 263/585 |
| Figures 1–2 and Tables 6–8, 18 | Same Frozen command | results/events.csv, policy.csv, limits.csv and paired.csv under results. Bulletin/History cover 29/30 storms at 1080/897 false hours |
| Tables 7 and 18, no Dst | Same run, results/r1_no_dst/ | policy.csv and comparison.csv. 29/26 at 1077/777 hours. Change in margin −4 storms, interval [−10, 2] |
| Table 18, no Dst at 2, 4 and 6 h | [R1 Wind](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-R1-Wind.zip) · `python run.py --out results` | summary.csv, events.csv and contrasts.csv. History covers 26, 27 and 27 storms with 777, 840 and 900 false hours. |
| D3 and control refits | Offline `python run.py` | results/D3/run/primary.csv and results/R1/policy.csv |
| Table 3, Figure 4, Tables 26 and 27, Appendices I and J | [Physics](PHYSICS.md) · `python run.py --out results` | 44 retained, R2 change −0.580 sfu, 96 wind endpoints |
| Figure 7 and Table 4 | Inspect [input gains](../analysis/history/data/interaction.csv) and [timing](../analysis/decisions/timing.csv) | Historical studies |
| Figure 5 and Table 7 | Starter `python wxbench.py tradeoff --out ../curve` | Compare with Frozen checks/curves.csv |
| Figure 6, Tables 24–25 and S3 | Images `python run.py --out results` | results/table24-replay.log and results/score/scores.json. For SUVI refits and bounds see [additional requirements](FROZEN.md) |
| Table S1 | Same Images run | results/c2/scores.json. Historical C2 diagnostic from fixed features, no raw frame reconstruction |

Frozen checks saved predictions. Offline refits the Dst-free control from hourly data. The original R1 and D2 retain retrospective Dst. [Source reconstruction](ACCESS.md) · [Further appendix checks](../paper/README.md)
