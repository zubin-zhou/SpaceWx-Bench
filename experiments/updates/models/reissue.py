"""Independent CPU inference from an annual weight file and hourly archive.
No dependency on training, feature, calendar, scoring or reference modules.
"""

import argparse, hashlib, json, calendar, sys
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F

HERE = Path(__file__).resolve().parent


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def raw(folder, y):
    f = folder / f"omni2_{y}.dat"
    require(
        digest(f)
        == json.loads((HERE.parent / "refresh/years.json").read_bytes())[str(y)],
        "archive",
    )
    a = np.loadtxt(f, usecols=(40, 24, 23, 16, 8, 38))
    require(a.shape == (24 * (365 + calendar.isleap(y)), 6), "days")
    a[a == [99999, 9999, 999.9, 999.9, 999.9, 99]] = np.nan
    a[:, 5] = np.round(a[:, 5] * 3 / 10) / 3
    return a


def annual(folder, y):
    past = np.vstack([raw(folder, k) for k in range(y - 12, y)])
    at = np.arange(24 * (365 + calendar.isleap(y - 12) + 3), len(past) - 27 * 24 - 4, 3)
    require(at[-1] + 4 < len(past) - 648, "fit release")
    z = past[at[:, None] + np.arange(-73, -25), :5]
    loc, scale = past[at][:, [0, 5]].mean(0), past[at][:, [0, 5]].std(0)
    # The verification hour, Kp and test labels are never inputs.
    inputs = raw(folder, y)[:, :5]
    v = np.arange(72, len(inputs), 3)
    observed = np.vstack((past[-1:, :5], inputs))[v[:, None] + np.arange(-72, -24)]
    scaled = (observed - np.nanmean(z, (0, 1))) / np.nanstd(z, (0, 1))
    return scaled, loc, scale, len(at)


def encode(source, view):
    permitted = np.ones_like(source)
    if view in "OWG":
        permitted[:, 24:, 0] = 0
    if view in "OD":
        permitted[:, 24:, 1:] = 0
    x = source.copy()
    x[permitted == 0] = np.nan
    if view == "G":
        x[:, 42:, 1:] = np.nan
    return torch.Tensor(
        np.concatenate((np.nan_to_num(x), ~np.isnan(x), permitted), axis=-1)
    )


def forward(name, state, f):
    def linear(k, x):
        return F.linear(x, state[k + ".weight"], state.get(k + ".bias"))

    def norm(k, x):
        return F.layer_norm(x, (x.shape[-1],), state[k + ".weight"], state[k + ".bias"])

    if name == "tcn":
        a = linear("embed", F.pad(f, (0, 0, 24, 0)))
        for i, d in enumerate([1, 2, 4, 8, 16, 32]):
            k = f"blocks.{i}."
            z = norm(k + "norm", a).transpose(1, 2)
            filt = state[k + "map.weight"].view(32, 3, 32).transpose(1, 2).contiguous()
            r = F.conv1d(F.pad(z, (2 * d, 0)), filt, state[k + "map.bias"], dilation=d)
            a = a + F.gelu(r.transpose(1, 2))
        return linear("head.1", norm("head.0", a[:, -1]))
    if name == "itrans":
        a = linear("project.0", f.transpose(1, 2))
        for i in range(2):
            k = f"blocks.{i}."
            prefix = k + "self_attn."
            mix = F.linear(
                a, state[prefix + "in_proj_weight"], state[prefix + "in_proj_bias"]
            )
            q, keys, v = mix.view(len(a), 15, 3, 8, 16).permute(2, 0, 3, 1, 4)
            alpha = F.softmax(q @ keys.transpose(2, 3) / 4, dim=-1)
            z = (alpha @ v).transpose(1, 2).reshape(len(a), 15, 128)
            a = norm(k + "norm1", a + linear(prefix + "out_proj", z))
            a = norm(
                k + "norm2", a + linear(k + "linear2", F.gelu(linear(k + "linear1", a)))
            )
        return linear("head.4", F.gelu(norm("head.0", a)).flatten(1))
    h = f.new_zeros(len(f), 64)
    last, age = [f.new_zeros(len(f), 5) for _ in range(2)]
    for row in f.transpose(0, 1):
        x, mask, permission = row.split(5, 1)
        fill = last * permission
        if name == "grud":
            delta = age * permission
            fill = fill * torch.exp(
                -torch.clamp_min(state["wx"] * delta + state["bx"], 0)
            )
            h = h * torch.exp(-torch.clamp_min(linear("wh", delta), 0))
        observed = mask.bool()
        last = torch.where(observed, x, last)
        age = 1 + (1 - mask) * age
        z = linear(
            "inputs", torch.cat((torch.where(observed, x, fill), mask, permission), 1)
        )
        r, u = torch.sigmoid(z[:, :128] + linear("gates", h)).split(64, 1)
        h = (1 - u) * h + u * torch.tanh(z[:, 128:] + linear("cand", r * h))
    return linear("head", h)


def audit(folder, fits, year):
    obs, loc, scale, ntrain = annual(folder, year)
    f = torch.cat([encode(obs, v) for v in "ODWBG"])
    report = {}
    for method in ["grud", "carry", "tcn", "itrans"]:
        for seed in [11, 37, 71]:
            p = fits / f"{year}_{method}_{seed}"
            meta = json.loads(p.with_suffix(".json").read_bytes())
            require(
                meta["prediction"] == digest(p.with_suffix(".npy"))
                and meta["weights"] == digest(p.with_suffix(".npz"))
                and meta["train"] == ntrain,
                "identity",
            )
            with np.load(p.with_suffix(".npz"), allow_pickle=False) as weights:
                state = {k: torch.from_numpy(weights[k]) for k in weights.files}
            pred = torch.cat([forward(method, state, b) for b in f.split(256)])
            pred[:, 2:] = torch.sigmoid(pred[:, 2:])
            issued = pred.double().numpy().reshape(5, -1, 4).swapaxes(0, 1)
            issued[:, :, :2] = issued[:, :, :2] * scale + loc
            err = abs(issued - np.load(p.with_suffix(".npy"), allow_pickle=False)).max(
                (0, 1)
            )
            print(p.name, err, flush=True)
            require((err <= [0.003, 0.0002, 0.00004, 0.00004]).all(), "reissue error")
            report[p.name] = err.tolist()
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("fits", type=Path)
    p.add_argument("year", type=int)
    p.add_argument("receipt", type=Path)
    args = p.parse_args()
    torch.set_num_threads(1)
    with torch.no_grad():
        result = audit(args.cache, args.fits, args.year)
    with open(args.receipt, "x") as f:
        json.dump(result, f, sort_keys=True, indent=2)
