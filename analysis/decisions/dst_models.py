"""D2 controls. Set DST_METHOD to direct, resid or offsetQuiet before calling wxbench.py."""
import os
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor


def reference(part, name):
    assert tuple(part.columns[-5:]) == (
        "dst_nt_lag2", "speed_kms_lag2", "density_cm3_lag2", "bz_gsm_nt_lag2", "field_nt_lag2"
    )
    dst, speed, density, bz, _ = part.x[:, -5:].astype(float).T
    if name == "direct":
        return np.zeros_like(dst)
    if name == "persistence":
        return dst
    if name not in ("resid", "offsetQuiet"):
        raise ValueError("Use direct, resid, offsetQuiet or persistence")
    good = (speed > 0) & (density > 0) & np.isfinite(speed + density)
    pressure = 7.26*np.sqrt(1.6726219e-6*density*speed**2) - 11
    drive = speed*np.maximum(-bz, 0)*.001
    if name == "resid":
        good &= np.isfinite(drive)
    z = dst - pressure
    for hour in range(1, 27):
        e = drive*np.exp(-hour/6) if name == "resid" else 0.
        tau = 2.4*np.exp(9.74/(4.69+e))
        decay = np.exp(-1/tau)
        z = z*decay - 4.4*np.maximum(0, e-.49)*tau*(1-decay)
    return np.where(good, z+pressure, dst)


def fit(train, rounds, method):
    offset = reference(train, method)
    if method == "persistence":
        return lambda part: reference(part, method)
    model = HistGradientBoostingRegressor(max_leaf_nodes=15, learning_rate=.065, max_bins=127,
                                         early_stopping=False, max_iter=rounds, l2_regularization=2,
                                         min_samples_leaf=60, random_state=17)
    model.fit(train.x.astype(float), train.y-offset, sample_weight=train.weight*len(train.y))
    return lambda part: model.predict(part.x.astype(float)) + reference(part, method)


def candidates(task):
    if task != "D2":
        raise ValueError("This adapter is for D2 only")
    name = os.environ.get("DST_METHOD", "resid")
    grid = [1] if name == "persistence" else [30, 60, 120]
    return {str(k): (lambda train, k=k: fit(train, k, name)) for k in grid}
