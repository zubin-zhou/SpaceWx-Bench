"""Score only sealed schedules, checking original midnight support before transfer."""
import argparse
import json
import math
from pathlib import Path
import sys
import numpy as np

from data import hashfile, require, save, read, write, hour, design, PANELS, LOCK, PROTOCOL
from forecast import stream
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
from joint_bounds import joint_mse, TOL

RULES = ("constant", "last")
DRAWS = 10_000


def weights(groups, valid, uniform=False):
    if not valid.any():
        return np.zeros(len(valid))
    if uniform:
        return valid / valid.sum()
    _, ids = np.unique(groups, return_inverse=True)
    n = np.bincount(ids, weights=valid)
    return valid / (np.count_nonzero(n)*np.maximum(1, n[ids]))


def interval(sample):
    ok = np.isfinite(sample)
    return np.quantile(sample[ok], [.025,.975]).tolist() if ok.mean() >= .95 else [None, None]


def bootstrap(panel, g, y, a, b):
    """Same block draws for both service comparisons. PVO keeps empty days."""
    observed = np.isfinite(y)
    if panel == "solo_later" or len(np.unique(g[observed])) < 2:
        return [[None, None]]*3
    sq = np.where(observed[:, None],
                  (np.column_stack([a,b])-y[:, None])**2, 0.)
    if panel == "pvo":
        rng = np.random.default_rng(20261213)
        z = np.column_stack([sq, observed])
        totals = np.zeros((DRAWS, 5))
        for yr in np.unique(g):
            x = z[g == yr]
            n = len(x)
            size = 27
            offsets = rng.integers(n, size=(DRAWS, (n+size-1)//size))
            lengths = np.minimum(size, n-np.arange(0,n,size))
            prefix = np.vstack([np.zeros(5), np.tile(x,(2,1)).cumsum(axis=0)])
            totals += (prefix[offsets+lengths]-prefix[offsets]).sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            mse = totals[:, :4]/totals[:, 4:]
    else:
        arr = np.array([sq[g == block].sum(axis=0)/np.count_nonzero((g == block)&observed)
                        for block in np.unique(g[observed])])
        idx = np.random.default_rng(20261212).integers(len(arr), size=(DRAWS,len(arr)))
        mse = arr[idx].mean(axis=1)
    gaps = np.sqrt(np.maximum(0., mse[:, :2]))-np.sqrt(np.maximum(0., mse[:, 2:]))
    return [interval(gaps[:,0]), interval(gaps[:,1]), interval(gaps[:,1]-gaps[:,0])]


def sign(gap):
    if gap is None:
        return "unavailable"
    return "A" if gap < -TOL else "B" if gap > TOL else "tie"


def pattern(winners):
    return "".join(winners) if all(k in ("A","B") for k in winners) else "unresolved"


def summarize(panel, contrast, phase, g, y, pa, pb, fallbacks, sample=False, stress=False):
    """Return a row, four coverage groups, and the simultaneous sign check."""
    direct_a, direct_b = np.isfinite(pa), np.isfinite(pb)
    a = np.where(direct_a[:,None], pa[:,None], fallbacks)
    b = np.where(direct_b[:,None], pb[:,None], fallbacks)
    ok = np.isfinite(y)
    both = ok & direct_a & direct_b
    masks = [direct_a & direct_b, direct_a & ~direct_b, ~direct_a & direct_b, ~direct_a & ~direct_b]
    uniform = panel == "pvo"
    w = weights(g, ok, uniform)
    wc = weights(g, both, uniform)
    ws = weights(g, np.ones(len(y), bool), uniform)
    common = [float(math.sqrt(np.nansum(wc*(x-y)**2))) if both.any() else None for x in (pa,pb)]
    out = dict(panel=panel, contrast=contrast, phase=phase, scheduled=len(y), measured=int(ok.sum()),
               groups=len(np.unique(g)), measured_groups=len(np.unique(g[ok])),
               issued_a=int(direct_a.sum()), issued_b=int(direct_b.sum()), common=int(both.sum()),
               a_only=int((ok&masks[1]).sum()), b_only=int((ok&masks[2]).sum()),
               neither=int((ok&masks[3]).sum()), a_only_groups=len(np.unique(g[ok&masks[1]])),
               common_a=common[0], common_b=common[1],
               common_gap=common[0]-common[1] if both.any() else None)
    jl = joint_mse(a,b,y,ws,(125.,1000.))
    stress_j = joint_mse(a,b,y,ws,(0.,1500.)) if stress else None
    cells = []
    for label, mask in zip(("both","a_only","b_only","neither"),masks):
        cells.append(dict(panel=panel, contrast=contrast, phase=phase, cell=label,
                          scheduled=int(mask.sum()), observed=int((ok&mask).sum()), weight=float(w[mask].sum())))
    measured = []
    intervals = bootstrap(panel,g,y,a,b) if sample else [[None,None]]*3
    for j,key in enumerate(RULES):
        x,z = a[:,j],b[:,j]
        rmse_a,rmse_b = [math.sqrt(np.nansum(w*(v-y)**2)) if ok.any() else None for v in (x,z)]
        gap = rmse_a-rmse_b if ok.any() else None
        measured.append(sign(gap))
        out.update({key+"_a":rmse_a, key+"_b":rmse_b, key+"_gap":gap,
                    key+"_gap_lo":intervals[j][0], key+"_gap_hi":intervals[j][1],
                    key+"_unknown_different":int(((x != z)&~ok).sum()),
                    key+"_mse_lo":jl["bounds"][j][0], key+"_mse_hi":jl["bounds"][j][1],
                    key+"_winner":jl["winners"][j]})
        delta = (x-z)*(x+z-2*y)
        for row,mask in zip(cells,masks):
            row[key+"_contribution"] = float(np.nansum((w*delta)[mask])) if ok.any() else None
        if ok.any():
            total = sum(r[key+"_contribution"] for r in cells)
            require(abs(total-(rmse_a**2-rmse_b**2)) < 1e-7, "MSE decomposition")
    out.update(measured_pattern=pattern(measured),full_pattern=pattern(jl["winners"]),
               shift=out["last_gap"]-out["constant_gap"] if ok.any() else None,
               shift_lo=intervals[2][0],shift_hi=intervals[2][1],
               separate="|".join(jl["separate"]), feasible="|".join(jl["feasible"]),
               excluded="|".join(jl["excluded"]))
    if stress:
        jl["wider_limits"] = stress_j
    return out, cells, jl


def contrasts(panel):
    parts = [("control","relaxed","strict"),("models","strict","median")]
    if panel == "pvo":
        parts.append(("h1","h1_relaxed","h1_strict"))
    return parts


def midnight_check(panel, data, y, previous):
    rows = [r for r in read(previous) if r["mission"] == panel and r["in_domain"] == "1"]
    ids = [i for i,r in enumerate(data) if r["issue_utc"][11:13] == "00"]
    require(len(rows) == len(ids), "Different midnight count")
    for i, ref in zip(ids,rows):
        r = data[i]
        require((r["issue_utc"],r["target_utc"],r["group"]) ==
                (ref["issue_utc"],ref["target_utc"],ref["orbit"]), "Different old issue")
        for value,name in ((r["strict"],"ar_kms"),(r["relaxed"],"relaxed_ar_kms"),(y[i],"truth_kms")):
            left = float(value or "nan")
            right = float(ref[name] or "nan")
            require(abs(left-right) < 1.e-8 or math.isnan(left) and math.isnan(right),
                    f"Drift in former {name}")
    return len(ids)


def baseline(row):
    # Published midnight scores from the pre-transfer study. Require agreement.
    ref = {"solo":(-1.1363538391,.7878431276,-202.17771357,-76.36287496,93.83819902,138.17658835),
           "psp":(-1.4980031738,-1.175199852,-3161.38702594,3223.85768729,-2366.73671066,1437.04787960)}
    cols = ("constant_gap","last_gap","constant_mse_lo","constant_mse_hi","last_mse_lo","last_mse_hi")
    for col, expected in zip(cols,ref[row["panel"]]):
        require(abs(row[col]-expected) < 1.e-6, f"Midnight score changed: {col}")


def score(cache, out, original):
    design()
    require(hashfile(original)=="ab843f718ee24a479575ae52804e1c23e38a8fc6d73094aa6751c456818502be",
            "Use the original calendar D3 ledger")
    seal = json.loads((out / "forecast-seal.json").read_bytes())
    cm = json.loads((out / "calendars.json").read_bytes())
    require(seal["calendars_sha256"] == hashfile(out/"calendars.json") and cm["protocol"]==PROTOCOL
            and cm["lock"]==LOCK, "Schedule checks changed")
    for name,h in {**cm["files"], **seal["files"]}.items():
        require(hashfile(out/name)==h, "File changed after sealing: "+name)
    scores, parts, by_group, joint, covered = [], [], [], [], {}
    for panel in PANELS:
        data = read(out/(panel+"-issuance-local.csv"))
        keys = read(out/(panel+"-calendar.csv"))
        require([{k:r[k] for k in keys[0]} for r in data] == keys, "Prediction index differs from schedule")
        series, _ = stream(cache,panel)
        y = np.array([series.get(hour(r["target_utc"]),np.nan) for r in data])
        g = np.array([r["group"] for r in data])
        clock = np.array([int(r["issue_utc"][11:13]) for r in data])
        if panel in ("solo","psp"):
            covered[panel] = midnight_check(panel,data,y,original)

        def vec(field):
            return np.array([float(r[field] or "nan") for r in data])

        fallback = np.column_stack([vec(k) for k in RULES])
        for label, one, two in contrasts(panel):
            pa,pb = vec(one),vec(two)
            for h in [0, *range(1,24), -1]:
                mask = clock==h if h>=0 else np.ones(len(data),bool)
                phase = f"{h:02d}" if h>=0 else "pooled"

                def compare(sel,sample=False,stress=False):
                    return summarize(panel,label,phase,g[sel],y[sel],pa[sel],pb[sel],
                                     fallback[sel],sample=sample,stress=stress)
                row,cells,signs = compare(mask,h==0,h==0 and label=="control")
                if h == 0 and panel in ("solo","psp") and label=="control":
                    baseline(row)
                scores.append(row)
                parts.extend(cells)
                joint.append(dict(panel=panel,contrast=label,phase=phase,**signs))
                if h not in (0,-1):
                    continue
                for k in np.unique(g):
                    for mode, sel in (("only",g==k),("omit",g!=k)):
                        if (sel&mask).any():
                            item = compare(mask&sel)[0]
                            by_group.append(dict(mode=mode,block=k,**item))
    require(len(scores)==225 and len(parts)==900, "Contrast coverage")
    write(out/"scores.csv",scores)
    write(out/"contributions.csv",parts)
    write(out/"groups.csv",by_group)
    save(out/"joint.json",joint)
    save(out/"scoring.json",dict(protocol=PROTOCOL,lock=LOCK,
         original_issues_checked=covered,forecast_seal_sha256=hashfile(out/"forecast-seal.json"),
         outputs={n:hashfile(out/n) for n in ("scores.csv","contributions.csv","groups.csv","joint.json")}))
    print("Scored 225 panel/clock/contrast combinations on sealed forecasts.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--original-ledger", type=Path, required=True)
    args = p.parse_args()
    score(args.cache, args.out, args.original_ledger)
