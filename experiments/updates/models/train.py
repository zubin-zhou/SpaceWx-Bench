"""Fit the four annual services. No test targets or score computations here."""

import argparse
import ctypes
import os
from pathlib import Path
import sys
import time
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "refresh"))
import entrant as e
from windows import check, save, sha, array_id, read, SEEDS

YEARS = (1993, 1994, 1995, 1996, 2022, 2023, 2024, 2025)
METHODS = ("grud", "carry", "tcn", "itrans")
VIEWS = ("h48", "h48_24D", "h48_24W", "h48_24B")
WIDTH = 32


class TemporalBlock(nn.Module):
    """The residual block from experiments/epochs/neural.py."""

    def __init__(self, dilation):
        super().__init__()
        self.d = dilation
        self.map = nn.Linear(3 * WIDTH, WIDTH)
        self.norm = nn.LayerNorm(WIDTH)

    def forward(self, x):
        z = self.norm(x)
        left = [F.pad(z[:, :-k], (0, 0, k, 0)) for k in [2 * self.d, self.d]]
        return x + F.gelu(self.map(torch.cat(left + [z], dim=-1)))


class TCN(nn.Module):
    def __init__(self):
        super().__init__()
        self.embed = nn.Linear(15, WIDTH)
        self.blocks = nn.Sequential(*(TemporalBlock(d) for d in (1, 2, 4, 8, 16, 32)))
        self.head = nn.Sequential(nn.LayerNorm(WIDTH), nn.Linear(WIDTH, 4))

    def forward(self, f):
        return self.head(
            self.blocks(self.embed(F.pad(f[:, :, :15], (0, 0, 24, 0))))[:, -1]
        )


class Inverted(nn.Module):
    """iTransformer, classification backbone with multi-task projection."""

    def __init__(self):
        super().__init__()
        self.project = nn.Sequential(nn.Linear(48, 128), nn.Dropout(0.1))
        self.blocks = nn.Sequential(
            *(
                nn.TransformerEncoderLayer(
                    128, 8, 512, 0.1, "gelu", batch_first=True, norm_first=False
                )
                for _ in range(2)
            )
        )
        self.head = nn.Sequential(
            nn.LayerNorm(128),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Flatten(1),
            nn.Linear(15 * 128, 4),
        )

    def forward(self, f):
        return self.head(self.blocks(self.project(f[:, :, :15].transpose(1, 2))))


class Recurrent(nn.Module):
    """GRU-D (Che et al., 2018), with explicit channel permission."""

    def __init__(self, decay):
        super().__init__()
        self.decay = decay
        self.wx = nn.Parameter(torch.full((5,), 0.05))
        self.bx = nn.Parameter(torch.zeros(5))
        self.wh = nn.Linear(5, 64)
        nn.init.uniform_(self.wh.weight, 0.0, 0.01)
        nn.init.zeros_(self.wh.bias)
        self.inputs = nn.Linear(15, 192)
        self.gates = nn.Linear(64, 128, bias=False)
        self.cand = nn.Linear(64, 64, bias=False)
        self.head = nn.Linear(64, 4)

    def forward(self, f):
        x, mask, perm, last, age = f.transpose(0, 1).contiguous().chunk(5, dim=-1)
        if self.decay:
            last = last * torch.exp(-F.relu(age * self.wx + self.bx))
            factor = torch.exp(-F.relu(self.wh(age))).unbind()
        x = x + (1 - mask) * last
        inputs = self.inputs(torch.cat((x, mask, perm), -1))
        h = x.new_zeros(len(f), 64)
        for t, u in enumerate(inputs.unbind()):
            if self.decay:
                h = h * factor[t]
            r, z = torch.sigmoid(u[:, :128] + self.gates(h)).chunk(2, -1)
            proposal = torch.tanh(u[:, 128:] + self.cand(r * h))
            h = torch.lerp(h, proposal, z)
        return self.head(h)


def network(name):
    if name in ("grud", "carry"):
        return Recurrent(name == "grud")
    return {"tcn": TCN, "itrans": Inverted}[name]()


def features(x, mu, sd, name):
    """Apply permissions and erasure before constructing ANY derived feature."""
    perm = e.VIEWS["h48_24W" if name == "gap" else name][:, 24:].T
    a = np.where(perm, (x[:, :, 24:].transpose(0, 2, 1) - mu) / sd, np.nan)
    if name == "gap":
        a[:, -6:, 1:] = np.nan
    ok = np.isfinite(a)
    val = np.where(ok, a, 0.0)
    t = np.arange(48, dtype=np.int32)[None, :, None]
    prev = np.maximum.accumulate(np.where(ok, t, -1), axis=1)
    prev = np.pad(prev[:, :-1], ((0, 0), (1, 0), (0, 0)), constant_values=-1)
    last = np.where(
        perm & (prev >= 0), np.take_along_axis(val, np.maximum(prev, 0), axis=1), 0.0
    )
    age = (t - np.maximum(prev, 0)) * perm
    return np.concatenate(
        (val, ok, np.broadcast_to(perm, ok.shape), last, age), 2
    ).astype("<f4")


def data(cache, year, device):
    x, y = e.fit_examples(cache, year, VIEWS[-1])
    mu, sd = np.nanmean(x, axis=(0, 2)), np.nanstd(x, axis=(0, 2))
    loc, scale = y[:, :2].mean(0), y[:, :2].std(0)
    check((sd > 0).all() and (scale > 0).all(), "training scale")
    y[:, :2] = (y[:, :2] - loc) / scale
    train = torch.stack(
        [torch.from_numpy(features(x, mu, sd, v)).to(device) for v in VIEWS]
    )
    test = []
    for v in (*VIEWS, "gap"):
        raw = np.stack(
            [z for _, z in e.scheduled(cache, year, VIEWS[2] if v == "gap" else v)]
        )
        test.append(torch.from_numpy(features(raw, mu, sd, v)).to(device))
    return (
        train,
        torch.as_tensor(y, dtype=torch.float32, device=device),
        test,
        loc,
        scale,
    )


def fit(year, method, seed, data, folder):
    start = time.monotonic()
    train, label, test, loc, scale = data
    rng = np.random.default_rng(seed)
    torch.manual_seed(seed)
    model = network(method).to(train.device)
    optim = torch.optim.AdamW(
        model.parameters(), lr=0.001, weight_decay=0.01, foreach=True
    )
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(optim, 11, eta_min=0.00005)
    losses = []
    schedule = []
    for epoch in range(12):
        model.train()
        order = rng.permutation(len(label))
        view = rng.integers(4, size=len(label))
        schedule.append(array_id(np.stack([order, view]), "<i8"))
        total = label.new_zeros(())
        for idx, v in zip(
            torch.from_numpy(order).to(train.device).split(1024),
            torch.from_numpy(view).to(train.device).split(1024),
        ):
            optim.zero_grad(set_to_none=True)
            pred = model(train[v, idx])
            y = label[idx]
            loss = F.mse_loss(
                pred[:, :2], y[:, :2]
            ) + F.binary_cross_entropy_with_logits(pred[:, 2:], y[:, 2:])
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optim.step()
            total += loss.detach() * len(idx)
        losses.append(float(total / len(label)))
        check(np.isfinite(losses[-1]), "loss")
        print(
            year,
            method,
            seed,
            epoch + 1,
            round(losses[-1], 6),
            int(time.monotonic() - start),
            flush=True,
        )
        if epoch < 11:
            sched.step()
    model.eval()
    with torch.no_grad():
        pred = torch.stack(
            [torch.cat([model(z) for z in t.split(1024)]) for t in test], dim=1
        )
        pred[:, :, 2:] = pred[:, :, 2:].sigmoid()
        a = pred.cpu().numpy().astype("<f8")
    a[:, :, :2] = a[:, :, :2] * scale + loc
    check(np.isfinite(a).all(), "prediction")
    key = folder / f"{year}_{method}_{seed}"
    with key.with_suffix(".npy").open("xb") as f:
        np.save(f, a, allow_pickle=False)
    with key.with_suffix(".npz").open("xb") as f:
        np.savez(
            f, **{k: z.detach().cpu().numpy() for k, z in model.state_dict().items()}
        )
    save(
        key.with_suffix(".json"),
        dict(
            year=year,
            method=method,
            seed=seed,
            parameters=sum(
                z.numel()
                for z in model.parameters()
                if method != "carry"
                or z is not model.wx
                and z is not model.bx
                and all(z is not w for w in model.wh.parameters())
            ),
            loss=losses,
            schedule=schedule,
            train=len(label),
            test=len(a),
            prediction=sha(key.with_suffix(".npy")),
            weights=sha(key.with_suffix(".npz")),
            code=sha(HERE / "train.py"),
            lock=sha(HERE / "lock.json"),
            torch=str(torch.__version__),
            numpy=np.__version__,
            device=str(train.device),
            hip=torch.version.hip,
        ),
    )


def verify():
    lock = read(HERE / "lock.json")
    check(lock["design"] == sha(HERE / "PLAN.md"), "design")
    for k, v in lock["refresh"].items():
        check(sha(e.HERE / k) == v, k)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("years", nargs="+", type=int, choices=YEARS)
    p.add_argument("--device", default="cpu", choices=("cpu", "cuda"))
    p.add_argument("--hip-bus")
    args = p.parse_args()
    verify()
    if args.hip_bus:
        buf = ctypes.create_string_buffer(32)
        check(
            torch.cuda.device_count() == 1
            and ctypes.CDLL("libamdhip64.so").hipDeviceGetPCIBusId(buf, 32, 0) == 0
            and buf.value.decode().lower() == args.hip_bus.lower(),
            "device",
        )
    torch.backends.mha.set_fastpath_enabled(False)
    torch.backends.cuda.enable_flash_sdp(False)
    torch.backends.cuda.enable_mem_efficient_sdp(False)
    args.out.mkdir(exist_ok=True)
    for year in args.years:
        arrays = data(args.cache, year, args.device)
        for seed in SEEDS:
            for method in METHODS:
                fit(year, method, seed, arrays, args.out)
