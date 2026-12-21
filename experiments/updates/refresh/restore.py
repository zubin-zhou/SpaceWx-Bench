"""Reissue original views from released parameters with a CPU-only reader.

Keep historical fit receipts intact in source.json. The new forecast and file
digests in sealed.json come from this run and may differ in the last bits.
"""

import os

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"

from pathlib import Path
from zipfile import ZipFile
import time

import numpy as np
from threadpoolctl import threadpool_limits
from forecast import Trained, YEAR_SET, DEFAULT
from windows import VIEWS, SEEDS, arguments, archive, read, save, check, sha, array_id, arrays

STYLES = ("intact", "dispersed")


def extras(year):
    for k in ("tabular", *["network" + str(seed) for seed in SEEDS]):
        yield k
    if year >= 1997:
        yield "stress"
    if year in YEAR_SET:
        for m in ("linear", "attention"):
            for t in STYLES:
                for s in SEEDS:
                    yield m + "-" + t + str(s)


def destination(root, year, name):
    if name == "tabular":
        dest = root / "main" / "fitted"
    elif name == "stress":
        dest = root / "stress"
    elif name.startswith("network"):
        dest = root / "main" / ("trained" + name[-2:])
    else:
        learner, mode = name.split("-")
        dest = root / "paired" / learner / mode
    return dest / str(year)


def predict(model, z, name):
    def under(key):
        return np.where(VIEWS[key], z, np.nan)

    if name == "stress":
        x = under(DEFAULT)
        vals = [model.predict(x, DEFAULT, "tree", "flags")] + [
            model.predict(x, DEFAULT, "tree", q, i) for q in STYLES for i in SEEDS
        ]
        return np.stack(vals, axis=1)
    if name == "tabular":
        return np.stack(
            [
                np.stack([model.predict(under(k), k, m) for m in ("linear", "tree")], axis=-1)
                for k in VIEWS
            ],
            axis=1,
        )
    return np.stack(
        [model.predict(under(k), k, "attention", seed=int(name[-2:])) for k in VIEWS], axis=1
    ).astype("<f4")


def restore(a, year, z, cal):
    model = Trained(a.weights, year)
    check(model.expires == cal, "Annual keys, input and label versions must match")
    summary = {}
    parent = sha(model.path)
    with ZipFile(model.path) as f:
        for name in extras(year):
            target = destination(a.out, year, name)
            code = str(year) + "/" + name + "/"
            binary = "models.npz" if name == "stress" else "weights.npz"
            files = target / "sealed.json"
            model.load(name)
            seal = model.receipts[name]
            if files.is_file():
                rec = read(files)
                check(
                    sha(target / "source.json") == seal
                    and rec["archive"] == parent
                    and rec["restored_by"] == sha(Path(__file__))
                    and all(sha(target / k) == v for k, v in rec["artifacts"].items()),
                    "Different resume state",
                )
                summary[name] = sha(files)
                continue
            target.mkdir(exist_ok=False, parents=True)
            (target / "source.json").write_bytes(f.read(code + "sealed.json"))
            (target / binary).write_bytes(f.read(code + "parameters.npz"))
            rec = read(target / "source.json")
            check(sha(target / binary) == rec["artifacts"][binary], "Parameter identity")
            rec.update(archive=parent, source_receipt=seal, restored_by=sha(Path(__file__)))
            if "-" in name:
                # Rebind a byte-identical source training matrix to the local
                # stress replay. Keep the original hash in source.json.
                linked = destination(a.out, year, "stress")
                check(rec["identity"]["source"] == sha(linked / "source.json"), "Mask fit")
                rec["identity"]["source"] = sha(linked / "sealed.json")
            else:
                values = predict(model, z, name)
                leaf = "natural.npy" if name == "stress" else "predictions.npy"
                np.save(target / leaf, values, allow_pickle=False)
                rec["artifacts"][leaf] = sha(target / leaf)
                rec["output" if name == "stress" else "prediction"] = array_id(
                    values, values.dtype.str
                )
            save(files, rec)
            summary[name] = sha(files)
    return summary


def run(a):
    x = archive(a)
    a.out.mkdir(parents=True, exist_ok=True)
    records = {}
    timer = time.monotonic()
    for y in range(a.first, a.last + 1):
        _, _, z, cal = arrays(x, y)
        records[y] = restore(a, y, z, cal)
        print(y, len(records[y]), round(time.monotonic() - timer), "seconds", flush=True)
    path = a.out / f"restored-{a.first}-{a.last}.json"
    if path.exists():
        check(read(path) == {str(k): v for k, v in records.items()}, "Resume mismatch")
    else:
        save(path, records)


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("--weights", type=Path, required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
