"""Run the D2 W entrant. No-argument mode trains and tests on invented data."""

import argparse, csv, sys, json, hashlib, time, platform
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "refresh"))
import entrant as e
from windows import grid, hour, stamp, SEEDS, VIEWS, check, save, sha

VIEW = "h48_24W"


def observed(x):
    check(
        x.ndim == 3 and x.shape[1:] == (5, 72) and np.isnan(x[:, ~VIEWS[VIEW]]).all(),
        "Outside W",
    )
    a = x[:, :, 24:]
    check(
        np.isfinite(a[:, 0, :24]).all() and not np.isinf(a).any(),
        "Missing old Dst or invalid wind",
    )
    return a


class Scale:
    """Fit on train only. Test examples are transformed one at a time."""

    def __init__(self, x, y):
        z = observed(x)
        self.mu = np.nanmean(z, axis=(0, 2), keepdims=True)
        self.sd = np.nanstd(z, axis=(0, 2), keepdims=True)
        self.center = y[:, :2].mean(0)
        self.spread = y[:, :2].std(0)
        check(
            np.isfinite(self.mu).all()
            and (self.sd > 0).all()
            and (self.spread > 0).all(),
            "Degenerate fit",
        )

    def inputs(self, x):
        z = observed(x)
        scaled = (z - self.mu) / self.sd
        arr = np.concatenate([np.nan_to_num(scaled), np.isfinite(z)], axis=1)
        return torch.tensor(arr.transpose(0, 2, 1).copy(), dtype=torch.float32)

    def targets(self, y):
        a = y.copy()
        a[:, :2] = (a[:, :2] - self.center) / self.spread
        return torch.tensor(a, dtype=torch.float32)

    def restore(self, out):
        z = out.detach().cpu().double().numpy().copy()
        z[:, :2] = z[:, :2] * self.spread + self.center
        z[:, 2:] = torch.sigmoid(out[:, 2:]).detach().cpu().numpy()
        return z


class Hours(Dataset):
    def __init__(self, x, y, scale):
        check(
            len(x) == len(y) and y.shape == (len(x), 4) and np.isfinite(y).all(),
            "Targets",
        )
        self.x, self.y = scale.inputs(x), scale.targets(y)

    def __len__(self):
        return len(self.y)

    def __getitem__(self, index):
        return self.x[index], self.y[index]


def split(year):
    keys, _, cut = grid(year)
    val = hour(year - 1) + 72
    tr = keys + 4 < hour(year - 2, 12, 5)
    dev = keys >= val
    check(keys[tr][-1] + 4 < keys[dev][0] - 97 and keys[dev][-1] + 4 < cut, "Embargo")
    return tr, dev


def development(cache, year):
    x, y = e.fit_examples(cache, year, VIEW)
    tr, dev = split(year)
    norm = Scale(x[tr], y[tr])
    return (Hours(x[tr], y[tr], norm), Hours(x[dev], y[dev], norm), norm)


class Patches(nn.Module):
    def __init__(self):
        super().__init__()
        self.embed = nn.Linear(60, 32)
        self.positions = nn.Parameter(torch.randn(1, 8, 32) * 0.02)
        self.layer = nn.TransformerEncoderLayer(
            32, 4, 64, 0.0, activation="gelu", batch_first=True, norm_first=True
        )
        self.out = nn.Sequential(nn.LayerNorm(32), nn.Flatten(), nn.Linear(256, 4))

    def forward(self, x):
        return self.out(self.layer(self.embed(x.reshape(-1, 8, 60)) + self.positions))


def objective(out, y):
    return nn.functional.mse_loss(
        out[:, :2], y[:, :2]
    ) + nn.functional.binary_cross_entropy_with_logits(out[:, 2:], y[:, 2:])


def fit(x, y, seed, epochs=10, model=Patches):
    torch.manual_seed(seed)
    norm = Scale(x, y)
    data = Hours(x, y, norm)
    batches = DataLoader(
        data,
        batch_size=512,
        shuffle=True,
        generator=torch.Generator().manual_seed(seed),
    )
    net = model()
    optim = torch.optim.AdamW(
        net.parameters(), lr=0.001, weight_decay=0.01, foreach=False
    )
    curve = []
    for _ in range(epochs):
        total = 0.0
        for bx, by in batches:
            optim.zero_grad(set_to_none=True)
            loss = objective(net(bx), by)
            loss.backward()
            optim.step()
            total += float(loss.detach()) * len(bx)
        curve.append(total / len(data))
        check(np.isfinite(curve[-1]), "Non-finite fit")
    net.eval()

    @torch.no_grad()
    def predict_one(a):
        return norm.restore(net(norm.inputs(a[None])))[0]

    return predict_one, dict(
        seed=seed,
        train_loss=curve,
        n=len(data),
        parameters=sum(p.numel() for p in net.parameters()),
    )


def configure():
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    # Same attention path in evaluation and training.
    torch.backends.mha.set_fastpath_enabled(False)


def smoke():
    rng = np.random.default_rng(31)
    x = rng.normal(size=(173, 5, 72))
    x[:, ~VIEWS[VIEW]] = np.nan
    x[::4, 1, 62:66] = np.nan
    y = np.column_stack(
        [rng.normal(size=(173, 2)), rng.binomial(1, 0.2, size=(173, 2))]
    ).astype(float)
    fun, log = fit(x[:120], y[:120], 11, 1)
    pred = np.array([e.valid(fun(v)) for v in x[132:]])
    check(np.array_equal(pred[0], fun(x[132])), "History dependence")
    print(
        "SYNTHETIC ONLY | train 120 | validation 12 reserved | test 41 | shapes",
        pred.shape,
        "| parameters",
        log["parameters"],
        "| MSE",
        ((pred - y[132:]) ** 2).mean(0),
    )


def submit(cache, year, folder, seeds=SEEDS):
    configure()
    folder.mkdir(parents=True, exist_ok=False)
    x, y = e.fit_examples(cache, year, VIEW)
    logs = []
    for seed in seeds:
        tic = time.monotonic()
        one, desc = fit(x, y, seed)
        out = folder / f"{seed}.csv"
        e.emit(cache, year, VIEW, out, one)
        desc["digest"] = sha(out)
        logs.append(desc)
        print("sealed", year, seed, round(time.monotonic() - tic, 1), flush=True)
    members = []
    for seed in seeds:
        with (folder / f"{seed}.csv").open() as f:
            members.append(e.read_submission(f, year, VIEW))
    file = folder / "mean.csv"
    with file.open("x", newline="") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(e.HEADER)
        for v, row in zip(grid(year)[1], np.mean(members, axis=0)):
            wr.writerow([*e.key(year, VIEW, v), *e.valid(row)])
    save(
        folder / "sealed.json",
        dict(
            year=year,
            view=VIEW,
            members=logs,
            mean=sha(file),
            program=sha(Path(__file__)),
            python=platform.python_version(),
            torch=str(torch.__version__),
            numpy=np.__version__,
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path)
    cli.add_argument("--year", type=int, choices=range(1975, 2026), default=2024)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    if args.cache is None and args.out is None:
        configure()
        smoke()
    elif args.cache is None or args.out is None:
        cli.error("Provide both --cache and --out")
    else:
        submit(args.cache, args.year, args.out)
        e.grade(args.cache, args.year, VIEW, args.out / "mean.csv", args.out / "scores")
