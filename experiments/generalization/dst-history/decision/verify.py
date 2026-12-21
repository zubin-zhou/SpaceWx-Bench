"""Recheck forecasts, decisions and future losses with fixed-width inputs and UTC slicing."""
from datetime import datetime, timedelta
import json
from math import fsum, sqrt
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from prepare import (BENCH, cli, design, digest, manifest, records,
                     require, save, sha)
from choose import validation

ZERO = datetime(1970, 1, 1)
STEP = timedelta(hours=3)
D = timedelta(days=1)
LABEL = 24
ATOL = 1.e-8
METHODS = ("common", "service", "own", "always_t", "always_r", "oracle")


def clock(dt):
    return (dt-ZERO)//timedelta(hours=1)


def fmt(dt):
    return dt.isoformat()+"Z"


def number(x):
    return float(x) if x != "" else float("nan")


def h(x, dtype="<f8"):
    return sha(np.asarray(x, dtype=dtype).tobytes(order="C"))


def checked(row, **expected):
    for k, v in expected.items():
        if v is None:
            good = row[k] == ""
        elif isinstance(v, str):
            good = row[k] == v
        elif isinstance(v, (int, np.integer)):
            good = int(row[k]) == v
        else:
            good = abs(number(row[k])-v) < ATOL
        require(good, "Verification failure in " + k)


def read_omni(era, folder):
    year0 = {"early": 1963, "historical": 1985, "recent": 2011}[era]
    stop = BENCH[era][1]+1
    origin = clock(datetime(year0, 1, 1))
    obs = np.zeros((clock(datetime(stop, 1, 1))-origin, 5))
    pos = 0
    source = manifest() if era == "early" else design()
    for year in range(year0, stop):
        path = folder/f"omni2_{year}.dat"
        require(digest(path) == source["years"][str(year)]["sha256"], "Revised observation")
        for i, v in enumerate(path.read_bytes().splitlines()):
            require(int(v[:4]) == year and int(v[4:8]) == 1+i//24 and int(v[8:11]) == i%24, "Bad clock")
            obs[pos] = [float(v[j:k]) for j,k in ((225,231),(129,135),(123,129),(78,84),(30,36))]
            pos += 1
        require(pos == clock(datetime(year+1,1,1))-origin, "Wrong year length")
    obs[obs == np.array([99999.,9999.,999.9,999.9,999.9])] = np.nan
    return origin, obs


def lag_table(values, offsets):
    require(offsets.min() >= 25, "Missing prehistory")
    return np.column_stack([values[offsets-i, k] for k in range(5) for i in range(2,26)])


def check_annual(y, base, v, issue, inp, a, b, spec):
    cutoff = clock(datetime(y-1,12,5))
    tr = np.arange(clock(datetime(y-11,1,1)), cutoff)
    tr = tr[tr+26 < cutoff]
    train = lag_table(v, tr-base)
    target = v[tr-base+24, 0]
    valid = np.isfinite(target) & np.isfinite(train).all(axis=1)
    tr, train, target = tr[valid], train[valid], target[valid]
    require(spec["fit_n"] == len(tr) >= 1000 and spec["train_sha256"] == h(tr, "<i8")
            and spec["x_sha256"] == h(train) and spec["y_sha256"] == h(target)
            and spec["test_x_sha256"] == h(inp), "Training membership or values changed")
    require(tr[-1]+26 < cutoff < issue[0] and
            fmt(ZERO+timedelta(hours=int(tr[-1]+26))) == spec["last_ready_utc"], "Training leakage")
    active = np.isfinite(a)
    model = HistGradientBoostingRegressor(**design()["tree"]).fit(train, target)
    x = train[:, :24]
    mid, scale = x.mean(axis=0), x.std(axis=0)
    z = (x-mid)/scale
    coef = np.linalg.solve(z.T@z + np.eye(24), z.T@(target-target.mean()))
    pred = target.mean() + ((inp[:,:24]-mid)/scale)@coef
    require(abs(b-pred).max() < ATOL, "Ridge equation")
    if active.any():
        require(abs(a[active]-model.predict(inp[active])).max() < ATOL, "Refit strict tree")


def reissue(era, args, dates, values, base, fit):
    obs = lag_table(values, dates-base)
    mask = np.isnan(obs).sum(axis=1)
    path = (args.out if era == "early" else args.reference)/(era+"-models.csv")
    require(fit["forecasts"][era] == digest(path), "Changed issued forecasts")
    data = records(path)
    require(len(data) == len(dates), "Wrong length")
    for t, item, gap in zip(dates, data, mask):
        dt = ZERO+timedelta(hours=int(t))
        checked(item, issue_utc=fmt(dt), target_utc=fmt(dt+D), missing_cells=gap)
    a = np.array([number(row["strict"]) for row in data])
    b = np.array([number(row["ridge"]) for row in data])
    require(np.isfinite(obs[:,:24]).all() and np.isfinite(b).all()
            and np.array_equal(np.isnan(a), mask>0) and not np.isinf(a).any(), "Issue mask or Dst coverage")
    if era == "early":
        for y in range(1975,1985):
            ix = (dates >= clock(datetime(y,1,1))) & (dates < clock(datetime(y+1,1,1)))
            check_annual(y, base, values, dates[ix], obs[ix], a[ix], b[ix], fit["training"][str(y)])
    else:
        local = args.run/"dst-history"/path.name
        require(len(records(local)) == len(dates), "Known forecast count")
        for r, s in zip(data, records(local)):
            checked(s, **{k:r[k] for k in ("issue_utc","target_utc","missing_cells")})
            checked(s, ridge=float(r["ridge"]), strict=float(r["strict"]) if r["strict"] else None)
    return a, b, obs[:,0]


def select(row, t, a, b, fallback, y, raw, base, start, end):
    q = clock(start)
    ix = (t >= clock(start - 365*D)) & (t < clock(start - 28*D))
    good = ix & np.isfinite(a)
    require(ix.sum() == 2696, "Wrong validation window")
    checked(row, valid_first=fmt(start-365*D), valid_last=fmt(start-28*D-STEP),
            test_first=fmt(start), test_last=fmt(end-STEP), validation_n=2696,
            common_n=good.sum(), no_common=int(not good.any()))
    require(t[ix][-1] + 26 < q-27*24, "Validation guard")
    pick = {}
    left = np.where(np.isfinite(a), a, fallback)
    for k, x1, x2 in (("common", good, good), ("service", ix, ix), ("own", good, ix)):
        x = fsum((left[x1]-y[x1])**2)/x1.sum() if x1.any() else None
        z = fsum((b[x2]-y[x2])**2)/x2.sum() if x2.any() else None
        choose_t = x is not None and x-z < -1.e-9
        pick[k] = "T" if choose_t else "R"
        checked(row, **{k+"_t_mse":x, k+"_r_mse":z, k:pick[k],
                        k+"_tie":int(x is not None and abs(x-z) <= 1.e-9)})
    control = fsum((a[good]-y[good])**2 - (b[good]-y[good])**2)/ix.sum()
    checked(row, control_delta=control, control_choice="T" if control < -1.e-9 else "R")
    # Poison everything beyond the earlier, embargoed boundary as well as
    # forecasts that are too recent. A deliberately invalid target read must change.
    altered, aa, bb = raw.copy(), a.copy(), b.copy()
    altered[q-base-27*24:] += 9999.
    aa[t >= q-28*24] = 2026.
    bb[t >= q-28*24] = -2026.
    clean = validation(t, a, b, base, raw, q)
    shifted = validation(t, aa, bb, base, altered, q)
    require(shifted == clean and all(clean[k] == v for k,v in pick.items()), "Future dependency")
    def illegal(series):
        return float(series[q-base+LABEL])
    require(illegal(raw) != illegal(altered), "Undetected illegal future read")
    return pick


def audit_interval(years, block):
    if len(years) < 5:
        return None, None
    rng = np.random.default_rng(314159)
    n = len(years)
    values = []
    for draw in rng.integers(0, n, (10000, (n+block-1)//block)):
        ix = [(int(i)+offset) % n for i in draw for offset in range(block)][:n]
        size = sum(years[i][0] for i in ix)
        values.append(sqrt(fsum(years[i][1] for i in ix)/size)
                      - sqrt(fsum(years[i][2] for i in ix)/size))
    return tuple(np.percentile(values, [2.5,97.5]))


def audit(era, folder, args, seal):
    base, v = read_omni(era, folder)
    year0, year1 = BENCH[era]
    t0 = datetime(year0, 1, 1)
    stop = datetime(year1, 12, 31)
    t = np.arange(clock(t0), clock(stop), STEP//timedelta(hours=1))
    a, b, last = reissue(era, args, t, v, base, seal)
    target = v[t-base+LABEL,0]
    require(np.isfinite(target).all(), "Missing targets")
    losses = {"T":(np.where(np.isnan(a), last, a)-target)**2, "R":(b-target)**2}
    def rows(name):
        return [r for r in records(args.out/(name+".csv")) if r["era"] == era]
    decisions, results = rows("choices"), rows("quarterly")
    quarters = 4*(year1-year0)
    require(len(decisions) == len(results) == quarters, "Coverage")
    clips = {k:[] for k in METHODS}
    diff, wins, changed = 0, [0,0], 0
    for j, (r, res) in enumerate(zip(decisions, results)):
        year = year0+1+j//4
        start = datetime(year, 1+3*(j%4), 1)
        end = min((start+100*D).replace(day=1), stop)
        ix = (t >= clock(start)) & (t < clock(end))
        picks = select(r, t, a, b, last, target, v[:,0], base, start, end)
        checked(r, year=year, quarter=j%4+1)
        hindsight = "T" if fsum(losses["T"][ix]) < fsum(losses["R"][ix]) else "R"
        picks.update(always_t="T", always_r="R", oracle=hindsight)
        totals = {k: fsum(losses[model][ix]) for k,model in picks.items()}
        for k, model in picks.items():
            clips[k].extend(losses[model][ix])
        delta = (totals["service"]-totals["common"])/ix.sum()
        checked(res, year=year, quarter=j%4+1, n=ix.sum(), paired=np.isfinite(a[ix]).sum(),
                **picks, delta_mse=delta, **{k+"_rmse": sqrt(z/ix.sum()) for k,z in totals.items()})
        if picks["common"] != picks["service"]:
            diff += 1
            changed += int(ix.sum())
        wins[0] += int(delta < -1.e-9)
        wins[1] += int(delta > 1.e-9)
    tested = t >= clock(datetime(year0+1,1,1))
    x = t[tested]
    require(len(x) == len(clips["service"]), "Quarter partition")
    error = {k:np.array(vals) for k,vals in clips.items()}
    def metrics(keep):
        score = {k:sqrt(fsum(loss[keep])/keep.sum()) for k,loss in error.items()}
        score["gap"] = score["service"]-score["common"]
        return score
    annual = rows("annual")
    require(len(annual) == year1-year0, "Annual count")
    sums, leave = [], []
    for y, item in enumerate(annual, year0+1):
        ix = (x >= clock(datetime(y,1,1))) & (x < clock(datetime(y+1,1,1)))
        checked(item, year=y, n=ix.sum(), **metrics(ix))
        sums.append((int(ix.sum()), fsum(error["service"][ix]), fsum(error["common"][ix])))
        leave.append(metrics(~ix)["gap"])
    mask = np.isfinite(a[tested])
    d = error["service"] - error["common"]
    lo, hi = audit_interval(sums, 1)
    l2, h2 = audit_interval(sums, 2)
    summary, = rows("summary")
    checked(summary, years=len(sums), n=len(x), incomplete=(~mask).sum(), quarters=quarters,
            disagreements=diff, affected=changed, service_wins=wins[0], common_wins=wins[1],
            no_common=sum(int(r["common_n"]=="0") for r in decisions),
            control_difference=sum(r["common"]!=r["control_choice"] for r in decisions),
            **{k+"_chooses_t":sum(r[k]=="T" for r in decisions) for k in METHODS[:3]},
            **metrics(np.ones(len(x), bool)), lower=lo, upper=hi,
            two_year_lower=l2, two_year_upper=h2, omit_low=min(leave), omit_high=max(leave),
            complete_mass=fsum(d[mask])/len(x), incomplete_mass=fsum(d[~mask])/len(x),
            **{k+"_regret":fsum(error[k]-error["oracle"])/len(x) for k in METHODS[:-1]})
    return dict(issued_grid=len(t), evaluation=len(x), quarters=quarters, annual_blocks=len(sums),
                future_perturbations=quarters, deliberate_violations_detected=quarters,
                refitted_years=10 if era == "early" else 0, lag_values=len(t)*120)


def verify(args):
    manifest()
    proof = {}
    for filename in ("calendars.json","forecast-seal.json","choice-seal.json","scores.json"):
        proof[filename] = json.loads((args.out/filename).read_bytes())
    for filename in ("calendars.json","scores.json"):
        for k, v in proof[filename]["files"].items():
            require(digest(args.out/k) == v, "Wrong digest " + k)
    seal = proof["forecast-seal.json"]
    choices = proof["choice-seal.json"]
    require(seal["calendars"] == digest(args.out/"calendars.json")
            and choices["forecasts"] == digest(args.out/"forecast-seal.json")
            and choices["choices"] == digest(args.out/"choices.csv")
            and proof["scores.json"]["choices"] == digest(args.out/"choice-seal.json"), "Broken record")
    require(proof["calendars.json"]["generated_utc"] <= seal["created_utc"] <=
            choices["created_utc"] <= proof["scores.json"]["scored_utc"], "Step order")
    by_era = {}
    with threadpool_limits(limits=1):
        for era, folder in zip(BENCH, (args.cache,args.history,args.recent)):
            by_era[era] = audit(era, folder, args, seal)
            print("Verified", era, flush=True)
    files = {p.name:digest(p) for p in sorted(args.out.iterdir()) if p.is_file()}
    save(args.out/"verification.json", dict(status="passed", checks=by_era, files=files))


if __name__ == "__main__":
    verify(cli(__doc__))
