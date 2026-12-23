"""Test the effect of disabling the 2026 upstream refresh on intact R1 calls."""
import argparse
import csv
import hashlib
import json
import os
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace as Obj

os.environ["OMP_NUM_THREADS"] = "2"
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

root = Path(__file__).resolve().parents[1]
os.environ["REP"] = str(root)
sys.path[:0] = [str(root), str(root/"analysis/primary"), str(root/"experiments/choice/src")]
from analysis.decisions.recount import keys, calibrate, alert
from train import logistic, log_odds
from spacewx.selection import ridge
from spacewx.core import read
from wx_metrics import join_leads, detect


def rows(path):
    with path.open(encoding="utf8") as file:
        return list(csv.DictReader(file))


def freeze(source, c, d):
    """Refit both vintages. Only the pre-test fit issues counterfactual forecasts."""
    pins = {r["file"]: r["sha"] for r in rows(root/"analysis/history/data/input_manifest.csv")}
    hourly = []
    for y in range(2013, 2026):
        file = source/f"omni2_{y}.dat"
        assert hashlib.sha256(file.read_bytes()).hexdigest() == pins[file.name]
        a = np.loadtxt(file, usecols=[40, 24, 23, 16, 8, 38])
        x = a[:, :5]
        x[x == [99999, 9999, 999.9, 999.9, 999.9]] = np.nan
        hourly.append(a)
    data = np.vstack(hourly)
    start = np.datetime64("2013-01-01T00")
    issue = c.issue.astype("U13").astype("datetime64[h]")
    target = c.target.astype("U13").astype("datetime64[h]")
    i = (issue - d["t0"]).astype(int)
    result = d["nQ"].copy()
    settings = json.loads((root/"analysis/history/data/annual_model.json").read_bytes())
    for y in (2025, 2026):
        stop = int((np.datetime64(f"{y-1}-12-05T00") - start).astype(int))
        begin = int((np.datetime64(f"{y-11}-01-01T00") - start).astype(int))
        for h in (24, 48):
            tr = np.arange(begin, stop-h-4, 3)
            assert tr.min() >= 25
            x = data[tr[:, None]-np.arange(2, 26), :5].transpose(0, 2, 1).copy().reshape(len(tr), 120)
            valid = np.isfinite(x).all(1)
            label = data[tr+h, 5]
            assert np.isfinite(label).all() and label.max() <= 90
            all_hours = np.isin(start+tr+h, target[c.code == 2])
            prior = target[(c.code == 2) & (c.h == h)]
            overlaps = np.isin(start+tr+h, prior)
            print(y, h, "target overlap before/after complete-input filter:",
                  overlaps.sum(), (valid & overlaps).sum(), "any lead:", (valid & all_hours).sum(), "last target:", start+tr[-1]+h)
            m = HistGradientBoostingClassifier(**settings).fit(x[valid], (label[valid] >= 50).astype(int))
            use = (issue.astype("datetime64[Y]").astype(int)+1970 == y) & (c.h == h)
            assert start+stop < issue[use].min()
            def predict(mask, feed):
                matrix = d[feed][i[mask, None]-np.arange(2, 26)]
                return m.predict_proba(matrix.transpose(0, 2, 1).copy().reshape(mask.sum(), 120))[:, 1]
            for feed in ["A", "Q"]:
                np.testing.assert_allclose(predict(use, feed), d["n"+feed][use], atol=1e-10, rtol=0)
            if y == 2025:
                assert not overlaps.any()
                test = (issue >= np.datetime64("2026-01-01")) & (c.h == h)
                result[test] = predict(test, "Q")
    return result


def run(source, study):
    c = Obj(**dict(np.load(study/"clock.npz")))
    d = dict(np.load(study/"hourly.npz"))
    assert str(d["product"])=="P" and np.array_equal(d["A"][:,0],d["Q"][:,0])
    assert hashlib.sha256(b"".join(getattr(c, k).tobytes() for k in sorted(vars(c)))).hexdigest() == (
        "a4e40526c62002a33d25e884dc62758bc8b5ede8907c9b01150cf0f79602ae93")
    assert hashlib.sha256((study/"hourly.npz").read_bytes()).hexdigest() == (study/"hourly.sha256").read_text()
    tr, va, te = [c.code == i for i in range(3)]
    def align(mask):
        return join_leads(c.issue[mask], c.target[mask], c.h[mask], c.h[mask])[:2]
    vt, vi = align(va)
    tt, ti = align(te)
    neg = np.flatnonzero(c.valid[vi[0]] == 0)
    hv, ht = keys(vt), keys(tt)
    assert len(tt) == 4824 and len(neg) == 2559
    n = d["nQ"]
    frozen = freeze(source, c, d)
    assert np.array_equal(frozen[~te], n[~te])
    hours = (c.issue.astype("U13").astype("datetime64[h]")-d["t0"]).astype(int)
    x = d["Q"][hours[:, None]-np.arange(25, 1, -1)]
    dst, speed, density, bz, bt = x.transpose(2, 0, 1)
    bs = np.maximum(-bz, 0)
    z = np.concatenate([x, bs[..., None], (bs*speed/1000)[..., None],
                        (density*(speed/400)**2)[..., None]], axis=2)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        stat = np.column_stack([z[:, -1], np.nanmean(z[:, -6:], 1), np.nanmean(z, 1),
                                np.nanmin(z, 1), np.nanmax(z, 1), np.isnan(z).mean(1)])
    def reserve(values):
        p = np.empty(len(n))
        for h in [24, 48]:
            pick = (c.h == h) & (c.target >= "2023-01-03") & tr
            use = c.h == h
            p[use] = logistic(log_odds(n[pick])[:, None], c.train[pick[tr]],
                              log_odds(values[use])[:, None])[0]
        return p
    fb, changed = reserve(n), reserve(frozen)
    saved, reserve_changes = {}, {}
    print("Reserve-only flag changes across all eligible calls")
    for arm, penalty in [("B", .001), ("R", .1), ("S", .001), ("SR", .1)]:
        def design(values):
            mat = np.c_[values, c.b, c.h] if "S" in arm else np.c_[c.b, c.h]
            return np.c_[mat, stat] if "R" in arm else mat
        mat = design(n)
        fn = ridge(Obj(x=mat[tr], mask=np.isfinite(mat[tr]), weight=np.full(tr.sum(), 1/tr.sum()),
                       y=c.train), penalty, True)
        base = fn(Obj(x=np.vstack([mat, mat[te]])))[:len(tr)]
        revised = fn(Obj(x=np.vstack([design(frozen), mat[te]])))[:len(tr)]
        covered = np.isfinite(c.b)
        valid = np.where(covered, base, fb)[va][vi]
        q = calibrate(valid, hv, neg)
        assert alert(valid, hv, q)[:, neg].any(0).sum() == 127
        reserve_changes[arm] = alert(fb[te][ti], ht, q) != alert(changed[te][ti], ht, q)
        for name, pred, backup in [("annual", base, fb), ("fixed", revised, changed)]:
            probs = np.where(covered, pred, backup)[te][ti]
            saved[arm, name] = probs, alert(probs, ht, q)
    truth = {r["target_utc"]: int(r["gfz"]) for r in read("KP", "verify")}
    yy = np.array([truth[t] for t in tt])
    for arm, changes in reserve_changes.items():
        if arm in ("B", "R"):
            assert not changes[:, yy == 1].any()
        print(arm, "changed:", changes.sum(), "on positive targets:", changes[:, yy == 1].sum())
    for (arm, name), (probs, flags) in saved.items():
        hits = false = 0
        for year in ("2025", "2026"):
            use = tt.astype("U4") == year
            ev = detect(tt[use], yy[use], flags[:, use])
            hits += int(ev.hit.sum())
            false += int(ev.false.sum())
        if arm in ("B","R"):
            assert not (flags[:,yy == 1] != saved[arm,"annual"][1][:,yy == 1]).any()
        print(arm, name, hits, false, round(((probs-yy)**2).mean(), 6),
              "changed flags", (flags != saved[arm, "annual"][1]).sum())
        if name == "annual":
            assert (hits, false) == {"B":(29,1077), "R":(30,894), "S":(25,1035), "SR":(30,894)}[arm]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O")
    run(args.source, args.study)
