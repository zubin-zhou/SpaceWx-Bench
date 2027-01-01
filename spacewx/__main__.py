"""SpaceWx-Bench command line."""

import argparse
import sys
from pathlib import Path

from .core import (
    SCALAR,
    TASKS,
    baseline,
    check,
    export,
    load_dataset,
    prepare,
    verify_protocol,
    task_key,
)


def main():
    if sys.version_info < (3, 11):
        sys.exit("Use Python 3.11 or newer for the SpaceWx-Bench CLI.")
    if sys.argv[1:2] == ["physical"]:
        from .physical import main as physical_main
        return physical_main(sys.argv[2:])
    if sys.argv[1:2] == ["reproduce"]:
        from .reproduce import main as reproduce_main
        return reproduce_main(sys.argv[2:])
    if sys.argv[1:2] == ["joint"]:
        from .joint import main as joint_main
        return joint_main(sys.argv[2:])
    if sys.argv[1:2] == ["warning"]:
        from .warning import main as warning_main
        return warning_main(sys.argv[2:])
    if sys.argv[1:2] == ["evaluate"]:
        from .forecast import main as evaluate_main

        return evaluate_main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] in ("splits", "develop", "export-splits"):
        from .development import main as dev_main

        return dev_main()
    if len(sys.argv) > 1 and sys.argv[1] in ("paper", "compare", "options", "replay"):
        from .paired.cli import main as paired_main

        return paired_main()
    p = argparse.ArgumentParser(
        description="SpaceWx-Bench 路 seven forecast tasks (D1-D7, KP is an alias for D7)",
        epilog="Paper IDs: python -m spacewx physical --help. All other commands use legacy IDs. For paper studies use reproduce --list. Start with evaluate D7 --out run. See evaluate --help for custom models. For R1/R3 use warning or joint --help. Also try splits, develop, export-splits, paper, compare, options or replay with --help.",
    )
    p.add_argument(
        "command", choices=["list", "stress", "prepare", "demo", "export", "score", "orbit"]
    )
    p.add_argument("task", nargs="?", type=task_key, choices=TASKS, metavar="D1-D7")
    p.add_argument("--calendar", type=Path, help="Existing local calendar for D1鈥揇3")
    p.add_argument(
        "--source", type=Path, help="Pinned Wind, OMNI2 or spacecraft folder for prepare"
    )
    p.add_argument("--out", type=Path, help="Fresh output directory")
    p.add_argument("--submission", type=Path, help="Folder of prediction CSV files for score")
    p.add_argument(
        "--lose",
        action="append",
        default=[],
        help="D6 demo only. Repeat a report hash to remove multiple releases.",
    )
    p.add_argument("--cap", type=int, default=33)
    p.add_argument("--segments", type=int, default=2)
    p.add_argument("--year", choices=["2025", "2026"], default="2025", help="D7 stress only")
    p.add_argument("--model", choices=["baseline", "alternative", "torch"], default="baseline")
    a = p.parse_args()
    from .models import alternative, torch_fit

    if a.model == "torch" and a.task not in SCALAR:
        p.error("Torch example requires D1, D2 or D3")
    fit = dict(baseline=baseline, alternative=alternative, torch=torch_fit)[a.model]
    if a.command == "list":
        for k in sorted(TASKS, key=lambda t: "D7" if t == "KP" else t):
            v = TASKS[k]
            if k in SCALAR:
                verify_protocol(k)
            print("D7 (KP)" if k == "KP" else k, "prepare locally" if k in SCALAR else "ready offline", v)
        return
    if not a.task or not a.out:
        p.error("Specify task and --out DIR")
    if a.out.exists():
        p.error("Use a new output directory")
    if a.lose and (a.command != "demo" or a.task != "D6"):
        p.error("--lose is for demo D6")
    if a.source and a.command != "prepare":
        p.error("--source is for prepare")
    if a.submission and a.command not in ("score", "orbit"):
        p.error("Use score or orbit")
    if a.command == "prepare":
        prepare(a.task, a.out, a.source)
        print("Ready. Use --calendar", a.out)
        return
    ds = load_dataset(a.task, a.calendar)
    if a.command == "stress":
        from .robust import stress

        report = stress(ds, a.out, fit=fit, cap=a.cap, segments=a.segments, year=a.year)
        print("Nominal", report["nominal"], "minimum", report["minimum"], report["unit"])
    if a.command == "export":
        export(ds, a.out)
    if a.command == "demo":
        folder = ds.predict(fit, a.out / "predictions", lost=a.lose)
        ds.evaluate(folder, a.out / "scores")
    if a.command == "score":
        check(a.submission, "Specify --submission DIR")
        ds.evaluate(a.submission, a.out)
    if a.command == "orbit":
        check(a.task == "D3", "orbit requires D3")
        from .orbit import audit

        if a.submission:
            ds.evaluate(a.submission, a.out / "scores")
        audit(ds.calendar, a.submission, a.out)
    print("Wrote", a.out)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, ImportError) as e:
        sys.exit(str(e))
