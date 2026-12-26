"""Fit the reference services on a prepared proxy study or the packaged OMNI probabilities."""

import hashlib
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace as Obj

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/choice/src"))
from spacewx.selection import ridge
from train import log_odds, logistic
from wx_metrics import read_csv, require


def inputs(study):
    with np.load(study / "clock.npz") as f:
        digest = hashlib.sha256(b"".join(f[k].tobytes() for k in sorted(f.files)))
        require(
            digest.hexdigest()
            == "a4e40526c62002a33d25e884dc62758bc8b5ede8907c9b01150cf0f79602ae93",
            "Wrong clock or input selection",
        )
        c = Obj(**dict(f))
    f = study / "hourly.npz"
    with np.load(f) as sealed:
        require("product" in sealed and str(sealed["product"]) == "P" and
                np.array_equal(sealed["A"][:,0], sealed["Q"][:,0]),
                "Rebuild this study with the registered OMNI2 Dst column.")
    require(
        hashlib.sha256(f.read_bytes()).hexdigest() == (study / "hourly.sha256").read_text().strip(),
        "Run the observation-history prepare step again",
    )
    with np.load(f) as z:
        u = c.issue.astype("U13").astype("datetime64[h]")
        ix = (u - z["t0"]).astype(int)[:, None] - np.arange(25, 1, -1)
        require(ix.min() >= 0 and ix.max() < len(z["Q"]), "Observation clock changed")
        x, proxy = z["Q"][ix], z["nQ"]
    _, speed, density, bz, _ = x.transpose(2, 0, 1)
    bs = np.maximum(-bz, 0)
    channels = np.dstack([x, bs, bs * speed / 1000, density * (speed / 400) ** 2])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        stats = np.column_stack(
            [
                channels[:, -1],
                np.nanmean(channels[:, -6:], 1),
                np.nanmean(channels, 1),
                np.nanmin(channels, 1),
                np.nanmax(channels, 1),
                np.isnan(channels).mean(1),
            ]
        )
    return c, proxy, stats


def rebuild(study):
    # Observation histories still come from the verified provider study.
    # Bind the upstream score to the pre-test fit on the same ordered keys.
    c, _, history = inputs(study)
    import io
    sys.path.insert(0, str(ROOT))
    from analysis.tools.frozen import read_member
    with np.load(io.BytesIO(read_member("calls.npz"))) as fit_data:
        for key in ("issue", "target", "code"):
            np.testing.assert_array_equal(getattr(c, key), fit_data[key])
        proxy = fit_data["nQ"]
    rows = read_csv(study / "walk/data/queries.csv")
    return fit(c, proxy, history, rows)


def packaged(split):
    """Use the released D7 inputs and backup editions. No provider files or test labels."""
    # Training imports prepend other directories. Resolve entrant's local replay.py
    # ahead of the unrelated repository launcher, which the starter omits.
    paths = sys.path.copy()
    try:
        sys.path.insert(0, str(ROOT / "experiments/choice/src"))
        from entrant import queries
    finally:
        sys.path[:] = paths

    parts = (split.train, split.val, split.test)
    require(split.test.y is None, "Unlabelled forecasts expected")
    a = np.concatenate([part.x for part in parts])
    c = Obj(
        issue=np.concatenate([part.issue for part in parts]),
        target=np.concatenate([part.target for part in parts]),
        code=np.repeat(np.arange(3), [len(part) for part in parts]),
        train=split.train.y, valid=split.val.y, b=a[:, 1], h=a[:, 2],
    )
    rows = list(queries())
    data, _ = fit(c, a[:, 0], None, rows)
    # Namespace the keys so a CSV for a private proxy study fails on OMNI and vice versa.
    data["ids"] = np.array(["omni-" + v for v in data["ids"].astype(str)])
    return data


def fit(c, proxy, history, rows):
    keys = {(u, t): i for i, (u, t) in enumerate(zip(c.issue, c.target))}
    idx = np.array([keys[r["issue_utc"], r["target_utc"]] for r in rows])
    b = np.array([round(float(r["bulletin_kp"]) * 3) for r in rows])
    tr, va = c.code == 0, c.code == 1
    fb = np.empty_like(proxy)
    x = log_odds(proxy)[:, None]
    for lead in (24, 48):
        use = c.h == lead
        pick = tr & use & (c.target >= "2023-01-03")
        require(pick.sum() == 2904, "Fallback calendar changed")
        fb[use] = logistic(x[pick], c.train[pick[tr]], x[use])[0]
    data = {
        "fallback": fb,
        "proxy": proxy,
        "index": idx.astype("i4"),
        "thirds": b.astype("i1"),
        "ids": np.array([r["id"] for r in rows], dtype="S24"),
    }
    names = ("Bulletin", "Probability")
    if history is not None:
        names += ("History", "Both")
    else:
        np.testing.assert_allclose(proxy[idx], [float(r["native"]) for r in rows], rtol=0, atol=1e-10)
    for name in names:
        a = np.c_[c.b, c.h]
        if name in ("Probability", "Both"):
            a = np.c_[proxy, a]
        if name in ("History", "Both"):
            a = np.c_[a, history]
        train = Obj(
            x=a[tr], mask=np.isfinite(a[tr]), y=c.train, weight=np.full(tr.sum(), 1 / tr.sum())
        )
        fits = [ridge(train, k, True) for k in (0.001, 0.1, 1.0)]
        fn = min(fits, key=lambda f: np.mean((f(Obj(x=a[va])) - c.valid) ** 2))
        features = a[idx].copy()
        features[:, int(name in ("Probability", "Both"))] = b
        prob = fn(Obj(x=features))
        same = c.b[idx] == b
        prob[same] = fn(Obj(x=a))[idx[same]]
        if name == "Bulletin":
            for lead in (24, 48):
                for value in np.unique(b):
                    use = (c.h[idx] == lead) & (b == value)
                    if np.any(use & same):
                        prob[use] = prob[use & same][0]
        data[name] = prob
    return data, history
