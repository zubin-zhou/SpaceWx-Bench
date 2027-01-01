"""Development-only selection. Preserve the frozen evaluation calendars."""

import argparse, csv, hashlib, io, json, zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from .core import task_key
from .core import HERE, SCALAR, TASKS, check, load_dataset, read, sha

HISTORY = "5e393fea9a65be99bd2772bc64a06c25b06aee48878db1b0409f63f3b0b55a01"
FIELDS = {
    "KP": ("native", "kp_thirds", "lead"),
    "D6": ("current", "forecast", "prior", "reserve", "lead_h"),
}
PROB = ("D4", "D5", "KP")


def digest(b):
    return hashlib.sha256(b).hexdigest()


def save(path, d):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(d, f, indent=2, sort_keys=True, allow_nan=False)


@dataclass(frozen=True)
class Partition:
    x: np.ndarray
    y: object
    weight: object
    issue: np.ndarray
    target: np.ndarray
    group: np.ndarray
    columns: tuple

    def __len__(self):
        return len(self.x)

    @property
    def mask(self):
        return np.isfinite(self.x)

    def __getitem__(self, i):
        item = {"x": np.nan_to_num(self.x[i], nan=0.0), "mask": np.isfinite(self.x[i]), "index": i}
        if self.y is not None:
            item.update(y=self.y[i], weight=self.weight[i])
        return item

    def loader(self, batch_size=64, shuffle=False, seed=0, **opts):
        """A standard torch DataLoader. Missing values are paired with a mask."""
        import torch

        check(not shuffle or self.y is not None, "Keep test order")
        return torch.utils.data.DataLoader(
            self,
            batch_size=batch_size,
            shuffle=shuffle,
            generator=torch.Generator().manual_seed(seed),
            **opts,
        )

    def audit(self):
        h = hashlib.sha256()
        for v in (self.issue, self.target, self.group, self.x, self.y, self.weight):
            if v is None:
                continue
            h.update(str((v.shape, v.dtype.str)).encode())
            h.update(v.tobytes())
        return dict(
            n=len(self),
            unique_targets=len(set(self.target)),
            groups=len(set(self.group)),
            issue_first=str(min(self.issue)),
            issue_last=str(max(self.issue)),
            target_first=str(min(self.target)),
            target_last=str(max(self.target)),
            missing=int((~self.mask).sum()),
            sha256=h.hexdigest(),
        )

    def export(self, path, fmt):
        arrays = dict(
            issue=self.issue,
            target=self.target,
            group=self.group,
            x=self.x,
            mask=self.mask,
            columns=np.array(self.columns),
        )
        if self.y is not None:
            arrays.update(y=self.y, weight=self.weight)
        if fmt == "npz":
            with path.open("xb") as f:
                np.savez_compressed(f, **arrays)
            return
        flat = {"issue_utc": self.issue, "target_utc": self.target, "group": self.group}
        for j, name in enumerate(self.columns):
            flat[name] = self.x[:, j]
            flat[name + "_valid"] = np.isfinite(self.x[:, j])
        if self.y is not None:
            flat.update(y=self.y, weight=self.weight)
        if fmt == "csv":
            with path.open("x", newline="", encoding="utf8") as f:
                w = csv.writer(f, lineterminator="\n")
                w.writerow(flat)
                w.writerows(zip(*flat.values(), strict=True))
        else:
            import pyarrow as pa
            import pyarrow.parquet as pq

            pq.write_table(pa.table(flat), path)


@dataclass(frozen=True)
class Split:
    task: str
    fold: str
    train: Partition
    val: Partition
    test: Partition
    excluded: dict
    policy: str

    def __post_init__(self):
        a, b, c = self.train, self.val, self.test
        check(c.y is None and c.weight is None, "Withhold test labels")
        for z in (a, b, c):
            check(
                len(z) and z.x.shape == (len(z), len(a.columns)) and z.columns == a.columns,
                "Feature mismatch",
            )
            check(len(set(zip(z.issue, z.target, z.group))) == len(z), "Repeated decision key")
            check(
                (z.issue < z.target).all() and not np.isinf(z.x).any(), "Invalid origin or feature"
            )
        for z in (a, b):
            check(
                np.isfinite(z.y).all() and np.isclose(z.weight.sum(), 1) and (z.weight > 0).all(),
                "Labels or weights",
            )
        check(
            max(a.target) < min(b.issue) and max(b.target) < min(c.issue), "Chronological overlap"
        )
        if self.task == "D3":
            check(
                not (
                    set(a.group) & set(b.group)
                    or set(a.group) & set(c.group)
                    or set(b.group) & set(c.group)
                ),
                "Orbit overlap",
            )

    def audit(self):
        obj = dict(
            task=self.task,
            fold=self.fold,
            policy=self.policy,
            excluded=self.excluded,
            columns=self.train.columns,
        )
        for part in ("train", "val", "test"):
            x = getattr(self, part)
            obj[part] = x.audit()
            if self.task in PROB and x.y is not None:
                obj[part]["positive_rows"] = int(x.y.sum())
        return obj

    def export(self, out, fmt="npz"):
        check(fmt in ("npz", "csv", "parquet"), "Expected npz, csv or parquet")
        out = Path(out)
        out.mkdir(parents=True)
        for part in ("train", "val", "test"):
            getattr(self, part).export(out / (part + "." + fmt), fmt)
        save(
            out / "manifest.json",
            dict(**self.audit(), files={p.name: sha(p) for p in out.iterdir()}),
        )


def iso(a):
    return np.char.add(np.datetime_as_string(a, unit="s"), "Z")


def scalar(ds):
    for source, stream in ds.folds():
        t = source.issue_utc
        end = t + np.timedelta64(source.lead_hours, "h")
        groups = list(dict.fromkeys(source.group))
        orbit = ds.task == "D3"
        key = source.task if orbit else source.fold
        if orbit:
            check(len(groups) >= 2, "At least two source orbits required")
            valid = np.isin(source.group, groups[-((len(groups) + 4) // 5) :])
        else:
            valid = t.astype("datetime64[Y]") == np.datetime64(str(int(key) - 1), "Y")
        check(valid.any(), "No validation slice")
        cutoff = min(t[valid])
        train = (~valid) & (end + np.timedelta64(2, "h") < cutoff - np.timedelta64(25, "h"))
        if not orbit:
            inner = np.datetime64(str(int(key) - 2) + "-12-05T00")
            train &= end + np.timedelta64(2, "h") < inner
        check(train.any(), "No earlier training observations")
        cols = tuple(f"{v}_lag{h}" for h in range(25, 1, -1) for v in source.channels)

        def subset(take):
            weights = source.weight[take].astype(float)
            return Partition(
                source.x[take].reshape(take.sum(), -1),
                source.y[take],
                weights / weights.sum(),
                iso(t[take]),
                iso(end[take]),
                source.group[take],
                cols,
            )

        items = list(stream)
        test = Partition(
            np.stack([r.x.ravel() for r in items]),
            None,
            None,
            np.array([r.issue_utc for r in items]),
            np.array([r.target_utc for r in items]),
            np.array([r.group for r in items]),
            cols,
        )
        yield Split(
            ds.task,
            key,
            subset(train),
            subset(valid),
            test,
            dict(embargo=int(sum(~(valid | train)))),
            (
                "last ceil(20%) source orbits"
                if orbit
                else "prior issue year / inner cutoff " + str(inner)
            )
            + " / outer cutoff "
            + source.fit_cutoff_utc,
        )


def history():
    with zipfile.ZipFile(HERE / "data/history.zip") as z:
        b = z.read("history.csv")
    check(digest(b) == HISTORY, "Changed D6 development data")
    return list(csv.DictReader(io.StringIO(b.decode())))


def bulletin(ds):
    task = ds.task
    rows = history() if task == "D6" else read(task, "train")
    test = list(next(ds.folds())[1])
    clocks = task in ("D4", "D5")
    date = "decision_utc" if clocks else "issue_utc"
    label = "flux" if task == "D6" else "event"
    cols = FIELDS.get(task, ("value_0", "value_1", "value_2", "value_3", "cycle", "modified_5"))

    def features(r):
        if clocks:
            for i in range(4):
                if r[f"value_{i}"]:
                    check(
                        i <= int(r["cycle"]) and "" < r[f"ready_{i}_utc"] <= r[date],
                        "Future report",
                    )
        if task == "KP" and r["kp_thirds"]:
            check(
                "" < r["slot_utc"] <= r[date] and "" < r["printed_utc"] <= r[date],
                "Future Kp input",
            )
        return [
            float(r["clock"] == "modified_5") if k == "modified_5" else float(r[k] or "nan")
            for k in cols
        ]

    def subset(items, labeled=True):
        group = lambda r: (
            r["clock"] + "/" + r["cycle"] if clocks else r["lead" if task == "KP" else "lead_h"]
        )
        return Partition(
            np.array([features(r) for r in items]),
            np.array([float(r[label]) for r in items]) if labeled else None,
            np.full(len(items), 1 / len(items)) if labeled else None,
            np.array([r[date] for r in items]),
            np.array([r["target_utc"] for r in items]),
            np.array([group(r) for r in items]),
            cols,
        )

    year = "2021" if task == "D6" else "2024"
    freeze = year + "-02-01T00:00:00Z"
    first_test = min(r[date] for r in test)
    train = []
    val = []
    excluded = Counter()
    if task == "KP":
        archive = {}
        for r in read("D4", "train"):
            item = (r["label_copy_utc"], r["event"])
            check(archive.setdefault(r["target_utc"], item) == item, "Inconsistent Kp label")
        for r in rows:
            check(archive[r["target_utc"]][1] == r["event"], "Different Kp histories")
    for r in rows:
        t = r["target_utc"]
        if not r[label]:
            excluded["unknown_label"] += 1
            continue
        if t < year + "-01-01":
            dest, when = train, freeze
        elif t >= year + "-02-04" and r[date] >= freeze:
            dest, when = val, first_test
        else:
            excluded["gap"] += 1
            continue
        ready = archive[t][0] if task == "KP" else r["label_copy_utc"]
        if ready >= when:
            excluded["late_label"] += 1
            continue
        check(t < ready < when, "Label unavailable at selection cutoff")
        dest.append(r)
    return Split(
        task,
        "fixed",
        subset(train),
        subset(val),
        subset(test, False),
        dict(excluded),
        "train targets before "
        + year
        + "-01-01 / label freeze "
        + freeze
        + " / validation targets from "
        + year
        + "-02-04",
    )


def splits(ds):
    if ds.task in SCALAR:
        yield from scalar(ds)
    else:
        yield bulletin(ds)


def choose(ds, fold):
    if ds.task in SCALAR:
        check(
            fold is not None, "Name a fold or iterate dataset.splits() for all years or directions"
        )
    for s in splits(ds):
        if fold is None or s.fold == str(fold):
            return s
    raise ValueError("Unknown fold for " + ds.task)


def main():
    import sys

    command = sys.argv[1]
    p = argparse.ArgumentParser(prog="spacewx " + command)
    p.add_argument("task", type=task_key, choices=TASKS)
    p.add_argument("--calendar", type=Path)
    if command != "splits":
        p.add_argument("--out", type=Path, required=True)
    if command == "export-splits":
        p.add_argument("--format", choices=("npz", "csv", "parquet"), default="npz")
        p.add_argument("--fold")
    args = p.parse_args(sys.argv[2:])
    ds = load_dataset(args.task, args.calendar)
    if command == "develop":
        from .selection import develop

        for item in develop(ds, args.out):
            print(item["fold"], item["chosen"], item["criterion"], item["validation"])
        print("Held-out scores:", args.out / "scores")
        return
    parts = ds.splits()
    if command == "export-splits":
        if args.fold is not None:
            parts = [ds.split(args.fold)]
        args.out.mkdir(parents=True)
    for s in parts:
        print(
            s.task,
            s.fold,
            "train",
            len(s.train),
            "val",
            len(s.val),
            "test",
            len(s.test),
            "excluded",
            s.excluded,
        )
        if command == "export-splits":
            s.export(args.out / s.fold, args.format)
