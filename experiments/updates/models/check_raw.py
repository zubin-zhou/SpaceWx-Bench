"""Independent aggregation from raw labels and forecasts, including all block cells."""

import numpy as np
import argparse, csv, hashlib, json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(test):
    if not test:
        raise ValueError("invalid input")


def raw(cache, y):
    p = cache / f"omni2_{y}.dat"
    require(
        hashlib.sha256(p.read_bytes()).hexdigest()
        == json.loads((HERE.parent / "refresh/years.json").read_bytes())[str(y)]
    )
    return np.loadtxt(p, usecols=(40, 24, 23, 16, 8, 38))


def read(file, level):
    with open(file) as f:
        v = list(csv.reader(f))[1:]
    table = {tuple(r[:level]): list(map(float, r[level:])) for r in v}
    require(len(table) == len(v))
    return table


def check(cache, ref, fits, data):
    s = read(data / "scores.csv", 5)
    d = read(data / "delay.csv", 3)
    n = len(s) + len(d)
    cert = json.loads((data / "fits.json").read_bytes())
    seals = json.loads((HERE.parent / "refresh/data/panel/seals.json").read_bytes())
    for y in [1993, 1994, 1995, 1996, 2022, 2023, 2024, 2025]:
        src = raw(cache, y)
        v = np.arange(72, len(src), 3)
        past = np.vstack((raw(cache, y - 1)[-1:], src))
        earlier = past[v[:, None] + np.arange(-72, -48)]
        later = past[v[:, None] + np.arange(-48, -24)]
        disturbed = earlier[:, :, 0].min(1) <= -50
        south = earlier[:, :, 3].min(1) <= -10
        gap = (later[:, :, 1:5] == [9999, 999.9, 999.9, 999.9]).any((1, 2))
        active = src[:, 0] <= -50
        run = np.lib.stride_tricks.sliding_window_view(active, 25)
        entry = run[:, -1] & ~run[:, :-1].any(1)
        events = np.lib.stride_tricks.sliding_window_view(active, 24)[v - 24].any(1)
        starts = np.lib.stride_tricks.sliding_window_view(entry, 24)[v - 48].any(1)
        truth = np.stack([src[v, 0], np.round(0.3 * src[v, 5]) / 3, starts, events], 1)

        def archived(folder):
            p = ref / folder / str(y)
            require(
                hashlib.sha256((p / "sealed.json").read_bytes()).hexdigest()
                == seals[folder + "/" + str(y)]
            )
            require(
                hashlib.sha256((p / "predictions.npy").read_bytes()).hexdigest()
                == json.loads((p / "sealed.json").read_bytes())["artifacts"][
                    "predictions.npy"
                ]
            )
            return np.load(p / "predictions.npy", allow_pickle=False)[
                :, [1, 6, 7, 8]
            ].astype(float)

        cpu = archived("fitted")
        forecasts = {
            ("tree", "service"): cpu[:, :, :, 1],
            ("linear", "service"): cpu[:, :, :, 0],
            ("attention", "service"): np.mean(
                [archived("trained" + k) for k in ["11", "37", "71"]], axis=0
            ),
        }
        for m in ("grud", "carry", "itrans", "tcn"):
            for k in ("11", "37", "71"):
                key = f"{y}_{m}_{k}"
                path = fits / (key + ".npy")
                require(
                    hashlib.sha256(path.read_bytes()).hexdigest()
                    == cert[key]["prediction"]
                )
                forecasts[m, k] = np.load(path, allow_pickle=False)
            forecasts[m, "service"] = np.mean(
                [forecasts[m, k] for k in ("11", "37", "71")], 0
            )
        for (m, k), pred in forecasts.items():
            err = (truth[:, None, :] - pred) ** 2
            loss = err[:, 0, 2:] - err[:, 2, 2:]
            for j in range(14):
                ix = (v >= 672 * j) & (v < 672 * (j + 1))
                token = (str(y), str(j), m)
                for u in range(pred.shape[1]):
                    count = np.count_nonzero(pred[ix, u, 3] < pred[ix, u, 2])
                    expected = [ix.sum(), count, *err[ix, u].sum(0)]
                    np.testing.assert_allclose(
                        s.pop((*token, k, "ODWBG"[u])), expected, atol=1e-10, rtol=2e-13
                    )
                if k == "service":
                    ix[1:] = ix[1:] & (v[1:] % 24 == 0)
                    expected = [
                        ix.sum(),
                        gap[ix].sum(),
                        disturbed[ix].sum(),
                        south[ix].sum(),
                        *loss[ix].sum(0),
                        *loss[ix & disturbed].sum(0),
                        *loss[ix & south].sum(0),
                    ]
                    np.testing.assert_allclose(
                        d.pop(token), expected, rtol=2e-13, atol=1e-10
                    )
    require(not s and not d)
    print("Independent labels and moments:", n, "rows verified.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for a in ["cache", "ref", "fits", "data"]:
        p.add_argument(a, type=Path)
    check(**vars(p.parse_args()))
