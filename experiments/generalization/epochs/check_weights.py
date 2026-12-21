"""Optional CPU inference cross-check of *your own* neural training run.

Uses float64, causal conv1d and scaled-dot-product attention. Does not import
the training graph. Run only on checkpoints you produced and trust locally.
The public replay needs no weights and never deserializes a model.
"""

import argparse
from pathlib import Path
import json
import numpy as np
import torch
from torch.nn import functional as nn

from audit_neural import history, ident, NAMES, SEEDS
from audit import PERIODS, need, raw, hour, digest

HERE = Path(__file__).resolve().parent
TOL = np.array([0.005, 0.0001, 0.00001])


def infer(z, params, attention):
    def layer(x, key):
        return nn.layer_norm(x, (32,), params[key + ".weight"], params[key + ".bias"])

    def dense(x, key):
        return x @ params[key + ".weight"].T + params[key + ".bias"]

    if attention:
        v = dense(z.flatten(start_dim=1).reshape(len(z), 24, 30), "embed") + params["position"]
        for i in range(2):
            base = f"blocks.{i}."
            bank = dense(layer(v, base + "norm"), base + "qkv")
            heads = [c.reshape(len(z), 24, 4, 8).transpose(1, 2) for c in bank.chunk(3, dim=2)]
            attended = (
                nn.scaled_dot_product_attention(*heads).transpose(1, 2).reshape(len(z), 24, 32)
            )
            v = v + dense(attended, base + "out")
            mid = nn.gelu(dense(layer(v, base + "ff.0"), base + "ff.1"))
            v = v + dense(mid, base + "ff.3")
    else:
        v = dense(z, "embed")
        for i, dilation in enumerate((1, 2, 4, 8, 16, 32)):
            base = f"blocks.{i}."
            signal = layer(v, base + "norm").transpose(1, 2)
            signal = nn.pad(signal, (2 * dilation, 0))
            filt = params[base + "map.weight"].reshape(32, 3, 32).transpose(1, 2)
            convolved = nn.conv1d(signal, filt, params[base + "map.bias"], dilation=dilation)
            v = v + nn.gelu(convolved.transpose(1, 2))
    logits = dense(layer(v[:, -1], "head.0"), "head.1")
    return torch.cat((logits[:, :6], logits[:, 6:].sigmoid()), dim=1).numpy()


def run(args):
    meta = json.loads((args.network / "manifest.json").read_bytes())
    need(
        meta["implementation"] == ident(HERE / "neural.py")
        and meta["design"] == ident(HERE / "neural.md"),
        "Study identity",
    )
    need(meta["methods"] == NAMES and meta["seeds"] == SEEDS, "Order")
    folds = {(r["era"], r["year"], r["method"], r["seed"]): r for r in meta["folds"]}
    need(len(folds) == len(meta["folds"]), "Duplicate fold")
    maximum = np.zeros(3)
    sums = np.zeros(3)
    ns = np.zeros(3, dtype=int)
    checked = []
    for era, folder in zip(PERIODS, (args.cache, args.history, args.recent)):
        if era not in meta["panels"]:
            continue
        start, y0, y1 = PERIODS[era]
        conf = (
            HERE.parent / "dst-history" / ("decision/lock.json" if era == "early" else "lock.json")
        )
        inputs = raw(folder, json.loads(conf.read_bytes())["years"], start, y1)[0]
        file = args.network / (era + ".npy")
        need(ident(file) == meta["panels"][era]["sha256"], "Array hash")
        cube = np.load(file, allow_pickle=False)
        offset = 0
        for year in range(y0, y1 + 1):
            issues = np.arange(hour(year), min(hour(year + 1), hour(y1 + 1) - 23), 3, dtype="<i8")
            cases = len(issues)
            for k, method in enumerate(NAMES):
                # Slice away every input newer than the final allowed lag before feature selection.
                xx = history(inputs[: issues[-1] - hour(start) - 1], issues - hour(start), method)
                mask = np.isfinite(xx)
                hx = digest(xx)
                for j, seed in enumerate(SEEDS):
                    r = folds[(era, year, method, seed)]
                    need(
                        hx == r["z"]
                        and r["test"] == cases
                        and digest(issues, "<i8") == r["issues"],
                        "Observed history",
                    )
                    x = np.zeros((cases, 72, 10), dtype="<f4")
                    x[:, :, 5:] = mask
                    if method != "convMask":
                        x[:, :, :5] = np.where(mask, (xx - r["input_mean"]) / r["input_scale"], 0.0)
                    path = args.models / era / str(year) / method / str(seed) / "weights.pt"
                    need(
                        path.stat().st_size < 500000 and ident(path) == r["checkpoint"],
                        "Checkpoint integrity",
                    )
                    state = torch.load(path, weights_only=True, map_location="cpu")
                    need(
                        sum(int(t.numel()) for t in state.values()) == r["parameters"],
                        "Parameter count",
                    )
                    params = {n: v.double() for n, v in state.items()}
                    hh = torch.from_numpy(x).double()
                    logits = np.vstack(
                        [
                            infer(chunk, params, method.startswith("patch"))
                            for chunk in hh.split(128)
                        ]
                    )
                    logits[:, :6] = logits[:, :6] * r["output_scale"] + r["output_mean"]
                    stored = cube[offset : offset + cases, :, k, j]
                    need(np.isfinite(stored).sum() == r["targets"], "Serving mask")
                    err = np.abs(stored - logits).reshape(cases, 3, 3)
                    high = np.nanmax(err, axis=(0, 2))
                    need((high <= TOL).all(), f"{era} {year} {method} {seed} {high}")
                    maximum = np.maximum(maximum, high)
                    sums += np.nansum(err, axis=(0, 2))
                    ns += np.isfinite(err).sum(axis=(0, 2))
                    checked.append(
                        dict(
                            era=era, year=year, method=method, seed=seed, max_absolute=high.tolist()
                        )
                    )
            offset += cases
            print(era, year, len(checked), maximum.tolist(), flush=True)
        need(offset == len(cube), "Unconsumed forecasts")
    need(len(checked) == len(folds) and np.min(ns) > 0, "Unverified models")
    result = dict(
        status="passed",
        backend="CPU float64",
        torch=str(torch.__version__),
        manifest=ident(args.network / "manifest.json"),
        sequence=["Dst", "Kp", "entry"],
        fits=len(checked),
        counts=ns.tolist(),
        total=int(ns.sum()),
        limits=TOL.tolist(),
        max_absolute=maximum.tolist(),
        mean_absolute=(sums / ns).tolist(),
        details=checked,
    )
    with args.out.open("x", encoding="utf8", newline="") as g:
        json.dump(result, g, indent=2, allow_nan=False)
        g.write("\n")
    print({k: v for k, v in result.items() if k != "details"})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ["cache", "history", "recent", "network", "models", "out"]:
        p.add_argument("--" + key, type=Path, required=True)
    torch.set_num_threads(1)
    with torch.inference_mode():
        run(p.parse_args())
