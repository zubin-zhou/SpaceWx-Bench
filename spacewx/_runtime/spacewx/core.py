"""Fit by fold, issue without labels, then score on the complete schedule."""

import csv
from functools import cached_property
import hashlib
import io
import json
import math
import statistics
import subprocess
import sys
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from numbers import Real
from pathlib import Path
from types import MappingProxyType

HERE = Path(__file__).resolve().parent
ROOT = HERE / "_runtime" if (HERE / "_runtime").is_dir() else HERE.parent
SUPPORT = ROOT / "experiments/support" if (ROOT / "experiments/support/benchmark").is_dir() else ROOT
PINS = json.loads((HERE / "data/pins.json").read_bytes())
TASKS = {
    "KP": "Upstream risk + bulletin, Kp >= 5, header clock, 24/48 h",
    "D1": "Wind field (nT), 72 h",
    "D2": "Dst (nT), 24 h",
    "D3": "Cross-mission radial speed (km/s), 24 h",
    "D4": "P(Kp >= 5) for a 3 h interval",
    "D5": "P(X1+ peak day)",
    "D6": "US 23 UTC F10.7 (sfu), 21/45/69 h",
}
SCALAR = {
    "D1": ["wind-field-grid"],
    "D2": ["dst-grid"],
    "D3": ["psp-to-solo-grid", "solo-to-psp-grid"],
}
KEYS = {
    "KP": "issue_utc target_utc lead".split(),
    "D4": "task period clock cycle scheduled_utc decision_utc target_utc".split(),
    "D6": "issue_utc target_utc lead_h".split(),
}
KEYS["D5"] = KEYS["D4"]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def read(task, split):
    f = HERE / "data" / (task + ".zip")
    check(sha(f) == PINS[task], "Input checksum mismatch: " + task)
    with zipfile.ZipFile(f) as z:
        return list(csv.DictReader(io.StringIO(z.read(split + ".csv").decode()), strict=True))


def write(path, rows, fields=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="") as file:
        w = csv.DictWriter(file, fieldnames=fields or list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def call(*args):
    subprocess.run([sys.executable, "-Bs", *map(str, args)], check=True)


def verify_protocol(task):
    folder = {"D1": "issue_grid", "D2": "dst_grid", "D3": "issue_grid/d3"}[task]
    f = SUPPORT / "benchmark" / folder / "protocol.md"
    check(
        f.exists() and sha(f) == PINS[task + "_protocol"],
        "Frozen protocol missing or changed: " + str(f),
    )


def prepare(task, folder, source=None):
    """Reconstruct a single scalar task. Provider files stay local."""
    check(task in SCALAR, "D4–D6 and KP are already prepared. Use demo or export.")
    verify_protocol(task)
    folder = Path(folder).resolve()
    check(
        not folder.exists(),
        "Choose a new calendar directory, or reuse the old one with --calendar",
    )
    opts = []
    if source:
        src = Path(source).resolve()
        check(src.is_dir(), "Missing directory: " + str(src))
        if task == "D1":
            check(
                src.name == "wind" or (src / "wind").is_dir(),
                "Point --source to a folder named wind, or its parent",
            )
        if task == "D2":
            bad = [
                f for f, h in PINS["omni"].items() if not (src / f).is_file() or sha(src / f) != h
            ]
            check(not bad, "Missing or changed OMNI2 files: " + ", ".join(bad))
        opts = [dict(D1="--wind", D2="--omni", D3="--spacecraft")[task], src]
    import importlib.util

    missing = [
        x
        for x in ["numpy", "pandas", "scipy", "sklearn", "xarray"]
        if importlib.util.find_spec(x) is None
    ]
    check(
        not missing,
        "Install the scalar dependencies from docs/requirements-scalar.txt. Missing: " + ", ".join(missing),
    )
    call(
        SUPPORT / "reproduce/run_calendar.py",
        "replay",
        "--dataset",
        task,
        "--example",
        "--run",
        folder,
        *opts,
    )
    call(
        SUPPORT / "reproduce/check_calendar.py",
        "--dataset",
        task,
        "--run",
        folder,
        "--out",
        folder / "checked.json",
    )
    if task == "D3":
        from .orbit import audit

        audit(folder)
    return load_dataset(task, folder)


@dataclass(frozen=True)
class Dataset:
    task: str
    calendar: object = None

    def splits(self):
        """Yield isolated development partitions for each evaluation fold."""
        from .development import splits

        return splits(self)

    def split(self, fold=None):
        from .development import choose

        return choose(self, fold)

    @property
    def train(self):
        return self._single.train

    @property
    def val(self):
        return self._single.val

    @property
    def test(self):
        return self._single.test

    @cached_property
    def _single(self):
        return self.split()

    def folds(self):
        if self.task in SCALAR:
            sys.path.insert(0, str(SUPPORT / "benchmark"))
            from folds import folds

            for name in SCALAR[self.task]:
                yield from folds(self.calendar / "folds", name)
        else:
            train = [] if self.task == "D6" else read(self.task, "train")
            rows = read(self.task, "test")
            if self.task == "D6":
                for r in rows:
                    if r["report"]:
                        r["reserve"] = ""
            yield tuple(map(MappingProxyType, train)), map(MappingProxyType, rows)

    def predict(self, fit, out, **kwargs):
        return predict(self, fit, out, **kwargs)

    def evaluate(self, folder, out, **kwargs):
        return evaluate(self, folder, out, **kwargs)


def task_key(task):
    return "KP" if task.upper() == "D7" else task.upper()


def load_dataset(task, calendar=None):
    task = task_key(task)
    check(task in TASKS, "Choose D1 through D7 (KP aliases D7)")
    if task in SCALAR:
        verify_protocol(task)
        check(
            calendar and (Path(calendar) / "folds/folds.json").is_file(),
            "Prepare this task with the public CLI, then pass --calendar with that output directory",
        )
        return Dataset(task, Path(calendar).resolve())
    check(not calendar, "Packaged tasks have a fixed calendar")
    return Dataset(task)


def baseline(train):
    """Return one callable per fold. D6 uses a fixed rule without fitting."""
    if hasattr(train, "x"):
        sys.path.insert(0, str(SUPPORT / "examples/fit"))
        from train import fit

        return fit(train)
    if not train:

        def direction(row):
            if not row["report"]:
                return float(row["reserve"])
            x, f = float(row["current"]), float(row["forecast"])
            shift = x - float(row["prior"]) if row["prior"] else 0
            d = shift * (f - x)
            return f if d > 0 else x if d < 0 else (f + x) / 2

        return direction
    if "native" in train[0]:

        def blend(row):
            native = float(row["native"])
            return (native + int(int(row["kp_thirds"]) >= 15)) / 2 if row["kp_thirds"] else native

        return blend
    seen = {r["target_utc"]: float(r["event"]) for r in train if r["event"]}
    rate = statistics.mean(seen.values())

    def latest(row):
        for i in range(int(row["cycle"]), -1, -1):
            if row["value_" + str(i)]:
                check(row["ready_" + str(i) + "_utc"] <= row["decision_utc"], "Late input")
                v = float(row["value_" + str(i)])
                return float(v >= 5) if row["task"] == "D4" else v
        return rate

    return latest


def export(ds, out):
    out = Path(out)
    out.mkdir(parents=True)
    if ds.task in SCALAR:
        import numpy as np

        for train, stream in ds.folds():
            rows = list(stream)
            key = train.task + "-" + train.fold
            x = np.stack([r.x for r in rows])
            np.savez_compressed(
                out / (key + ".npz"),
                train_x=train.x,
                train_mask=np.isfinite(train.x),
                train_y=train.y,
                train_time=train.issue_utc,
                train_group=train.group,
                train_weight=train.weight,
                channels=train.channels,
                cutoff=train.fit_cutoff_utc,
                test_x=x,
                test_mask=np.isfinite(x),
                issue=[r.issue_utc for r in rows],
                target=[r.target_utc for r in rows],
                group=[r.group for r in rows],
            )
        for name in SCALAR[ds.task]:
            (out / (name + ".csv")).write_bytes(
                (SUPPORT / "benchmark/origins" / (name + ".csv")).read_bytes()
            )
    else:
        if ds.task != "D6":
            write(out / "train.csv", read(ds.task, "train"))
        test = read(ds.task, "test")
        if ds.task == "D6":
            for r in test:
                if r["report"]:
                    r["reserve"] = ""
        write(out / "test.csv", test)
        write(
            out / (ds.task + ".csv"),
            [{k: r[k] for k in KEYS[ds.task]} for r in test],
            KEYS[ds.task] + ["prediction"],
        )


def number(task, v):
    check(
        isinstance(v, Real) and not isinstance(v, bool) and math.isfinite(v),
        "Expected finite prediction",
    )
    check(v >= 0 if task == "D6" else 0 <= v <= 1, "Outside prediction range")
    return float(v)


def predict(ds, fit, out, lost=()):
    out = Path(out)
    out.mkdir(parents=True)
    task = ds.task
    lost = set(lost)
    check(not lost or task == "D6", "Only D6 supports release removal here")
    if task in SCALAR:
        sys.path.insert(0, str(SUPPORT / "benchmark"))
        from folds import predict as issue

        for name in SCALAR[task]:
            issue(ds.calendar / "folds", name, fit, out / (name + ".csv"))
    else:
        train, stream = next(ds.folds())
        model = fit(train)
        answer = []
        if task == "D6":
            roster = {r["report"] for r in read(task, "test") if r["report"]}
            check(lost <= roster, "Unknown release")
        for r in stream:
            if task == "D6":
                if r["report"]:
                    r = MappingProxyType(dict(r, reserve=""))
                if r["report"] in lost:
                    r = MappingProxyType(
                        dict(
                            r,
                            report="",
                            current="",
                            forecast="",
                            prior="",
                            prior_id="",
                            reserve="",
                        )
                    )
                elif r["prior_id"] in lost:
                    r = MappingProxyType(
                        dict(r, prior="", prior_id="", reserve="" if r["report"] else "100")
                    )
                # If current release is down, neither service can use its backup fields.
                # The common emergency prediction is sealed independently as a fixed constant.
                v = 100.0 if not r["reserve"] and not r["report"] else number(task, model(r))
            else:
                v = number(task, model(r))
            answer.append({**{k: r[k] for k in KEYS[task]}, "prediction": v})
        write(out / (task + ".csv"), answer)
    files = {p.name: sha(p) for p in sorted(out.glob("*.csv"))}
    (out / "seal.json").write_text(
        json.dumps(dict(task=task, lost=sorted(lost), files=files), indent=2)
    )
    return out


def evaluate(ds, folder, out, lost=()):
    folder = Path(folder)
    out = Path(out)
    task = ds.task
    pin = folder / "seal.json"
    missing = set(lost)
    if pin.exists():
        meta = json.loads(pin.read_bytes())
        check(
            task == meta["task"]
            and meta["files"] == {p.name: sha(p) for p in sorted(folder.glob("*.csv"))},
            "Sealed predictions changed",
        )
        if missing:
            check(missing == set(meta["lost"]), "Different loss list")
        missing = set(meta["lost"])
    check(not missing or task == "D6", "Loss list is only defined for D6")
    check(not missing or pin.exists(), "Use predict with lost=... to recompute solar inputs")
    if task in SCALAR:
        out.mkdir(parents=True)
        for name in SCALAR[task]:
            call(
                SUPPORT / "reproduce/run_calendar.py",
                "score",
                "--run",
                ds.calendar,
                "--task",
                name,
                "--csv",
                folder / (name + ".csv"),
                "--partial",
                "--out",
                out / (name + ".json"),
            )
        return out
    test = read(task, "test")
    keys = KEYS[task]
    file = folder / (task + ".csv")
    content = file.read_bytes()
    lines = csv.reader(io.StringIO(content.decode("utf-8-sig")), strict=True)
    check(next(lines, None) == keys + ["prediction"], "Wrong header")
    values = []
    for i, r in enumerate(test, 2):
        line = next(lines, [])
        check(line[:-1] == [r[k] for k in keys], f"Missing, duplicate or shifted row {i}")
        values.append(number(task, float(line[-1])))
    check(next(lines, None) is None, "Extra test row")
    lookup = {r["target_utc"]: r for r in read(task, "verify")}
    panels = defaultdict(list)
    scores = []
    for r, v in zip(test, values):
        obs = lookup[r["target_utc"]]
        if task == "D6":
            if r["report"] in missing:
                check(v == 100, "Emergency prediction changed")
            if obs["flux"]:
                ref = (
                    100
                    if r["report"] in missing
                    else float(r["current"] or (100 if r["prior_id"] in missing else r["reserve"]))
                )
                y = float(obs["flux"])
                panels[r["lead_h"]].append((abs(v - y), abs(ref - y)))
        else:
            for label in obs:
                if label == "target_utc":
                    continue
                key = (
                    (r["issue_utc"][:4], "header", r["lead"], label)
                    if task == "KP"
                    else (r["period"], r["clock"], r["cycle"], label)
                )
                panels[key].append((v, int(obs[label]) if obs[label] else None))
    for key, pairs in sorted(panels.items()):
        if task == "D6":
            a, b = map(statistics.mean, zip(*pairs))
            scores.append(
                dict(
                    task=task,
                    lead_h=key,
                    scheduled=sum(r["lead_h"] == key for r in test),
                    verified=len(pairs),
                    mae=a,
                    persistence_mae=b,
                    gain=b - a,
                )
            )
        else:
            pairs_known = [(v, y) for v, y in pairs if y is not None]
            scores.append(
                dict(
                    task=task,
                    period=key[0],
                    clock=key[1],
                    cycle=key[2],
                    labels=key[3],
                    scheduled=len(pairs),
                    verified=len(pairs_known),
                    brier=statistics.mean((v - y) ** 2 for v, y in pairs_known),
                )
            )
    out.mkdir(parents=True)
    if task == "KP":
        for item in scores:
            item["lead_h"] = item.pop("cycle")
    write(out / "scores.csv", scores)
    (out / "report.json").write_text(
        json.dumps(
            dict(
                task=task,
                rows=len(test),
                sha256=hashlib.sha256(content).hexdigest(),
                lost=sorted(missing),
            ),
            indent=2,
        )
    )
    return out
