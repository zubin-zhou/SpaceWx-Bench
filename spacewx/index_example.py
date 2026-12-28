"""Read indexed data, optionally exporting private CSV indices. Run with -m."""

import argparse
from pathlib import Path

from . import iter_folds


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", nargs="?", default="D5")
    p.add_argument(
        "--calendar", type=Path, help="Existing D1, D2 or D3 calendar directory"
    )
    p.add_argument(
        "--suvi", action="store_true", help="Include registered D5 or D6 image groups"
    )
    p.add_argument("--out", type=Path, help="New private directory for index CSVs")
    args = p.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    mods = ("base", "suvi") if args.suvi else ("base",)
    for ds in iter_folds(args.task, calendar=args.calendar, modalities=mods):
        for part in (ds.train, ds.val, ds.test):
            print(
                ds.task,
                ds.fold,
                part.split,
                part.x.shape,
                "labelled" if part.y is not None else "unlabelled",
            )
            if args.suvi:
                print(
                    "  tiles",
                    part.suvi_mask.sum(),
                    "of",
                    (part.suvi_index != -2).sum(),
                    "in protocol",
                )
            if args.out:
                folder = args.out / ds.task / ds.fold / part.split
                folder.mkdir(parents=True)
                part.write_index(folder / "decisions.csv")
                part.write_index(folder / "modalities.csv", modalities=True)
        print("First test key", ds.test[0]["sample_id"])


if __name__ == "__main__":
    main()
