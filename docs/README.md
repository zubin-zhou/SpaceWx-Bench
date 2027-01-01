# SpaceWx-Bench guides

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

[Load data](../README.md#load-the-dataset) · [Evaluate a model](../README.md#evaluate-your-model) · [Reproduce results](../README.md#reproduce-the-paper) · [Extended workflows](../docs/WORKFLOWS.md)

**Frozen evaluation.** [Reproduction guide](FROZEN.md) · D7 and R1 use one pre-test risk fit per lead in both windows. The annual-update comparator is a sensitivity analysis.

For a first model, [download Quickstart](ML.md). Start at [the walkthrough](START-HERE.md) to reproduce a result, run a model or verify the local files. All commands use the repository root unless a guide specifies another folder.

| I want to… | Read |
|---|---|
| Reproduce storm depth, model choice and missing bulletins | [CPU replay and optional OMNI2 check](WARNINGS.md) |
| Choose a forecast target | [Seven tasks and three replays](TASKS.md) · [Reference scores](LEADERBOARD.md) |
| Understand the clock, labels and splits | [Data card](DATA_CARD.md) · [Training and evaluation](DATASETS.md) |
| Get the required observations | [D1–D3 access](ACCESS.md) · [Proxy inputs](../analysis/history/REBUILD.md) · [Provider terms](../SOURCES.md) |
| Enter a forecast model or CSV | [Forecast evaluation](EVALUATION.md) · [Examples](../examples/) |
| Follow a forecast into a warning | [D7 → R1](REPLAY.md) · [Matched validation comparison](../analysis/warnings/README.md) |
| Locate results by table or figure | [Paper map](../paper/README.md#locate-the-evidence) |
| Verify a version or share results | [Reproduction checklist](RELEASE.md) · [Contributor guide](../.github/CONTRIBUTING.md) |

[Physics comparisons](PHYSICS.md) cover simultaneous model selection, solar magnetic positions and arrival-time sensitivity.

## Repository layout

See [advanced commands and the old-to-new path map](../analysis/tools/README.md). Extracted kits keep their original paths.

| Workflow | Location | Purpose |
|---|---|---|
| Run | `wxbench.py`, `snapshot.py` | Score forecasts, replay decisions and prepare external observations |
| Develop | `ml/`, `examples/`, `spacewx/`, `tests/` | Train a model, adapt your own predictor and test integrations |
| Download | `kits/` | Standalone starter, training kit and frozen Wind and PSP inputs |
| Reproduce | `paper/`, `analysis/` | Published tables, figures, study code and saved results |
| Explore | `experiments/` | Supporting studies grouped by research question |

The [model and CSV guide](MODEL.md) and [provider guide](PROVIDER-GUIDE.md) cover advanced workflows. The original D1 through D6 notebooks are in [the notebook folder](../experiments/support/examples/notebooks/).

The research scripts `analysis/tools/adapter.py` and `analysis/tools/benchmark.py` support existing adapters. Use `replay.py` to verify the checkout. For everyday use, start with `wxbench.py`.

## Supporting research

The [CLI reference](START.md), [experiment index](EXPERIMENTS.md), [protocols](technical/README.md) and [full reproduction guide](REPRODUCE.md) cover additional comparisons. Use the [portable workspace](REPRODUCE.md#portable-workspace) for scripts that expect the original study layout. For routine use, the [starter](../kits/README.md) is sufficient.
