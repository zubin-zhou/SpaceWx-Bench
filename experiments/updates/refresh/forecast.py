"""Use frozen forecast parameters on one declared view. No training or observation download."""

import argparse
import csv
from datetime import datetime, timedelta
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.special import expit
from threadpoolctl import threadpool_limits
from audit_data import views
from audit_weights import batch, traverse
from windows import HERE, GROUPS, SEEDS, VIEWS, read, sha, save, check, grid, hour

MANIFEST = "30348f047a2faf5f628bdb96c41a9a5e40e0821dc9d3002e89d87873ad756417"
YEAR_SET = (2001, 2002, 2003, 2004, 2011, 2012, 2013, 2019, 2020)
HEADER = ["start_utc", "Dst_nT", "V_km_s", "density_cm3", "Bz_GSM_nT", "Bt_nT"]
DATE = "%Y-%m-%dT%H:%M:%SZ"
SENTINEL = [99999.0, 9999.0, 999.9, 999.9, 999.9]
DEFAULT = "h48_24W"


def pack(year):
    check(sha(HERE / "weights.json") == MANIFEST, "Unexpected checkpoint manifest")
    entries = read(HERE / "weights.json")["files"]
    found = [(k, v) for k, v in entries.items() if v["start"] <= year <= v["stop"]]
    check(len(found) == 1, "Target outside the study")
    return found[0]


def section(w, prefix):
    return {k[len(prefix) :]: v for k, v in w.items() if k.startswith(prefix)}


class Trained:
    def __init__(self, folder, year):
        self.year = year
        name, meta = pack(year)
        self.path = Path(folder) / name
        check(
            self.path.is_file()
            and self.path.stat().st_size == meta["bytes"]
            and sha(self.path) == meta["sha256"],
            "Supply the verified checkpoint " + name,
        )
        self.groups = {}
        self.expires = read(HERE / "data" / "panel" / "clocks.json")[str(year)]
        self.receipts = {}
        check(
            list(views()) == list(VIEWS)
            and all(np.array_equal(m, VIEWS[k]) for k, m in views().items()),
            "Column order",
        )

    def load(self, group):
        if group in self.groups:
            return self.groups[group]
        key = str(self.year) + "/" + group + "/"
        with ZipFile(self.path) as z:
            proof = z.read(key + "sealed.json")
            buf = z.read(key + "parameters.npz")
        meta = json.loads(proof)
        label = "models.npz" if group == "stress" else "weights.npz"
        check(meta["artifacts"][label] == hashlib.sha256(buf).hexdigest(), "Wrong model")
        identity = meta["identity"]
        if "calendar" in identity:
            check(identity["calendar"] == self.expires, "Different annual calendar")
        else:
            check(
                identity["year"] == self.year
                and identity["labels"] == self.expires["train_labels"],
                "Training set",
            )
        with np.load(BytesIO(buf), allow_pickle=False) as arrays:
            w = {k: arrays[k] for k in arrays.files}
        self.receipts[group] = hashlib.sha256(proof).hexdigest()
        self.groups[group] = w
        return w

    def predict(self, x, view, learner, training="plain", seed=None):
        """x is issue × channel × hour with every unoffered value set to NaN."""
        m = VIEWS[view]
        check(
            learner in ("linear", "tree", "attention") and (seed in SEEDS or seed is None), "Model"
        )
        check(training in ("plain", "intact", "dispersed", "flags"), "Training type")
        check(
            training == "plain"
            or (
                view == DEFAULT
                and self.year >= 1997
                and (learner == "tree" or self.year in YEAR_SET)
            ),
            "No fit for that year and view",
        )
        check(training != "flags" or learner == "tree", "Only the tree has a flag control")
        x = np.asarray(x, dtype=float)
        check(
            x.ndim == 3 and x.shape[1:] == (5, 72) and len(x) and not np.isinf(x).any(), "Features"
        )
        check(np.isnan(x[:, ~m]).all(), "Refuse an unoffered observation")
        check(np.isfinite(x[:, 0, m[0]]).all(), "Missing offered Dst")
        check(
            not np.any(x == np.asarray(SENTINEL)[None, :, None]), "Convert source fill to missing"
        )
        if seed is None and (learner == "attention" or training in ("intact", "dispersed")):
            return np.mean([self.predict(x, view, learner, training, j) for j in SEEDS], axis=0)
        tag = training + str(seed)
        if learner == "attention":
            model = self.load("network" + str(seed) if training == "plain" else "attention-" + tag)
            params = {k: v.astype(np.float64) for k, v in model.items()}
            return np.vstack([batch(x[i : i + 384], m, params) for i in range(0, len(x), 384)])
        if learner == "linear":
            if training == "plain":
                params = section(self.load("tabular"), view + "_lin_")
            else:
                params = self.load("linear-" + tag)
            a = x[:, m]
            seen = np.isfinite(a)
            values = np.where(seen, (a - params["mean"]) / params["scale"], 0.0)
            result = (
                np.hstack((values, seen - params["freq"])) @ params["coeff"] + params["intercept"]
            )
            result[:, 2:] = np.clip(result[:, 2:], 0.0, 1.0)
            return result
        source = self.load("tabular" if training == "plain" else "stress")
        name = view if training == "plain" else "flags" if training == "flags" else tag
        if training == "flags":
            x = x.copy()
            x[:, 1:, 48:] = np.isfinite(x[:, 1:, 48:])
        z = x[:, m]
        values = np.column_stack(
            [traverse(section(source, name + "_" + task + "_"), z) for task in GROUPS]
        )
        values[:, 2:] = expit(values[:, 2:])
        return values


def parse_target(t):
    date = datetime.strptime(t, DATE)
    key = hour(date.year, date.month, date.day) + date.hour
    check(
        date.strftime(DATE) == t and date.minute == date.second == 0 and key in grid(date.year)[1],
        "Scheduled UTC target",
    )
    return date


def required(target, view):
    for k in np.flatnonzero(VIEWS[view].any(axis=0)):
        yield (target - timedelta(hours=97 - int(k))).strftime(DATE), k


def sample(f, t, view):
    # Invented quiet inputs for an executable format example only.
    with f.open("x", encoding="ascii", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(HEADER)
        for stamp, k in required(t, view):
            w.writerow(
                [
                    stamp,
                    *[
                        v if allowed else ""
                        for allowed, v in zip(VIEWS[view][:, k], [-5, 420, 4, 0, 5])
                    ],
                ]
            )


def load_input(f, t, view):
    x = np.full((1, 5, 72), np.nan)
    with f.open(encoding="ascii", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        check(next(reader, None) == HEADER, "Wrong columns")
        for stamp, k in required(t, view):
            row = next(reader, None)
            check(
                row and len(row) == 6 and row[0] == stamp,
                "Require exact chronological input " + stamp,
            )
            for j, cell in enumerate(row[1:]):
                check(VIEWS[view][j, k] or not cell, "Unoffered value")
                if not cell:
                    check(j > 0 or not VIEWS[view][j, k], "Missing Dst")
                    continue
                value = float(cell)
                check(math.isfinite(value) and value != SENTINEL[j], "Invalid number")
                x[0, j, k] = value
        check(next(reader, None) is None, "Unexpected row")
    return x


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("mode", choices=("example", "predict", "check"))
    cmd.add_argument("file", type=Path)
    cmd.add_argument("--target", required=True)
    cmd.add_argument("--view", choices=list(VIEWS), default=DEFAULT)
    cmd.add_argument(
        "--training", choices=("plain", "intact", "dispersed", "flags"), default="plain"
    )
    cmd.add_argument("--learner", choices=("linear", "tree", "attention"), default="tree")
    cmd.add_argument("--seed", type=int, choices=SEEDS)
    cmd.add_argument("--weights", type=Path)
    cmd.add_argument("--out", type=Path)
    a = cmd.parse_args()
    t = parse_target(a.target)
    if a.mode == "example":
        sample(a.file, t, a.view)
    x = load_input(a.file, t, a.view)
    issue = t - timedelta(hours=97 - int(np.flatnonzero(VIEWS[a.view].any(axis=0))[-1]) - 2)
    info = dict(
        target=a.target,
        issue=issue.strftime(DATE),
        event_start=(t - timedelta(hours=24)).strftime(DATE),
        view=a.view,
        last_observation_start=(issue - timedelta(hours=2)).strftime(DATE),
        record=sha(a.file),
        model_archive=pack(t.year)[0],
        measured=int(np.isfinite(x).sum()),
    )
    if a.mode == "predict":
        check(a.weights is not None and a.out is not None, "Supply --weights and a new --out file")
        api = Trained(a.weights, t.year)
        pred = api.predict(x, a.view, a.learner, a.training, a.seed)[0]
        check(np.isfinite(pred).all(), "Nonfinite model output")
        info.update(
            learner=a.learner,
            scheme=a.training,
            seed=a.seed,
            prediction=dict(zip(GROUPS, pred.tolist())),
            nested=bool(pred[2] <= pred[3]),
            receipts=api.receipts,
        )
        save(a.out, info)
    print(json.dumps(info, sort_keys=True))


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
