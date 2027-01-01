"""One entry point for registered forecast scoring. No warning calibration here."""

import argparse
from pathlib import Path
import runpy

from .core import check, load_dataset, task_key
from .selection import develop
from .unified import iter_folds


def run_forecast(task, out, *, models=None, submission=None, calendar=None,
                 suvi=False, assets=None):
    """Run a mapping of candidate names to fit(train) factories or score CSVs."""
    out = Path(out)
    check(not out.exists(), "Choose a fresh --out directory")
    ds = load_dataset(task, calendar)
    check(assets is None or suvi, "Use --assets with --suvi")
    if submission is not None:
        check(models is None and not suvi, "Submit predictions without model options")
        folder = Path(submission)
        check(folder.is_dir(), "Pass the predictions directory, not a single CSV")
        ds.evaluate(folder, out / "scores")
    else:
        if models is not None:
            check(isinstance(models, dict) and models and all(
                isinstance(k, str) and k and callable(v) for k, v in models.items()
            ), "Expected candidates(task) to return {name: fit}")
        check(not suvi or models is not None, "Supply an image-aware model with --suvi")
        splits = iter_folds(task, calendar=calendar, assets=assets,
                            modalities=("base", "suvi") if suvi else ("base",))
        develop(ds, out, models, splits=splits)
    return out / "scores"


def main(argv):
    parser = argparse.ArgumentParser(
        prog="spacewx evaluate",
        description="Score forecasts on all folds. Default: validation-selected ridge.",
        epilog="D1-D3 require --calendar. For D7, KP.csv keeps the historical name.",
    )
    parser.add_argument("task", choices=[f"D{i}" for i in range(1, 8)] + ["KP"],
                        type=str.upper)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--calendar", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--model", type=Path, help="Trusted Python file defining candidates(task)")
    source.add_argument("--submission", type=Path, help="Prediction directory from export or evaluate")
    parser.add_argument("--suvi", action="store_true", help="Expose image tiles to D5/D6 adapters")
    parser.add_argument("--assets", type=Path, help="Local Images kit for --suvi")
    args = parser.parse_args(argv)
    task = "D7" if task_key(args.task) == "KP" else args.task
    try:
        models = None
        if args.model is not None:
            check(args.model.is_file() and args.model.suffix == ".py", "Provide a trusted .py adapter")
            factory = runpy.run_path(str(args.model)).get("candidates")
            check(callable(factory), "Adapter must define candidates(task)")
            models = factory(task)
            check(models is not None, "Adapter returned no candidates")
        scores = run_forecast(task, args.out, models=models, submission=args.submission,
                              calendar=args.calendar, suvi=args.suvi, assets=args.assets)
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc))
    print(task, "forecast scores:", scores / "scores.csv" if (scores / "scores.csv").exists() else scores)
