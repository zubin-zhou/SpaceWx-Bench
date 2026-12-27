# How much does it matter *which* updates go missing?

A 2025 geomagnetic forecaster normally saves 1.473 Brier points per thousand. Suppress up to 33 bulletins in one run and the forecaster still saves 0.597. Split the same budget into two runs and a feasible outage erases the gain. Adding up individual failures predicts a saving of 0.859 even then. The forecast, target dates, number of files allowed to fail and reference loss are unchanged. The backup path changes.

**What can you reuse?** Give the evaluator an issue schedule, ordered predictions sharing release IDs and a separate outcome file. It removes each missing report everywhere, replays the fallback policy and gives one set attaining the worst loss. An exact result applies to this calendar and these constraints only.

[Use your own data](GUIDE.md) · [Worked example](Start_here.ipynb) · [Interruption results](OUTAGES.md) · [Storm models and alerts](STORMS.md) · [Source credits](CREDIT.md)

## Start with a small example

From this folder use Python 3.11 and NumPy. The pinned wheel hashes cover x86-64 Linux and Windows. Open the generated HTML locally. The commands require fresh output paths.

```sh
python -m pip install --require-hashes -r requirements.txt
python portable.py example --cap 2 --segments 2 --out audit.json --html audit.html
python check_portable.py
```

For an offline copy download [the small tool](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/Forecast-Runs.zip) or [the research package](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Bench-Episodes.zip). The research package includes the historical inputs needed for the distributed comparisons. Extract it and run the next command in `experiments/episodes`. The same layout works in the repository. No GPU, account, remote service or new data is required.

```sh
python reproduce.py replay
```

This runs solver controls, recomputes two simultaneous interval families from 28-day statistics, checks released model weights, reconstructs the Kp and radio forecast ledgers and checks all outage and transfer decisions. It builds three-file examples in `replay/domains/kp` and `replay/domains/demand`. One uses probability forecasts, the other continuous values. Keep the attribution next to demand data.

```sh
python portable.py replay/domains/kp --loss brier --mode equal --cap 33 --segments 2 --html kp.html
python portable.py replay/domains/demand --cap 14 --segments 1 --html demand.html
```

For a shorter run use `python reproduce.py quick --storm-only`. The numerical checks use absolute tolerance 1e-7 across platforms and record output hashes. [Full storm refitting](STORMS.md) additionally requires the exact observational vintages and a separate training environment. We distribute parameters and block statistics, excluding the underlying Dst observations and individual scores.

## Evidence boundaries

The [study design](DESIGN.md), [policy rule](CHOICE.md), [interval condition](INTERVALS.md) and [demand sensitivity](DEMAND.md) distinguish planned comparisons, previously seen examples and follow-ups. This supplement expands the diagnostics available for the paper. It does not change any paper score, task definition or historical release. All results are retrospective. The data cannot establish actual delivery, the likelihood of an interruption, external adoption or future transfer.

**Contains BMRS data © Elexon Limited copyright and database right 2026.** [Licence for use of BMRS data](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/). Retain this acknowledgement, licence link and requirement in onward distributions. No endorsement is implied.
