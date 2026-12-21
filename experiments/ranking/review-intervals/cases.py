"""Read the registered paper run without generating new forecasts."""

from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "time-transfer/review"))
from audit_files import PANELS, check, read, data, sha, hour, panel_inputs, weights, observed  # noqa: E402
from decision_intervals import contributions  # noqa: E402

DESIGN = "e838014fa1660e011f59d0454d8b6dd0c99c29994818ffc972b097b24d1260f4"


def proof(run):
    check(sha(HERE / "design.md") == DESIGN, "Different study plan")
    paper = data(run / "paper-verification.json")
    check(paper["status"] == "passed" and paper["tables"] == 75, "Run the full paper replay")
    for key in ("verification.json", "review/choice-seal.json", "review/verification.json"):
        check(paper["proofs"][key] == sha(run / key), "Check the paper run " + key)
    for item in ("transfer/scoring.json", "transfer/winner-check.json"):
        check(
            sha(run / item) == data(run / "verification.json")["proofs"][item],
            "Changed transfer study",
        )
    check(
        data(run / "transfer/scoring.json")["forecast_seal_sha256"]
        == sha(run / "transfer/forecast-seal.json"),
        "Transfer forecasts changed",
    )
    check(
        data(run / "review/verification.json")["outputs"]["by-phase.csv"]
        == sha(run / "review/by-phase.csv"),
        "Changed prior study",
    )
    return sha(run / "paper-verification.json")


@dataclass
class Series:
    panel: str
    phase: str
    spec: str
    limits: tuple
    t: np.ndarray
    g: np.ndarray
    p: np.ndarray
    y: np.ndarray

    def measure(self):
        ok = np.isfinite(self.y)
        return Series(
            self.panel,
            self.phase,
            self.spec,
            self.limits,
            self.t[ok],
            self.g[ok],
            self.p[ok],
            self.y[ok],
        )

    def key(self, days):
        return f"{self.panel}-{self.phase}-{self.spec}-{days}"

    def inputs(self):
        w = weights(self.g)
        return (*contributions(self.p, w), w[:, None] * np.ptp(self.p, axis=2))

    def validate(self):
        n = len(self.t)
        check(
            n > 0 and self.p.shape == (n, 2, 3) and self.y.shape == self.g.shape == (n,),
            "Unequal panel dimensions",
        )
        check(
            np.all(np.diff(self.t) > 0) and np.isfinite(self.p).all() and not np.isinf(self.y).any(),
            "Clock or input error",
        )
        check(
            np.nanmin(self.y) >= self.limits[0] and np.nanmax(self.y) <= self.limits[1],
            "Recorded outcome outside the planned box",
        )


def fields(rows, names):
    return np.array([[float(r[k] or "nan") for k in names] for r in rows])


def scalar(run, task):
    grid = run / "calendar"
    if task == "wind":
        root = grid / "input-grid/d1"
        check(
            sha(root / "ledger.csv") == data(root / "receipt.json")["outputs"]["ledger.csv"],
            "Wind ledger",
        )
        labels = read(root / "ledger.csv")
        direct = fields(labels, ["filled_nt", "strict_nt", "field_nt"])
        # The ledger carries values even when this service abstains. Use
        # the issued field-only file to apply the 24-complete-bin rule.
        path = run / "study/wind-field24.csv"
        check(sha(path) == data(run / "study/manifest.json")["outputs"][path.name], "Field-only file")
        provided = {(r["issue_utc"], r["target_utc"]): float(r["prediction"]) for r in read(path)}
        check(len(provided) == 650, "Field-only issuance")
        for j, row in enumerate(labels):
            served = provided.pop((row["issue_utc"], row["target_utc"]), None)
            if served is None:
                direct[j, 2] = np.nan
            else:
                check(abs(served - direct[j, 2]) <= 1.0e-10, "Field-only prediction")
        check(not provided, "Off-grid Wind predictions")
        backup = fields(labels, ["persistence_nt", "strong_nt"])
        check(
            np.allclose(
                np.where(np.isfinite(direct[:, 2]), direct[:, 2], backup[:, 0]),
                backup[:, 1],
                rtol=0,
                atol=1.0e-10,
            ),
            "Wind backup",
        )
        limits = (0.0, 100.0)
        expected = (692, 671, 500, 72, 48)
    else:
        root = grid / "dst-grid"
        labels = read(root / "inputs/grid.csv")
        check(
            sha(root / "inputs/grid.csv")
            == "366ad629e3ff70296efa5c6901c44b30fce3ac16ee2fa0a80300236316e8349a",
            "Dst verification grid",
        )
        baseline = root / "baselines"
        check(
            sha(baseline / "grid.csv") == data(baseline / "receipt.json")["output"]["grid"]["sha256"],
            "Dst tree",
        )
        ridge = run / "dst-ridge"
        check(
            sha(ridge / "ridge.csv") == data(ridge / "receipt.json")["outputs"]["ridge.csv"],
            "Dst Ridge",
        )
        tree = read(baseline / "grid.csv")
        reg = read(ridge / "ridge.csv")
        check(
            len(tree) == len(reg) == len(labels)
            and all(
                a["issue_utc"] == b["issue_utc"] == c["issue_utc"]
                and a["target_utc"] == c["target_utc"]
                and float(a["latest_dst"]) == float(b["latest_dst"])
                for a, b, c in zip(labels, tree, reg)
            ),
            "Dst key mismatch",
        )
        direct = np.column_stack(
            [fields(tree, ["native_tree", "strict_tree"]), fields(reg, ["prediction"])]
        )
        backup = np.column_stack([fields(tree, ["latest_dst"]), direct[:, 2]])
        limits = (-600.0, 200.0)
        expected = (8760, 8760, 8055, 24, 3)
    n, measured, strict, lead, step = expected
    t = np.array([hour(e["target_utc"]) for e in labels])
    y = fields(labels, ["truth_nt"])[:, 0]
    check(
        len(t) == n
        and np.isfinite(y).sum() == measured
        and all(hour(r["issue_utc"]) + lead == s for r, s in zip(labels, t))
        and np.all(np.diff(t) == step),
        "Grid clock",
    )
    check(
        np.isfinite(direct[:, 1]).sum() == strict
        and np.isfinite(direct[:, 0]).all()
        and np.isfinite(backup).all(),
        "Grid issuance",
    )
    p = np.where(np.isfinite(direct[:, None, :]), direct[:, None, :], backup[:, :, None])
    for mul, name in [(1, "base"), (2, "wide")]:
        yield Series(
            task, "grid", name, tuple(mul * x for x in limits), t, np.zeros(n, dtype=int), p, y
        )


def panels(args):
    for task in PANELS:
        t, g, p = panel_inputs(args, task)
        stream = observed(args.cache, task)
        y = np.array([stream.get(k, np.nan) for k in t])
        for h in [*range(24), -1]:
            take = (t % 24 == h) if h >= 0 else np.ones(len(t), dtype=bool)
            phase = f"{h:02}" if h >= 0 else "pooled"
            x = Series(task, phase, "base", (125.0, 1000.0), t[take], g[take], p[take], y[take])
            x.validate()
            yield x
    for task in ("wind", "dst"):
        for x in scalar(args.run, task):
            x.validate()
            yield x
