"""Daily +24 h Helios benchmark: calendar, source-only fits, issuance, then scoring."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from cdflib import CDF, cdfepoch
from fetch import verify
from analysis import summarize

HERE = Path(__file__).resolve().parent
PANELS = {
    "to_h1": (2, 1, "1976-01-18", "1977-08-01", "1981-01-01"),
    "to_h2": (1, 2, "1974-12-12", "1977-01-01", "1980-03-05"),
}


def require(test, msg):
    if not test:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, allow_nan=False, indent=2)
        f.write("\n")


def write(path, rows):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        table = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


def read(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def hour(date):
    return int(np.datetime64(date.rstrip("Z"), "h").astype("int64"))


def stamp(t):
    return str(np.datetime64(int(t), "h").astype("datetime64[s]")) + "Z"


def geometry(cache, m):
    name = next(k for k in json.loads((HERE / "archive-lock.json").read_bytes())
                if k.startswith(f"helios{m}_") and k.endswith(".cdf"))
    cdf = CDF(cache / name)
    raw = cdfepoch.to_datetime(cdf.varget("Epoch"))
    hours = raw.astype("datetime64[h]")
    keys, values = hours.astype("int64"), cdf.varget("RAD_AU")
    require(np.all(raw == hours.astype("datetime64[ns]")) and np.all(np.diff(keys) == 1)
            and len(values) == len(keys), "Invalid hourly position sequence")
    return {int(t):float(r) for t,r in zip(keys,values) if .1 < r < 2.}


def schedule(rad, m, start, end, truncate=False):
    radius = {t:r for t,r in rad.items() if not truncate or t < hour("1977-01-01")}
    high = np.array([t for t,r in radius.items() if r > .9])
    edges = []
    for group in np.split(high, np.flatnonzero(np.diff(high) != 1)+1):
        if not len(group) or not (radius.get(group[0]-1, 2) <= .9 and radius.get(group[-1]+1, 2) <= .9):
            continue
        peak = max(radius[t] for t in group)
        plateau = [t for t in group if radius[t] == peak]
        edges.append(int((plateau[0]+plateau[-1])//2))
    orbits, dates = [], []
    for s,e in zip(edges,edges[1:]):
        if not (hour(start) <= s < e <= hour(end) and 150*24 <= e-s <= 230*24):
            continue
        oid = f"h{m}_" + stamp(s)[:10]
        count, accepted = 0, 0
        for t in range(((s+48)//24)*24,e-24,24):
            require(t-25 >= s and t+25 <= e, "Crossing orbit")
            count += 1
            if .32 <= radius[t-2] < .80:
                dates.append(dict(orbit=oid,issue_utc=stamp(t),target_utc=stamp(t+24)))
                accepted += 1
        require(accepted > 0, "Empty geometric orbit")
        orbits.append(dict(orbit=oid,start=stamp(s),end=stamp(e),candidates=count,scheduled=accepted))
    require(orbits and len({r["issue_utc"] for r in dates}) == len(dates), "Invalid schedule")
    return dates, orbits


def observations(cache,m,limit=None):
    values = {}
    for y in range(1974 if m == 1 else 1976,1981):
        base = hour(f"{y}-01-01")
        if limit and base >= limit:
            break
        lines = (cache / f"he{m}_{y}.asc").read_bytes().splitlines()
        require(len(lines) == hour(f"{y+1}-01-01")-base, f"Incomplete annual index for {y}")
        for i,r in enumerate(lines):
            day,h = divmod(i,24)
            require((int(r[:4]),int(r[4:8]),int(r[8:11])) == (y,day+1,h), "Invalid UTC key")
            if limit and base+i >= limit:
                break
            v,lat,lon = map(float,(r[107:114], r[114:121], r[121:128]))
            speed = v*np.cos(np.deg2rad(lat))*np.cos(np.deg2rad(lon))
            valid = (0 < v < 9999.9 and abs(lat) <= 90 and abs(lon) <= 180 and 125 <= speed <= 1000)
            values[base+i] = float(speed) if valid else np.nan
    return values


def inputs(stream, t):
    x = np.array([stream[j] for j in range(t-25,t-1)])
    good = np.isfinite(x)
    if not good[-1]:
        return "absent", None
    if good.sum() < 18 or good[-6:].sum() < 4:
        return "sparse", [float(x[-1])]
    return "strict", [float(x[-1]),float(np.nanmean(x[-6:])),float(np.nanmean(x)),float(np.nanstd(x))]


def fit(dates, stream, before):
    cases=[]
    for row in dates:
        t=hour(row["issue_utc"])
        require(t+25 <= before, "Training target past cutoff")
        state,features=inputs(stream,t)
        if state=="strict" and np.isfinite(stream[t+24]):
            cases.append((row["orbit"],features,stream[t+24]))
    counts = Counter(c[0] for c in cases)
    require(len(counts)>=2, "Fewer than two training orbits")
    w=np.array([1/(counts[c[0]]*len(counts)) for c in cases])
    y=np.array([c[2] for c in cases])
    models={}
    for name,k in [("ar",1),("ridge",4)]:
        x=np.array([c[1][:k] for c in cases])
        mean,inter = w @ x, float(w @ y)
        std=np.sqrt(w @ (x-mean)**2)
        require(np.all(std>0), "Degenerate training feature")
        z=(x-mean)/std
        slopes=np.linalg.solve(z.T @ (w[:,None]*z)+np.eye(k)*.01, z.T @ (w*(y-inter)))
        models[name]=dict(mean=mean.tolist(),std=std.tolist(),slopes=slopes.tolist(),
                          intercept=inter,orbits=dict(counts),n=len(cases))
    return models


def predict(model,x):
    return float(((np.asarray(x)-model["mean"])/model["std"]) @ model["slopes"] + model["intercept"])


def forecasts(rows, stream, models):
    records=[]
    for r in rows:
        t=hour(r["issue_utc"])
        state,x=inputs(stream,t)
        a=predict(models["ar"], x[:1]) if x else ""
        records.append(dict(**r,state=state,relaxed=a,strict=a if state=="strict" else "",
                            ridge=predict(models["ridge"],x) if state=="strict" else "",
                            latest=x[0] if x else ""))
    return records


def prepare(cache,out):
    out.mkdir(parents=True,exist_ok=False)
    for filename,item in json.loads((HERE/"archive-lock.json").read_bytes()).items():
        verify((cache/filename).read_bytes(),item)
    geo={m:geometry(cache,m) for m in (1,2)}
    # No plasma fields are read by the calendar constructor.
    for k,(src,dst,start,split,end) in PANELS.items():
        source,sorbits=schedule(geo[src],src,start,split,truncate=src==1)
        target,torbits=schedule(geo[dst],dst,split,end)
        write(out/f"{k}-source.csv",source)
        write(out/f"{k}-schedule.csv",target)
        save(out/f"{k}-geometry.json",dict(training=sorbits,evaluation=torbits))
    for k,(src,dst,start,split,end) in PANELS.items():
        model=fit(read(out/f"{k}-source.csv"), observations(cache,src,hour(split)),hour(split))
        save(out/f"{k}-fit.json",model)
        issued=forecasts(read(out/f"{k}-schedule.csv"), observations(cache,dst),model)
        if dst==2:
            require(len(issued)==491 and sum(r["state"]=="strict" for r in issued)==308,
                    "Historical schedule mismatch")
            check=json.loads((HERE/"secondary.json").read_bytes())
            for method in ("ar","ridge"):
                require(model[method]["orbits"]==check[method]["orbits"],"Source membership counts changed")
                for field in ("mean","std","intercept","slopes"):
                    np.testing.assert_allclose(model[method][field],check[method][field],rtol=0,atol=1.e-9)
        write(out/f"{k}-local.csv",issued)
    save(out/"prediction-seal.json",dict(
        scripts={n:digest(HERE/n) for n in ["archive-lock.json","protocol.md","secondary.json",
                                           "replay.py","fetch.py","analysis.py"]},
        files={f.name:digest(f) for f in sorted(out.iterdir())}))
    print("Sealed schedules, fits, direct forecasts and fallback inputs.")


def score(cache,out):
    receipt=json.loads((out/"prediction-seal.json").read_bytes())
    for group,folder in [("scripts",HERE),("files",out)]:
        for n,h in receipt[group].items():
            require(digest(folder/n)==h, f"Seal mismatch in {n}")
    for name,item in json.loads((HERE/"archive-lock.json").read_bytes()).items():
        verify((cache/name).read_bytes(),item)
    combined=[]; strata=[]; orbit_scores=[]
    for k,(_,dst,_,_,_) in PANELS.items():
        data=read(out/f"{k}-local.csv")
        values=observations(cache,dst)
        for r in data:
            r["truth"]=values[hour(r["target_utc"])]
        results=summarize(k,data)
        combined.extend(results[0]); strata.extend(results[1]); orbit_scores.extend(results[2])
    for fname,rows in [("summary",combined),("contributions",strata),("orbits",orbit_scores)]:
        write(out/(fname+".csv"), rows)
    print("Scored both historical directions. Keep the input files and *-local.csv private.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step",choices=("prepare","score"))
    parser.add_argument("--cache",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    (prepare if args.step=="prepare" else score)(args.cache,args.out)
