"""Independent, read-only raw-file audit. No imports from the fits, routing or scoring code."""
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import argparse
import csv
import json
import math
import re
import numpy as np
from threadpoolctl import threadpool_limits

H=timedelta(hours=1)
DAY=24*H
CUT=datetime(2023,1,1)
BASE=datetime(1970,1,1)


def require(ok,where):
    if not ok:
        raise ValueError(where)


def parse(s):
    return datetime.fromisoformat(s.removesuffix("Z"))


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def read(p):
    with p.open(encoding="utf8",newline="")as stream:
        return list(csv.DictReader(stream))


def near(x,y,where):
    if x is None or y in (None,""):
        require(x is None and y in (None,""),where)
    else:
        require(abs(float(x)-float(y))<3e-9,where)


def wind_files(folder,files):
    magnet,plasma={},{}
    used=0
    for r in files:
        name=r["path"]
        if not re.fullmatch(r"(?:[0-9]{6}_wind_mag_1hour\.asc|wind_merged_hr[0-9]{4}\.txt)",name):
            continue
        f=folder/name
        require(digest(f)==r["sha256"],"Wind source identity")
        used+=1
        with f.open(encoding="ascii")as stream:
            for row in stream:
                if not row.strip():
                    continue
                v=list(map(float,row.split()))
                if name.endswith(".asc"):
                    require(len(v)==21,"MFI")
                    try:
                        y,m,d,h,t=map(int,v[:5])
                        time=datetime(y,m,d,h)
                    except ValueError:
                        continue
                    if not 0<=t<60 or f"{y:04d}{m:02d}"!=name[:6]:
                        continue
                    require(time not in magnet,"Duplicate MFI")
                    def point(n):
                        return v[n]if v[15]>0 and math.isfinite(v[n]) and v[n]>-1e30 else np.nan
                    magnet[time]=(point(10) if v[10]>=0 else np.nan,point(9))
                else:
                    require(len(v)==18,"Wind COHO")
                    time=datetime(int(v[0]),1,1)+int(v[1]-1)*DAY+int(v[2])*H
                    require(time not in plasma,"Duplicate plasma hour")
                    plasma[time]=tuple(v[j]if 0<v[j]!=bad else np.nan for j,bad in ((10,99999.9),(16,999.99)))
    require(used==219,"Wind file counts")
    return magnet,plasma


def wind(kit,folder,refit,registered):
    require(digest(kit)=="4d4a0ff1c7d8a08c4a4bbb20f7fdbdffdd2ae160ea62df0e364162d94470b9ba","Membership")
    with ZipFile(kit)as bundle,ZipFile(BytesIO(bundle.read("r2/public_manifest.zip")))as split:
        magnetic,plasma=wind_files(folder,json.loads(split.read("wind_raw_file_manifest.json")))
        families=json.loads(split.read("folds.json"))["c1_wind_b72"]
    def field(t):
        return magnetic.get(t,(np.nan,np.nan))[0]
    def history(t):
        empty=(np.nan,np.nan)
        data=[]
        for offset in range(2,26):
            when=t-offset*H
            b,z=magnetic.get(when,empty)
            v,rho=plasma.get(when,empty)
            data.append((b,v,rho,z))
        return np.array(data).T.ravel()
    models={}
    used={}
    for yr,group in families.items():
        cut=datetime(int(yr)-1,12,5)
        require(cut==parse(group["fit_cutoff_utc"]),"Wind fit clock")
        for h in (24,48,72):
            times=[parse(o)for o in group["target_valid_fit_origins_utc"]]
            fit=[t for t in times if t+(h+2)*H<cut and math.isfinite(field(t+h*H))]
            X=np.stack([history(t) for t in fit])
            y=np.array([field(t+h*H)for t in fit])
            require(np.isfinite(X).all(),"Training gaps")
            blocks=(("b",[0]),("mag",[0,3]),("plasma",[1,2]),("all",[0,1,2,3]))
            for name,source in blocks:
                j=[24*k+i for k in source for i in range(24)]
                x=X[:,j]
                center=x.mean(axis=0)
                scale=x.std(axis=0)
                z=(x-center)/np.where(scale>0,scale,1)
                # Augmented least squares via SVD. Intercept is unpenalized.
                coef=np.linalg.lstsq(np.vstack((z,np.eye(len(j)))),
                                     np.r_[y-y.mean(),np.zeros(len(j))],rcond=None)[0]
                models[yr,h,name]=(j,center,scale,coef,float(y.mean()))
    def evaluate(raw,yr,h,name):
        j,mu,s,b,mean=models[yr,h,name]
        return mean+float(np.nan_to_num((raw[j]-mu)/s)@b)
    official={(v["issue_utc"],int(v["lead"])):v for v in registered if v["task"]=="Wind"}
    for q in read(refit/"nested.csv"):
        yr,h,t=q["fold"],int(q["lead"]),parse(q["issue"])
        raw=history(t)
        origin=official[q["issue"],h]
        require(origin["target_utc"]==q["target"] and t+h*H==parse(q["target"]), "Target identity")
        flags=np.isfinite(raw).reshape(4,24).all(axis=1)
        for k,ok in (("b_ready",flags[0]),("mag_ready",flags[0]and flags[3]),
                     ("plasma_ready",flags[1]and flags[2]),("complete",flags.all())):
            require(int(q[k])==int(ok),"Wind readiness")
        for name in ("b","mag","plasma","all"):
            near(evaluate(raw,yr,h,name),q[name],"Wind independent regression "+name)
        near(raw[0]if np.isfinite(raw[0])else models[yr,h,"all"][-1],q["persistence"],"Wind backup")
        near(q["current"],origin["current"],"Current service")
        near(q["all"],origin["flex"],"Reproduced Wind")
        actual=field(t+h*H)
        near(actual if np.isfinite(actual)else None,origin["truth"],"Wind labels")
        used[q["target"],h]=raw,yr
    pairs=read(refit/"hybrid.csv")
    for r in pairs:
        x,old=used[r["target"],72]
        z,fresh=used[r["target"],24]
        for i in range(8):
            a=x.copy().reshape(4,24)
            if i&4:
                a[[0,3]]=z.reshape(4,24)[[0,3]]
            if i&2:
                a[[1,2]]=z.reshape(4,24)[[1,2]]
            yr,h=(fresh,24)if i&1 else (old,72)
            near(evaluate(a.ravel(),yr,h,"all"),r[f"f{i:03b}"],"Wind hybrids")
    require(len(pairs)==457 and len(used)==2076 and len(models)==48,"Wind reconstruction")
    return dict(wind_files=219,wind_fits=len(models),nested_forecasts=len(used)*4,hybrid_forecasts=8*len(pairs))

def spacecraft(main,folder,mission):
    parent=main/"benchmark/c5/core"
    record=parent/"results/receipts.json"
    vfile=parent/"vector_hashes.json"
    require(digest(record)=="ca2a713d2a5b7ea0a797c72d8e9498e1bc403a6e777126b50ebcf86461e11602"and
            digest(vfile)=="2b6d04b1b927c710a7617166be6d3f9ed19b8755408c8c4185c3fc6bf8eced73","Physics manifest")
    sources=json.loads(record.read_bytes())["files"]
    role=mission+"_orbits"
    text=json.loads((folder/sources[role]["file"]).read_bytes())["result"].split("$$SOE")[1].split("$$EOE")[0]
    require(sha256(text.encode()).hexdigest()==json.loads(vfile.read_bytes())[role],"JPL vectors")
    times,radii=[],[]
    for line in text.strip().splitlines():
        fields=line.split(",")
        times.append(BASE+timedelta(minutes=round((float(fields[0])-2440587.5)*1440-69.184/60)))
        radii.append(math.hypot(*map(float,fields[2:5]))/149597870.7)
    require(all(b-a==6*H for a,b in zip(times,times[1:])),"Six-hour trajectory")
    def radius(t):
        # A half-hour bin center. At a forecast's latest input the right bracket is the issue.
        i=bisect_right(times,t)-1
        if i<0 or i>=len(times)-1:
            return -1
        s=(t-times[i]+H/2)/(6*H)
        return radii[i]*(1-s)+radii[i+1]*s
    peaks=[k for k in range(1,len(times)-1) if radii[k-1]<radii[k]>radii[k+1]]
    arcs=[]
    for i,j in zip(peaks,peaks[1:]):
        if times[i]<CUT<times[j]:
            continue
        low=min(range(i,j),key=radii.__getitem__)
        arcs.append((times[i],times[j],mission+"_"+times[low].strftime("%Y%m%d")))
    grid={r["orbit"]:(parse(r["start_utc"]),parse(r["end_utc"]))for r in read(main/"experiments/revision/orbits.csv")
          if r["task"]==mission}
    require({name:(t,u)for t,u,name in arcs if t>=CUT}==grid,"Aphelia")
    speed={}
    widths=(4,4,3,7,7,7,9,9,9,9,8,8,8,8,8,8,8,10)
    def value(row,col):
        start=sum(widths[:col])
        return float(row[start:start+widths[col]])
    for yr in range(2018 if mission=="psp"else 2020,2026):
        meta=sources[mission+"_annual_"+str(yr)]
        p=folder/meta["file"]
        require(digest(p)==meta["sha256"],"Annual source")
        with p.open(encoding="ascii")as stream:
            for row in stream:
                t=datetime(yr,1,1)+int(value(row,1)-1)*DAY+int(value(row,2))*H
                v,d=value(row,10),value(row,16)
                if 125<=v<=1000 and .01<=d<=9500 and .04<=radius(t)<1.05:
                    require(t not in speed,"Duplicate speed")
                    speed[t]=v
    tr,te=defaultdict(list),{}
    for start,end,name in arcs:
        origin=(start+25*H).replace(hour=0)
        while origin+25*H<=end:
            if start<=origin-25*H and .32<=radius(origin-2*H)<.80:
                z=[speed.get(origin-i*H)for i in range(2,26)]
                missing=z.count(None)
                strict=z[0]is not None and missing<=6 and z[:6].count(None)<=2
                for h in (24,48,72):
                    target=origin+h*H
                    if target+H>end:
                        continue
                    if end<=CUT and strict and target in speed:
                        tr[h].append((name,z[0],speed[target]))
                    if start>=CUT:
                        te[origin,h]=(name,z[0],strict,missing,speed.get(target))
            origin+=DAY
    return tr,te


def transfer(main,folder,registered):
    panel={m:spacecraft(main,folder,m)for m in ("solo","psp")}
    data={(r["task"],parse(r["issue_utc"]),int(r["lead"])):r for r in registered if r["task"]in panel}
    hits=0
    for source,name in (("solo","psp"),("psp","solo")):
        for h in (24,48,72):
            train=panel[source][0][h]
            n=Counter(x[0]for x in train)
            mx,my=[math.fsum(x[j]/n[x[0]]for x in train)/len(n) for j in (1,2)]
            # A standardized scalar ridge is linear in the original units.
            var=math.fsum((x-mx)**2/n[g]for g,x,y in train)
            cov=math.fsum((x-mx)*(y-my)/n[g]for g,x,y in train)
            slope=cov/(1.01*var)
            for (t,k),(group,v,strict,missing,truth) in panel[name][1].items():
                if h!=k:
                    continue
                r=data[name,t,h]
                require(r["group"]==group and int(r["gaps"])==missing and
                        parse(r["target_utc"])==t+h*H,"Transfer roster")
                pred=my+slope*(v-mx) if v is not None else None
                near(pred,r["flex"],"Transfer AR")
                near(pred if strict else None,r["strict"],"Transfer strict")
                near(v if v is not None else 400,r["last"],"Transfer backup")
                near(truth,r["truth"],"Transfer verification")
                hits+=1
    require(hits==len(data)==3987,"Transfer cases")
    return dict(speed_years=14,trajectories=2,ar_fits=6,issued_targets=hits)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("main","kit","cache","registered","refit","out"):
        ap.add_argument(key,type=Path)
    args=ap.parse_args()
    src=args.registered/"evaluation.csv"
    require(digest(src)in ("a8f39b47b57972a2ed91c4324eb36a03fbe335fd53b1b4e67ebd80304a648ef8",
            "7ae901366e543f9188e232810ef21bb517f955db414e08c9de833a0ee43e0311"),"Registered result")
    registered=read(src)
    with threadpool_limits(limits=1):
        result=wind(args.kit,args.cache/"wind",args.refit,registered)
        result.update(transfer(args.main,args.cache/"spacecraft",registered))
    with args.out.open("x",encoding="utf8",newline="\n")as io:
        json.dump(result,io,sort_keys=True,indent=2)
        io.write("\n")
    print(result)


if __name__=="__main__":
    main()
