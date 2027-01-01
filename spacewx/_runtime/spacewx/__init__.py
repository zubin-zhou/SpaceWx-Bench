"""Local forecasts on the pinned SpaceWx-Bench calendars. Public API."""

from .core import TASKS, baseline, evaluate, export, load_dataset, predict, prepare

__all__ = [
    "TASKS",
    "baseline",
    "evaluate",
    "export",
    "run_forecast",
    "iter_folds",
    "load_dataset",
    "load_split",
    "open_task",
    "predict",
    "prepare",
    "sample",
]


def run_forecast(task, out, **kwargs):
    """Select on validation and score, or rescore a prediction directory."""
    from .forecast import run_forecast as run

    return run(task, out, **kwargs)


def sample(task):
    """Tiny artificial D1–D3 arrays for testing code. They cannot be scored."""
    from .practice import artificial

    return artificial(task.upper())


def load_split(task, calendar=None, *, fold=None):
    """Load one development fold. Specify the fold when there are several."""
    return load_dataset(task, calendar).split(fold)


def open_task(
    task, *, fold=None, calendar=None, modalities=("base",), assets=None, download=False
):
    """Return one indexed Train/Val/Test split without contacting providers."""
    from .unified import open_task as load

    return load(
        task,
        fold=fold,
        calendar=calendar,
        modalities=modalities,
        assets=assets,
        download=download,
    )


def iter_folds(
    task, *, calendar=None, modalities=("base",), assets=None, download=False
):
    """Iterate indexed Train/Val/Test splits in the official order."""
    from .unified import iter_folds as load

    return load(
        task, calendar=calendar, modalities=modalities, assets=assets, download=download
    )
