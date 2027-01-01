"""C2: geomagnetic-index (Dst / Kp) forecasting from OMNI history.

Builds lagged-feature supervised-learning datasets from the aligned,
masked dataset produced by :mod:`alphasolar.data.builder`, trains the
baselines in :mod:`alphasolar.baselines` at several lead times, and
reports RMSE / MAE / Pearson r per lead time, split by the dataset's own
train/val/test/buffer labels (so there is no leakage beyond what the
builder already guarantees).

Anti-leakage: for a forecast made at origin time ``t`` with lead ``L``
hours, the feature lags cover ``[t - history_hours + 1, t]`` and the label
is the target value at ``t + L``; rows are dropped if any required value
is missing (masked), never interpolated.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

DEFAULT_FEATURES = (
    "omni__plasma_speed",
    "omni__proton_density",
    "omni__bz_gsm",
    "omni__field_mag_avg",
)


@dataclass
class ForecastTaskConfig:
    target: str  # e.g. "dst__dst" or "kp__kp"
    feature_vars: tuple[str, ...] = DEFAULT_FEATURES
    history_hours: int = 24  # number of lag *steps*, each cadence_hours apart
    lead_hours: tuple[int, ...] = (1, 3, 6, 24)
    # Kp is natively 3-hourly; after the builder's 1h resampling it is NaN at
    # non-multiples of 3, so lags must step in units of cadence_hours or every
    # row gets dropped by dropna(). Lead times must be multiples of this.
    cadence_hours: int = 1

    def all_feature_cols(self) -> list[str]:
        # Target is always included first and at lag 0 (see PersistenceBaseline).
        cols = [self.target] + [f for f in self.feature_vars if f != self.target]
        return cols


def build_lagged_frame(ds: xr.Dataset, cfg: ForecastTaskConfig, lead: int) -> pd.DataFrame:
    """Build one ``[lag features..., y, hour_of_day, split]`` frame for a given lead time."""
    cols = cfg.all_feature_cols()
    df = ds[list(cols) + ["split"]].to_dataframe()

    lagged = {}
    for col in cols:
        for lag in range(cfg.history_hours):
            lagged[f"{col}_lag{lag}"] = df[col].shift(lag * cfg.cadence_hours)
    out = pd.DataFrame(lagged, index=df.index)

    out["y"] = df[cfg.target].shift(-lead)
    out["hour_of_day"] = df.index.get_level_values("time").hour
    out["split"] = df["split"]
    return out.dropna()


def xy_for_split(frame: pd.DataFrame, split_name: str, n_features: int, history_hours: int):
    sub = frame[frame["split"] == split_name]
    lag_cols = [c for c in frame.columns if c not in ("y", "hour_of_day", "split")]
    X = sub[lag_cols].to_numpy(dtype=np.float32)
    y = sub["y"].to_numpy(dtype=np.float32)
    meta = {"hour_of_day": sub["hour_of_day"].to_numpy(dtype=np.int64)}
    return X, y, meta


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    err = y_pred - y_true
    rmse = float(np.sqrt(np.mean(err**2)))
    mae = float(np.mean(np.abs(err)))
    if np.std(y_true) > 0 and np.std(y_pred) > 0:
        r = float(np.corrcoef(y_true, y_pred)[0, 1])
    else:
        r = float("nan")
    return {"rmse": rmse, "mae": mae, "pearson_r": r, "n": int(len(y_true))}


def make_baselines(n_features: int, history_hours: int) -> dict:
    from alphasolar.baselines.climatology import ClimatologyBaseline
    from alphasolar.baselines.linear import RidgeBaseline
    from alphasolar.baselines.lstm import LSTMBaseline
    from alphasolar.baselines.mlp import MLPBaseline
    from alphasolar.baselines.persistence import PersistenceBaseline

    return {
        "persistence": PersistenceBaseline(),
        "climatology": ClimatologyBaseline(),
        "ridge": RidgeBaseline(alpha=1.0),
        "mlp": MLPBaseline(hidden=64, epochs=150),
        "lstm": LSTMBaseline(n_features=n_features, history_hours=history_hours, epochs=60),
    }


def run(ds: xr.Dataset, cfg: ForecastTaskConfig) -> dict:
    """Train+evaluate all baselines at every lead time in ``cfg.lead_hours``.

    Returns ``{lead: {baseline_name: metrics_dict}}`` evaluated on the test
    split (and, for reference, val).
    """
    n_features = len(cfg.all_feature_cols())
    results: dict[int, dict] = {}

    for lead in cfg.lead_hours:
        frame = build_lagged_frame(ds, cfg, lead)
        X_train, y_train, meta_train = xy_for_split(frame, "train", n_features, cfg.history_hours)
        X_val, y_val, meta_val = xy_for_split(frame, "val", n_features, cfg.history_hours)
        X_test, y_test, meta_test = xy_for_split(frame, "test", n_features, cfg.history_hours)

        lead_result = {"n_train": len(y_train), "n_val": len(y_val), "n_test": len(y_test)}
        if len(y_train) < 10 or len(y_test) < 1:
            results[lead] = lead_result
            continue

        baselines = make_baselines(n_features, cfg.history_hours)
        for name, model in baselines.items():
            model.fit(X_train, y_train, meta_train)
            lead_result[name] = {
                "test": compute_metrics(y_test, model.predict(X_test, meta_test)),
            }
            if len(y_val) > 0:
                lead_result[name]["val"] = compute_metrics(y_val, model.predict(X_val, meta_val))
        results[lead] = lead_result

    return results


def results_to_markdown(target: str, results: dict) -> str:
    lines = [f"# Geomagnetic forecast baselines: target = `{target}`", ""]
    for lead, lead_result in results.items():
        lines.append(f"## Lead = {lead}h (n_train={lead_result.get('n_train')}, "
                      f"n_test={lead_result.get('n_test')})")
        lines.append("")
        lines.append("| baseline | RMSE | MAE | Pearson r | n_test |")
        lines.append("|---|---|---|---|---|")
        for name, metrics in lead_result.items():
            if name in ("n_train", "n_val", "n_test") or "test" not in metrics:
                continue
            m = metrics["test"]
            lines.append(f"| {name} | {m['rmse']:.3f} | {m['mae']:.3f} | {m['pearson_r']:.3f} | {m['n']} |")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    import argparse

    from alphasolar.data.builder import load_dataset

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", required=True, help="path to a dataset.zarr built by alphasolar.data.builder")
    p.add_argument("--target", default="dst__dst", choices=["dst__dst", "kp__kp"])
    p.add_argument("--history-hours", type=int, default=24)
    p.add_argument("--leads", type=int, nargs="+", default=[1, 3, 6, 24])
    p.add_argument("--out-dir", default="outputs")
    args = p.parse_args(argv)

    ds = load_dataset(args.dataset)
    cadence_hours = 3 if args.target == "kp__kp" else 1
    cfg = ForecastTaskConfig(
        target=args.target,
        history_hours=args.history_hours,
        lead_hours=tuple(args.leads),
        cadence_hours=cadence_hours,
    )
    results = run(ds, cfg)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = args.target.replace("__", "_")
    (out_dir / f"geomag_forecast_{tag}.json").write_text(json.dumps(results, indent=2, default=str))
    (out_dir / f"geomag_forecast_{tag}.md").write_text(results_to_markdown(args.target, results))
    print(f"Wrote outputs/geomag_forecast_{tag}.json and .md")


if __name__ == "__main__":
    main()
