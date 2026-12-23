"""Recompute the fixed-use comparison from private, sealed D7 model files.
Run from a checkout or starter after the observation-history rebuild.
"""
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
LEADS = (24, 48)


def save(path, rows):
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def keys(target, seed=0):
    def key(h, u):
        return int(hashlib.sha256(f"pre-{seed}-{h}-{u}".encode()).hexdigest()[:12], 16)
    return np.array([[key(h, u) for u in target] for h in LEADS])


def calibrate(valid, hv, negative, percent=5):
    """Advance one rank per turn and count a negative target only once."""
    order = [negative[np.lexsort((-z[negative], -s[negative]))] for s, z in zip(valid, hv)]
    use = set()
    ranks = [0, 0]
    boundary = [(2., 0), (2., 0)]
    turn = 0
    cap = len(negative) * percent // 100
    while len(use) < cap:
        j = turn % 2
        index = order[j][ranks[j]]
        use.add(index)
        boundary[j] = (valid[j, index], hv[j, index])
        ranks[j] += 1
        turn += 1
    return boundary


def alert(scores, hashes, boundary):
    return np.array([(s > p) | ((s == p) & (z >= t))
                     for s, z, (p, t) in zip(scores, hashes, boundary)])


def run(study, out, repo):
    sys.path[:0] = [str(repo), str(repo / "analysis/primary")]
    from spacewx.core import read
    from wx_metrics import join_leads, detect
    with np.load(study/"hourly.npz") as hourly:
        if "product" not in hourly or str(hourly["product"])!="P":
            raise ValueError("A fresh proxy study with provisional Dst is required")
    files = study / "run"
    seal = study / "sealed.json"
    if seal.exists():
        for name, digest in json.loads(seal.read_bytes()).items():
            if name.endswith(".npz"):
                assert hashlib.sha256((files / name).read_bytes()).hexdigest() == digest
    c = dict(np.load(study / "clock.npz"))
    va, te = c["code"] == 1, c["code"] == 2

    def align(mask):
        u, t, h = (c[n][mask] for n in ("issue", "target", "h"))
        return join_leads(u, t, h, h)[:2]

    vt, vi = align(va)
    tt, ti = align(te)
    neg = np.flatnonzero(c["valid"][vi[0]] == 0)
    assert len(vt) == 2656 and len(neg) == 2559 and len(tt) == 4824
    hv, ht = keys(vt), keys(tt)
    fb = np.load(files / "fallback.npz")["Q"]
    models = {}
    for name, arm in [("bulletin", "B"), ("history", "R"), ("probability", "S"), ("both", "SR")]:
        f = np.load(files / ("Q_Ridge_" + arm + ".npz"))
        a = np.where(np.isfinite(c["b"][va]), f["valid"], fb[va])[vi]
        b = np.where(np.isfinite(c["b"][te]), f["test"], fb[te])[ti]
        q = calibrate(a, hv, neg)
        assert alert(a, hv, q)[:, neg].any(0).sum() == 127
        models[name] = (b, alert(b, ht, q))
    truth = {r["target_utc"]: int(r["gfz"]) for r in read("KP", "verify")}
    yy = np.array([truth[t] for t in tt])
    days, storms, stats = [], [], []
    for year in ("2025", "2026"):
        use = tt.astype("U4") == year
        t, y = tt[use], yy[use]
        for name, (b, z) in models.items():
            flags = z[:, use]
            ev = detect(t, y, flags)
            error = ((b[:, use] - y) ** 2).mean(0)
            stats.append(dict(year=year, model=name, calls=2*len(t), hits=ev.hit.sum(),
                              false_h=ev.false.sum(), actual48=(ev.hours == 48).sum(),
                              brier=error.mean(), positive_alerts=flags[:, y == 1].sum(),
                              positive_bins=flags[:, y == 1].any(0).sum()))
            for i in ev.onset:
                end = i + int(np.flatnonzero(y[i:] == 0)[0])
                part = flags[:, i:end]
                timely = part & (np.asarray(LEADS)[:, None] - 3*np.arange(end-i) >= 12)
                storms.append(dict(onset=t[i], model=name, length_bins=end-i, alerts=part.sum(),
                                   bins=part.any(0).sum(), timely_bins=timely.any(0).sum(),
                                   notice_h=ev.hours[i]))
            for date in np.unique(t.astype("U10")):
                k = t.astype("U10") == date
                days.append(dict(date=date, model=name, targets=k.sum(), hits=ev.hit[k].sum(),
                                 false_h=ev.false[k].sum(), error_sum=error[k].sum()))
    out.mkdir(parents=True)
    for path, records in [("daily", days), ("storms", storms), ("windows", stats)]:
        save(out / (path + ".csv"), records)
    print("Recomputed", len(storms)//4, "events across", len(models), "services.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=ROOT)
    a = parser.parse_args()
    run(a.study.resolve(), a.out.resolve(), a.repo.resolve())
