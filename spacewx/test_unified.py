"""Regression check for indexed folds. See docs/UNIFIED.md."""

import argparse
import csv
from dataclasses import replace
from pathlib import Path

import numpy as np

from . import iter_folds, load_dataset, open_task
from .core import ROOT, SCALAR, check
from .selection import develop


def verify(task, calendar, assets, reference):
    internal = "KP" if task == "D7" else task
    legacy = load_dataset(internal, calendar)
    kwargs = {"calendar": calendar}
    if task in ("D5", "D6"):
        kwargs.update(modalities=("base", "suvi"), assets=assets)
    for old, new in zip(legacy.splits(), iter_folds(task, **kwargs), strict=True):
        r = reference[internal, new.fold]
        check(
            new.task == task
            and old.fold == new.fold
            and old.policy == new.policy
            and old.excluded == new.excluded,
            "Fold metadata",
        )
        ids = set()
        for name in ("train", "val", "test"):
            a, b = getattr(old, name), getattr(new, name)
            check(len(b) == int(r[name]) and a.columns == b.columns, "shape")
            check(len(set(b.target)) == int(r[name + "_targets"]), "targets")
            for k in ("x", "y", "mask", "weight", "issue", "target", "group"):
                x, y = getattr(a, k), getattr(b, k)
                if x is None:
                    check(y is None, "test exposure")
                else:
                    check(x.dtype == y.dtype, k)
                    np.testing.assert_array_equal(x, y)
            check(ids.isdisjoint(b.sample_id), "split overlap")
            ids.update(b.sample_id)
            check(len(ids) > 0 and len(set(b.sample_id)) == len(b), "keys")
            check(("y" in b[0]) == (name != "test"), "label policy")
            check(sum(1 for _ in b.index_rows()) == len(b), "index")
            cols = [k for block in b.modality_columns.values() for k in block]
            check(sorted(cols) == list(range(len(b.columns))), "feature index")
            check(
                next(b.modality_rows())["sample_id"] == b.sample_id[0], "modality key"
            )
            if b.suvi_index is not None:
                for g in ["header/2"] if task == "D5" else ["21", "45", "69"]:
                    take = b.group == g
                    check(take.any(), g)
                    check(
                        int(b.suvi_mask[take].sum())
                        == {
                            "header/2": (351, 297, 591),
                            "21": (389, 660, 968),
                            "45": (388, 660, 968),
                            "69": (387, 660, 968),
                        }[g][("train", "val", "test").index(name)],
                        "tile coverage",
                    )
                    print(
                        task,
                        name,
                        g,
                        "eligible",
                        int(b.suvi_mask[take].sum()),
                        "of",
                        int(take.sum()),
                    )
                if task == "D5":
                    check(not b.suvi_mask[b.group != "header/2"].any(), "D5 protocol")
                hit = int(np.flatnonzero(b.suvi_mask)[0])
                check(
                    len(b.image_frames(hit)) == 3
                    and b[hit]["suvi"].shape == (3, 32, 32),
                    "SUVI",
                )
                miss = int(np.flatnonzero(~b.suvi_mask)[0])
                check(not b[miss]["suvi"].any() and not b.image_frames(miss), "missing")
        print(task, new.fold, "identical", len(ids), flush=True)
        yield replace(new, task=internal)


def run(calendars=None, assets=None, out=None):
    with (ROOT / "experiments/resource/manifest.csv").open() as f:
        ref = {(r["task"], r["fold"]): r for r in csv.DictReader(f)}
    for t in (["D1", "D2", "D3"] if calendars else []) + ["D4", "D5", "D6", "D7"]:
        cal = calendars / t if t in SCALAR else None
        folds = list(verify(t, cal, assets, ref))
        key = "KP" if t == "D7" else t
        check([x.fold for x in folds] == [n for k, n in ref if k == key], "fold order")
        if out:
            ds = load_dataset(key, cal)

            class Indexed:
                task = key
                evaluate = ds.evaluate

                def splits(self, partitions=folds):
                    return iter(partitions)

            records = develop(Indexed(), out / key)
            for row in records:
                r = ref[key, row["fold"]]
                check(row["chosen"] == r["choice"], "model selection")
    check(open_task("KP").task == "D7", "alias")
    for task, opts in [
        ("D2", {}),
        ("D4", {"fold": "x"}),
        ("D1", {"fold": "2023", "modalities": ["suvi", "base"]}),
        ("D7", {"download": True}),
    ]:
        try:
            open_task(task, **opts)
        except ValueError:
            continue
        raise AssertionError("Invalid request accepted")
    print("All requested folds passed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ["calendars", "assets", "out"]:
        p.add_argument("--" + k, type=Path)
    run(**vars(p.parse_args()))
