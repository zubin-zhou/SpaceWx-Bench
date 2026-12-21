"""Verify local checkpoints and fold receipts. Export only forecasts and training metadata."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
METHODS = ("conv24", "conv72", "convDst", "convSW", "convMask", "convLate", "patch24", "patch72")
SEEDS = (11, 37, 71)
ERAS = {"early": (1975, 1984), "historical": (1997, 2009), "recent": (2023, 2025)}
SHAPE = (*map(len, (METHODS, SEEDS)), 9)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def need(ok, why):
    if not ok:
        raise ValueError(why)


def dates(year):
    total = (np.datetime64(str(year + 1) + "-01-01") - np.datetime64(str(year) + "-01-01")).astype(
        int
    )
    return int(total) * 8


def pack(source, out, eras):
    design = digest(HERE / "neural.md")
    implementation = digest(HERE / "neural.py")
    out.mkdir(exist_ok=False, parents=True)
    manifest = dict(
        design=design,
        implementation=implementation,
        methods=METHODS,
        seeds=SEEDS,
        order=["Dst24", "Dst48", "Dst72", "Kp24", "Kp48", "Kp72", "entry24", "entry48", "entry72"],
        panels={},
        folds=[],
    )
    for era in eras:
        start, last = ERAS[era]
        parts = []
        for year in range(start, last + 1):
            n = dates(year) - (7 if year == last else 0)
            tensor = np.empty((n, 9, len(METHODS), len(SEEDS)), dtype="<f4")
            for m, method in enumerate(METHODS):
                for i, seed in enumerate(SEEDS):
                    folder = source / era / str(year) / method / str(seed)
                    meta = json.loads((folder / "receipt.json").read_bytes())
                    need(
                        (meta["era"], meta["year"], meta["method"], meta["seed"])
                        == (era, year, method, seed),
                        "Wrong fit identity",
                    )
                    need(
                        meta["design"] == design and meta["code"] == implementation,
                        "Protocol or code",
                    )
                    need(
                        meta["epochs"] == 16
                        and meta["steps"] == 16 * ((meta["fit"] + 511) // 512)
                        and len(meta["fit_losses"]) == 16
                        and np.isfinite(meta["fit_losses"]).all(),
                        "Fit budget",
                    )
                    file = folder / "predictions.npy"
                    need(
                        digest(file) == meta["prediction"]
                        and digest(folder / "weights.pt") == meta["checkpoint"],
                        "Prediction or checkpoint changed",
                    )
                    arr = np.load(file, allow_pickle=False)
                    need(
                        arr.shape == (n, 9)
                        and arr.dtype == np.dtype("<f4")
                        and np.isfinite(arr).sum() == meta["targets"],
                        "Incorrect forecast roster",
                    )
                    tensor[:, :, m, i] = arr
                    manifest["folds"].append(meta)
            parts.append(tensor)
            print(era, year, len(manifest["folds"]), "folds checked", flush=True)
        final = np.concatenate(parts)
        dest = out / (era + ".npy")
        np.save(dest, final, allow_pickle=False)
        manifest["panels"][era] = dict(sha256=digest(dest), shape=final.shape)
    (out / "manifest.json").write_bytes(
        (json.dumps(manifest, allow_nan=False, separators=(",", ":")) + "\n").encode()
    )
    print("Packaged", len(manifest["folds"]), "fits from", len(eras), "time periods.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--eras", nargs="+", choices=tuple(ERAS), default=list(ERAS))
    args = parser.parse_args()
    pack(args.models, args.out, args.eras)
