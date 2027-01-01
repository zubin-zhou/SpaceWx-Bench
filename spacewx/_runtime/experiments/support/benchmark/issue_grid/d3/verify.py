"""Independent standard-library check of D3 candidates, forecasts and summary values."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime as DT, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import fmean


UTC = timezone.utc
H = timedelta(hours=1)
CUT = DT(2023, 1, 1, tzinfo=UTC)
REGISTRY = "ca2a713d2a5b7ea0a797c72d8e9498e1bc403a6e777126b50ebcf86461e11602"
VECTOR_HASH = "2b6d04b1b927c710a7617166be6d3f9ed19b8755408c8c4185c3fc6bf8eced73"
PROTOCOL = "445e38d83b5c3627373e1e01b805fc8e70ff3454a79edf3b747d49d6f67d2b17"
LEDGER = "ab843f718ee24a479575ae52804e1c23e38a8fc6d73094aa6751c456818502be"


def require(cond, explanation):
    if not cond:
        raise ValueError(explanation)


def same(x, y):
    require((x is None and y is None) or (x is not None and y is not None and abs(x-y)<1.e-8), (x,y))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(x):
    return float(x) if x else None


def read_data(core, data, m):
    files = core/"results/receipts.json"
    vectors = core/"vector_hashes.json"
    require(digest(files) == REGISTRY and digest(vectors) == VECTOR_HASH, "Archive fingerprints")
    reg = json.loads(files.read_bytes())["files"]
    key = m+"_orbits"
    raw = json.loads((data/reg[key]["file"]).read_bytes())["result"].split("$$SOE")[1].split("$$EOE")[0]
    require(sha256(raw.encode()).hexdigest() == json.loads(vectors.read_bytes())[key], "JPL content")
    table = list(csv.reader(raw.strip().splitlines()))
    t0 = DT.fromtimestamp(60*round(((float(table[0][0])-2440587.5)*86400-69.184)/60), UTC)
    radii = []
    for i,row in enumerate(table):
        require(abs(float(row[0])-float(table[0][0])-i/4)<1.e-6, "JPL time step")
        radii.append(math.hypot(*map(float, row[2:5])) / 149597870.7)
    # These particular trajectories have no additional six-hour local maxima.
    maxima = [i for i in range(1,len(radii)-1) if radii[i-1]<radii[i]>radii[i+1]]
    require(len(maxima) == {"psp":25,"solo":11}[m], "Aphelion count")
    arcs = []
    for left,right in zip(maxima,maxima[1:]):
        low = min(range(left,right), key=radii.__getitem__)
        name = f"{m}_{t0+6*low*H:%Y%m%d}"
        arcs.append((name, t0+left*6*H, t0+right*6*H))

    def radius(t):
        pos = ((t-t0)/H + .5)/6.
        j = math.floor(pos)
        if j < 0 or j+1 >= len(radii):
            return -1.
        return radii[j] + (radii[j+1]-radii[j])*(pos-j)

    all_hours = set()
    speed = {}
    for year in range(2018 if m=="psp" else 2020, 2026):
        info = reg[f"{m}_annual_{year}"]
        raw = (data/info["file"]).read_bytes()
        require(sha256(raw).hexdigest()==info["sha256"], "COHOWeb annual file")
        for line in raw.splitlines():
            t = DT(year,1,1,tzinfo=UTC) + (24*(int(line[4:8])-1) + int(line[8:11]))*H
            require(t not in all_hours and year==t.year==int(line[:4]), "COHOWeb UTC")
            all_hours.add(t)
            vr, density = float(line[68:76]), float(line[116:124])
            if 125 <= vr <= 1000 and .01 <= density <= 9500 and .04 <= radius(t) < 1.05:
                speed[t] = vr
    train, test = [], {}
    for orbit,start,end in arcs:
        if start < CUT < end:
            continue
        t = start.replace(hour=0, minute=0, second=0)
        while t+25*H <= end:
            if start <= t-25*H:
                r = radius(t-2*H)
                require(r>0, "Unknown radius")
                member = .32 <= r < .80
                last = speed.get(t-2*H)
                y = speed.get(t+24*H)
                recent = sum(t-lag*H in speed for lag in range(2,8))
                window = sum(t-lag*H in speed for lag in range(2,26))
                group = ("outside" if not member else "latest_missing" if last is None else
                         "sparse_history" if recent<4 or window<18 else "ready")
                if end <= CUT:
                    if group == "ready" and y is not None:
                        train.append((orbit,last,y))
                else:
                    require(t-25*H>=CUT and iso(t) not in test, "Boundary")
                    test[iso(t)] = (orbit,iso(t+24*H),r,int(member),last,recent,window,group,y)
            t += 24*H
    return train,test


def estimate(train):
    """Univariate standardized AR with unpenalized intercept and normalized orbit weights."""
    counts = Counter(orbit for orbit,_,_ in train)
    def moment(term):
        return math.fsum(term(x,y)/counts[orbit] for orbit,x,y in train)/len(counts)
    xbar = moment(lambda x,y:x)
    ybar = moment(lambda x,y:y)
    var = moment(lambda x,y:(x-xbar)**2)
    cov = moment(lambda x,y:(x-xbar)*(y-ybar))
    beta = cov/(1.01*var)
    return lambda x:ybar+beta*(x-xbar), dict(n=len(train), orbits=len(counts), slope=beta, intercept=ybar-beta*xbar)


def check_contrast(result, left, right):
    require(result["orbits"]==len(left)==len(right), "Orbit count")
    x,y = math.sqrt(fmean(left)),math.sqrt(fmean(right))
    for field,value in (("a_rmse",x),("b_rmse",y),("delta_rmse",x-y),("delta_mse",fmean(left)-fmean(right))):
        same(result[field],value)
    if len(left)>1:
        gaps = [math.sqrt(fmean(left[:i]+left[i+1:]))-math.sqrt(fmean(right[:i]+right[i+1:]))
                for i in range(len(left))]
        same(result["leave_one_orbit_out"][0],min(gaps))
        same(result["leave_one_orbit_out"][1],max(gaps))


def verify_scores(rows, table):
    all_scopes = {
        "calendar":rows, "legacy":[r for r in rows if r["legacy_member"]=="1"],
        "added":[r for r in rows if r["legacy_member"]=="0"],
        "sparse":[r for r in rows if r["reason"]=="sparse_history"],
        "latest_missing":[r for r in rows if r["reason"]=="latest_missing"],
        "complete_legacy":[r for r in rows if r["n24"]=="24"],
        "incomplete_legacy":[r for r in rows if r["legacy_member"]=="1" and r["n24"]!="24"]}
    def group(data, fn):
        by = defaultdict(list)
        for r in data:
            val = fn(r)
            if val is not None:
                by[r["orbit"]].append(val)
        return {orb:fmean(v) for orb,v in by.items()}
    def loss(r, arm):
        x = r[arm]
        return (x-r["y"])**2 if x is not None and r["y"] is not None else None
    for name,data in all_scopes.items():
        scope = table["strata"][name]
        require(len(data)==scope["eligible"] and sum(r["y"] is not None for r in data)==scope["verified"], name)
        for arm,status in scope["errors"].items():
            errors = [loss(r,arm) for r in data if loss(r,arm) is not None]
            by = group(data,lambda r:loss(r,arm))
            require(len(errors)==status["scored"] and sum(r[arm] is not None for r in data)==status["issued"], arm)
            same(status["day_rmse"], math.sqrt(fmean(errors)) if errors else None)
            same(status["orbit_rmse"],math.sqrt(fmean(by.values())) if by else None)
    for label, arms in table["measured_difficulty"].items():
        a,b = [all_scopes[key] for key in label.split("_minus_")]
        for arm,res in arms.items():
            sides = [group(z,lambda r:loss(r,arm)) for z in (a,b)]
            both = sorted(sides[0].keys() & sides[1].keys())
            require(res["orbit_ids"]==both, "Common orbit IDs")
            check_contrast(res,*[[x[k] for k in both] for x in sides])
            if arm == "constant":
                for index,(ya,yb) in enumerate(((400.,1000.),(1000.,400.))):
                    x,y = [group(z,lambda r:(400.-(fill if r["y"] is None else r["y"]))**2)
                           for z,fill in ((a,ya),(b,yb))]
                    keys = sorted(x.keys() & y.keys())
                    bound = math.sqrt(fmean(x[k] for k in keys))-math.sqrt(fmean(y[k] for k in keys))
                    same(res["all_truth_bounds"]["delta_rmse"][index],bound)
    for label,res in table["relaxed_minus_strict"].items():
        data = all_scopes[label]
        check_contrast(res["observed"],*[list(group(data,lambda r:loss(r,arm)).values())
                                          for arm in ("relaxed_policy","strict_policy")])
        for idx,method in enumerate((min,max)):
            def gap(r):
                ys = [r["y"]] if r["y"] is not None else [125.,1000.]
                return method((r["relaxed_policy"]-y)**2-(r["strict_policy"]-y)**2 for y in ys)
            same(fmean(group(data,gap).values()),res["all_truth_delta_mse_bounds"][idx])
        if label=="calendar":
            same(res["sparse_mse_contribution"],res["observed"]["delta_mse"])


def run(core,data,folder):
    require(digest(Path(__file__).with_name("protocol.md")) == PROTOCOL, "Protocol")
    require(digest(folder/"ledger.csv") == LEDGER, "Ledger")
    measurements = json.loads((folder/"scores.json").read_bytes())
    with (folder/"ledger.csv").open(encoding="utf8",newline="") as stream:
        rows = list(csv.DictReader(stream))
    require(len(rows)==2031 and measurements["ledger_sha256"]==LEDGER, "Ledger size")
    archive = {m:read_data(core,data,m) for m in ("solo","psp")}
    result = {}
    for mission,source in (("solo","psp"),("psp","solo")):
        target = archive[mission][1]
        predict, fit = estimate(archive[source][0])
        scope = []
        keys = set()
        for r in rows:
            if r["mission"] != mission:
                continue
            i = r["issue_utc"]
            require(i not in keys,"Repeated UTC")
            keys.add(i)
            orbit,t,rad,active,last,n6,n24,state,y = target[i]
            require((orbit,t,active,n6,n24,state,int(state=="ready"))==
                    (r["orbit"],r["target_utc"],int(r["in_domain"]),int(r["n6"]),int(r["n24"]),
                     r["reason"],int(r["legacy_member"])), i)
            same(rad,float(r["radius_au"]))
            same(y,parse(r["truth_kms"]))
            same(last,parse(r["latest_kms"]))
            relaxed = predict(last) if active and last is not None else None
            original = relaxed if state=="ready" else None
            same(relaxed,parse(r["relaxed_ar_kms"]))
            same(original,parse(r["ar_kms"]))
            if active:
                scope.append(dict(r,y=y,constant=400.,latest_kms=last,ar_kms=original,relaxed_ar_kms=relaxed,
                                  strict_policy=400. if original is None else original,
                                  relaxed_policy=400. if relaxed is None else relaxed))
        require(keys==set(target),"Missing UTC")
        verify_scores(scope,measurements["directions"][mission])
        result[mission] = dict(checked=len(keys),in_domain=len(scope),source=source,fit=fit)
    return dict(status="passed",ledger_sha256=LEDGER,scores_sha256=digest(folder/"scores.json"),
                directions=result,checked="COHOWeb fixed-width fields, JPL orbital extrema and midpoints, all test "
                "candidate states, targets, analytic AR, measured point contrasts, leave-one-out ranges, identification bounds",
                tolerance=1e-8,excludes="Random bootstrap draws")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("core","data","run","out"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    receipt = run(args.core,args.data,args.run)
    with args.out.open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(receipt,stream,indent=2,allow_nan=False)
        stream.write("\n")
    print(json.dumps(receipt))
