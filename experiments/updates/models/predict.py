"""Apply three frozen members to a scheduled D2 forecast. No raw archive needed."""

from pathlib import Path
from datetime import datetime, timedelta
from zipfile import ZipFile
import csv, hashlib, json, argparse, io, sys
import torch
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train as t
from windows import grid, hour, check, read, sha

HEADER = ["start_utc", "Dst_nT", "V_km_s", "density_cm3", "Bz_GSM_nT", "Bt_nT"]
DATE = "%Y-%m-%dT%H:%M:%SZ"


def inputs(path, target, view, example=False):
    year = target.year
    tv = hour(year, target.month, target.day) + target.hour
    check(
        year in t.YEARS and tv in grid(year)[1] and target.minute == target.second == 0,
        "schedule",
    )
    name = t.VIEWS["ODWB".index("W" if view == "G" else view)]
    scheduled = t.e.VIEWS[name].copy()
    if view == "G":
        scheduled[1:, -6:] = False
    rows = [
        (i, (target - timedelta(hours=97 - int(i))).strftime(DATE))
        for i in np.flatnonzero(scheduled.any(0))
    ]
    if example:
        with path.open("x", newline="", encoding="ascii") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(HEADER)
            for i, start in rows:
                w.writerow(
                    [
                        start,
                        *[
                            v if ok else ""
                            for ok, v in zip(scheduled[:, i], [-5, 420, 4, 0, 5])
                        ],
                    ]
                )
        return
    a = np.full((1, 5, 72), np.nan)
    with path.open(encoding="ascii", newline="") as f:
        z = csv.reader(f, strict=True)
        check(next(z, None) == HEADER, "columns")
        for i, start in rows:
            cells = next(z, None)
            check(cells and len(cells) == 6 and cells[0] == start, "expected " + start)
            for j, v in enumerate(cells[1:]):
                if v == "":
                    check(j or not scheduled[0, i], "missing Dst")
                    continue
                check(
                    scheduled[j, i]
                    and np.isfinite(float(v))
                    and float(v) != t.e.FILL[j],
                    "unavailable or invalid input",
                )
                a[0, j, i] = float(v)
        check(next(z, None) is None, "unexpected row")
    return a


def forecast(weights, year, method, view, x):
    spec = read(HERE / "data" / "weights.json")[str(year)]
    certificate = read(HERE / "data" / "fits.json")
    check(sha(weights) == spec["sha256"], "weight file")
    mode = "gap" if view == "G" else t.VIEWS["ODWB".index(view)]
    feats = torch.from_numpy(
        t.features(x, np.array(spec["mu"]), np.array(spec["sd"]), mode)
    )
    out = []
    with ZipFile(weights) as archive, torch.no_grad():
        for s in t.SEEDS:
            key = f"{year}_{method}_{s}"
            raw = archive.read(key + ".npz")
            check(
                hashlib.sha256(raw).hexdigest() == certificate[key]["weights"],
                "parameters",
            )
            net = t.network(method).eval()
            with np.load(io.BytesIO(raw), allow_pickle=False) as z:
                net.load_state_dict({k: torch.from_numpy(z[k]) for k in z.files})
            p = net(feats)
            p[:, 2:] = torch.sigmoid(p[:, 2:])
            p = p.double().numpy()
            p[:, :2] = p[:, :2] * spec["scale"] + spec["loc"]
            check(np.isfinite(p).all(), "prediction")
            out.append(p)
    return np.mean(out, axis=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["example", "predict"])
    parser.add_argument("file", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--model", choices=t.METHODS, default="grud")
    parser.add_argument("--view", choices=list("ODWBG"), default="W")
    parser.add_argument("--target", required=True)
    a = parser.parse_args()
    target = datetime.strptime(a.target, DATE)
    check(a.target == target.strftime(DATE), "UTC timestamp")
    x = inputs(a.file, target, a.view, a.mode == "example")
    if x is not None:
        check(a.weights, "need annual weights")
        torch.set_num_threads(1)
        y = forecast(a.weights, target.year, a.model, a.view, x)[0].tolist()
        print(
            json.dumps(
                dict(
                    model=a.model,
                    target=a.target,
                    view=a.view,
                    Dst=y[0],
                    Kp=y[1],
                    entry=y[2],
                    presence=y[3],
                    violates_nesting=y[2] > y[3],
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
