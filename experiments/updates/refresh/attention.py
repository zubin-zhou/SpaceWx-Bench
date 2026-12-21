"""Fit a shared variable-token attention model under randomized data availability.
Training reads only the dated inputs and labels passed by the fold generator.
"""

import ctypes
import os
from pathlib import Path
import sys
import time

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

from windows import (
    arguments,
    HERE,
    PLAN,
    archive,
    arrays,
    check,
    sha,
    read,
    save,
    array_id,
    verify,
    receipt,
    GROUPS,
    NAMES,
    SEEDS,
    VIEWS,
)

WIDTH = 64
EPOCHS = 20
BATCH = 512
MASKS = np.stack(list(VIEWS.values()))


def make_device(label, pci):
    if label == "cpu":
        check(pci is None, "PCI check requires HIP")
        return torch.device(label)
    check(torch.cuda.is_available() and torch.cuda.device_count() == 1, "Expose exactly one device")
    if pci:
        check(torch.version.hip is not None, "HIP required")
        hip = ctypes.CDLL("libamdhip64.so")
        buf = ctypes.create_string_buffer(32)
        check(
            hip.hipDeviceGetPCIBusId(buf, 32, 0) == 0 and buf.value.decode().lower() == pci.lower(),
            "Wrong accelerator",
        )
    return torch.device("cuda:0")


class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.pre = nn.LayerNorm(WIDTH)
        self.qkv = nn.Linear(WIDTH, 3 * WIDTH)
        self.output = nn.Linear(WIDTH, WIDTH)
        self.ff = nn.Sequential(
            nn.LayerNorm(WIDTH), nn.Linear(WIDTH, 128), nn.GELU(), nn.Linear(128, WIDTH)
        )

    def forward(self, x):
        q, k, v = self.qkv(self.pre(x)).reshape(len(x), 5, 3, 4, 16).permute(2, 0, 3, 1, 4).unbind()
        w = ((q @ k.transpose(-1, -2)) / 4).softmax(-1)
        z = x + self.output((w @ v).transpose(1, 2).reshape(len(x), 5, WIDTH))
        return z + self.ff(z)


class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.proj = nn.Linear(3 * 72, WIDTH)
        self.sensor = nn.Parameter(torch.randn(1, 5, WIDTH) * 0.02)
        self.encode = nn.Sequential(Block(), Block())
        self.head = nn.Sequential(nn.LayerNorm(WIDTH), nn.Linear(WIDTH, 4))

    def forward(self, x, mask):
        # No normalization, pooling or attention before this exclusion.
        seen = torch.where(mask, x, 0.0)
        offered = torch.cat([seen[:, :, 0], seen[:, :, 1], mask[:, :, 0].to(x.dtype)], dim=2)
        tokens = self.proj(offered) + self.sensor
        return self.head(self.encode(tokens).mean(1))


def scaling(x, y):
    mean = np.nanmean(x, axis=(0, 2))
    scale = np.nanstd(x, axis=(0, 2))
    center = y[:, :2].mean(axis=0)
    spread = y[:, :2].std(axis=0)
    check(np.all(scale > 0) and np.all(spread > 0), "Degenerate training sample")
    return dict(mean=mean, scale=scale, center=center, spread=spread)


def normalized(x, s):
    # Pointwise transform. No statistics of a test batch.
    keep = np.isfinite(x)
    val = np.where(keep, (x - s["mean"][None, :, None]) / s["scale"][None, :, None], 0.0)
    return np.stack((val, keep), axis=2).astype("<f4")


def fit(train, truth, s, seed, device):
    torch.manual_seed(seed)
    g = np.random.default_rng(seed)
    net = Model().to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=0.001, weight_decay=0.01, foreach=True)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS - 1, eta_min=0.00005)
    u = truth.copy()
    u[:, :2] = (u[:, :2] - s["center"]) / s["spread"]
    x = torch.as_tensor(normalized(train, s), device=device)
    y = torch.as_tensor(u, dtype=torch.float32, device=device)
    mask = torch.as_tensor(MASKS[:, :, None, :], device=device)
    losses = []
    steps = 0
    counts = []
    for epoch in range(EPOCHS):
        total = 0.0
        order = torch.as_tensor(g.permutation(len(train)), device=device)
        chosen = g.integers(len(mask), size=len(train))
        counts.append(np.bincount(chosen, minlength=len(mask)).tolist())
        selector = torch.as_tensor(chosen, device=device)
        for ix in order.split(BATCH):
            opt.zero_grad(set_to_none=True)
            view = mask.index_select(0, selector.index_select(0, ix))
            pred = net(x.index_select(0, ix), view)
            target = y.index_select(0, ix)
            loss = (
                F.mse_loss(pred[:, :2], target[:, :2])
                + F.binary_cross_entropy_with_logits(pred[:, 2:], target[:, 2:])
            ) / 2
            loss.backward()
            opt.step()
            steps += 1
            total = total + loss.detach() * len(ix)
        if epoch + 1 < EPOCHS:
            scheduler.step()
        losses.append(float(total) / len(train))
        check(np.isfinite(losses[-1]), "Nonfinite fit")
    return net.eval(), dict(
        steps=steps,
        epochs=EPOCHS,
        examples_per_view=counts,
        train_loss=losses,
        parameters=sum(p.numel() for p in net.parameters()),
    )


def infer(net, test, s, device):
    result = np.empty((len(test), len(VIEWS), 4), dtype="<f4")
    with torch.inference_mode():
        for i, m in enumerate(MASKS):
            visible = np.where(m, test, np.nan)
            xt = torch.as_tensor(normalized(visible, s), device=device)
            mask = torch.as_tensor(m[None, :, None, :], device=device)
            values = torch.cat(
                [net(row, mask.expand(len(row), -1, -1, -1)) for row in xt.split(BATCH)]
            )
            values[:, 2:] = torch.sigmoid(values[:, 2:])
            pred = values.double().cpu().numpy()
            pred[:, :2] = pred[:, :2] * s["spread"] + s["center"]
            result[:, i] = pred
    check(
        np.isfinite(result).all() and ((result[:, :, 2:] >= 0) & (result[:, :, 2:] <= 1)).all(),
        "Invalid prediction",
    )
    return result


def one(root, raw, year, seed, device, config):
    timer = time.monotonic()
    folder = root / str(year)
    status = folder / "sealed.json"
    x, y, z, cal = arrays(raw, year)
    identity = dict(calendar=cal, **config)
    if status.exists():
        old = read(status)
        check(old["identity"] == identity, "Preserve the previous sealed run")
        verify(folder, old["artifacts"])
        print("Checked sealed year", year, flush=True)
        return
    folder.mkdir(exist_ok=False)
    s = scaling(x, y)
    net, report = fit(x, y, s, seed, device)
    pred = infer(net, z, s, device)
    p = folder / "predictions.npy"
    q = folder / "weights.npz"
    np.save(p, pred, allow_pickle=False)
    weights = {k: v.cpu().numpy() for k, v in net.state_dict().items()}
    np.savez_compressed(q, **weights, **s)
    with np.load(q, allow_pickle=False) as file:
        net.load_state_dict({k: torch.from_numpy(file[k]) for k in weights})
        copy = infer(net, z, {k: file[k] for k in s}, device)
    check(np.allclose(copy, pred, rtol=1.0e-5, atol=1.0e-5), "Reload")
    save(
        status,
        dict(
            identity=identity,
            report=report,
            prediction=array_id(pred, "<f4"),
            artifacts=receipt(folder, [p, q]),
        ),
    )
    print(
        year,
        seed,
        "sealed",
        sha(status),
        "seconds",
        round(time.monotonic() - timer, 1),
        "peak MiB",
        round(torch.cuda.max_memory_allocated() / 2**20) if device.type == "cuda" else 0,
        flush=True,
    )


def run(a):
    device = make_device(a.device, a.pci)
    config = dict(
        learner=sha(Path(__file__)),
        calendar_code=sha(HERE / "windows.py"),
        protocol=PLAN,
        names=list(NAMES),
        targets=list(GROUPS),
        seed=a.seed,
        numpy=np.__version__,
        python=sys.version.split()[0],
        torch=str(torch.__version__),
        device=str(device),
    )
    print(config, flush=True)
    raw = archive(a)
    a.out.mkdir(exist_ok=True, parents=True)
    for year in range(a.first, a.last + 1):
        one(a.out, raw, year, a.seed, device, config)


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--pci", help="Verify physical accelerator with HIP")
    p.add_argument("--seed", required=True, type=int, choices=SEEDS)
    run(p.parse_args())
