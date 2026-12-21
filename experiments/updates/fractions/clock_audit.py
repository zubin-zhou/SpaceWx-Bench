"""Stand-alone check of the public clocks, caps, losses and common outcomes. Standard library only."""
from collections import defaultdict, Counter
from datetime import datetime, timedelta
from fractions import Fraction
from itertools import product
from pathlib import Path
from hashlib import sha256
from statistics import fmean
import argparse
import csv
import json
import math

DAY=timedelta(days=1)
M=timedelta(minutes=1)
SLOTS="E3 M2 P2 E2 M1 P1 E1".split()
TDF=["M2","P2","M1","P1"]
EVEN=["E3","E2","E1"]


def need(flag,label):
    if not flag:
        raise ValueError(label)


def read(file):
    with file.open(encoding="utf8",newline="")as io:
        yield from csv.DictReader(io,strict=True)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def ts(v):
    return v.strftime("%Y-%m-%dT%H:%M:%SZ")


def era(t):
    return "2013-19" if t.year<=2019 else "2020-22" if t.year<=2022 else "2023-25" if t.year<=2025 else "2026-Q3"


def close(x,y,where):
    need(math.isclose(float(x),float(y),rel_tol=6e-9,abs_tol=4e-10),where)


def source(home):
    """Index each product by target and nominal slot. No calls to either study's router."""
    data=defaultdict(dict)
    def keep(name,d,k,when,values,file):
        key=(name,d)
        need(k not in data[key] and when and file, "Non-unique slot")
        data[key][k]=(when,values,k+"/"+when+"/"+file)
    for p in ("decade/messages.csv","kp/wire.csv"):
        for q in read(home/p):
            if q["state"]!="chosen":
                continue
            t=q["scheduled_utc"]
            date=datetime.fromisoformat(t[:10])
            hour=t[11:16]
            need(hour in ("00:30","12:30"),"Unexpected cycle")
            release=max(q["wmo_utc"],q["issued_utc"])
            for i in (1,2):
                d=date+i*DAY
                k=("M" if hour=="00:30"else "P")+str(i)
                tag=d.date().isoformat()
                vector=" ".join(q[f"day{i}_h{j:02d}"]for j in range(0,24,3))
                keep("wire",tag,k,release,vector,q["member"])
                keep("printed",tag,k,q["issued_utc"],vector,q["member"])
                if q.get("radio")=="ok" and d.year<=2022:
                    keep("radio",tag,k,release,q["r3_day"+str(i)],q["member"])
    for q in read(home/"flare/forecasts.csv"):
        if q["archive"]=="iem" and q["state"]=="ok":
            keep("radio",q["target_utc"][:10],TDF[int(q["cycle"])],
                 max(q["archive_utc"],q["issued_utc"]),q["r3_pct"],q["message"])
    ncei=defaultdict(list)
    for p in ("kp/data/updates.csv","kp/data-2026/updates.csv"):
        for q in read(home/p):
            if q["kp_thirds"]:
                ncei[q["target_utc"][:10],int(q["cycle"]),q["issued_utc"],q["file"]].append((q["target_utc"],q["kp_thirds"]))
    for (date,c,when,file),group in ncei.items():
        need(len(group)==8,"NCEI integrity")
        keep("ncei",date,TDF[c],when," ".join(z for t,z in sorted(group)),file)
    evening=Counter()
    for r in read(home/"evening/editions.csv"):
        if r["state_x"]!="first":
            continue
        evening[r["product"]]+=1
        slot=datetime.fromisoformat(r["nominal_utc"][:10])
        for j in (1,2,3):
            file="#".join(r[c]for c in ("member","sha256","occurrence"))
            keep(r["product"],(slot+DAY*j).date().isoformat(),"E"+str(j),
                 max(r["wmo_utc"],r["issued_utc"]),r["x"+str(j)],file)
    need(evening=={"DAYPRE":4867,"DAYDSF":2},"Available X editions")
    return data


def check_route(r,sources):
    day,name,kind=r["date"],r["comparison"],r["task"]
    d=datetime.fromisoformat(day)
    midnight=kind=="X" and name not in TDF
    if not midnight:
        n={"Kp":"wire","X":"radio"}[kind]
        j=TDF.index(name) if name in TDF else 3
        slack={"P1_grace0":0,"P1_grace60":60}.get(name,5)
        if name.endswith("_printed"):
            n="ncei" if name.startswith("NCEI")else "printed"
        options=sources[n,day]
        seq=TDF
        old,new=j-1,j
        due=early=ts(d-2*DAY+(30+j*720+slack)*M)
        hold="6 6 6 6 6 6 6 6"if kind=="Kp" else "5"
    else:
        code,lead,mode=name.split(".")if "."in name else ("DSF_TDF",name,"cap")
        u,v=map(int,lead.split("_"))
        old,new=3*(3-u//24),3*(3-v//24)
        due=ts(d+DAY-v*60*M)
        early=ts(d+DAY-u*60*M)if mode=="own"else due
        seq=SLOTS
        options=dict(sources["radio",day])if "TDF"in code else {}
        if code!="TDF":
            options.update(sources["DAYDSF" if code.startswith("DSF")else "DAYPRE",day])
        hold="5"
    def latest(cap,limit):
        for k in reversed(seq[:cap+1]):
            if k not in options:
                continue
            when,value,identity=options[k]
            if when<limit or (not midnight and when==limit):
                return k,value,identity
        return None,hold,"-"
    i,a,left=latest(old,early)
    j,b,right=latest(new,due)
    status="hold"if i==j else "replace"if i is not None else "first"
    best="direct"if (i,j)==(seq[old],seq[new])else "other"
    expected=era(d),due,left,right if i!=j else "-",status,a,b,best
    actual=tuple(r[q]for q in ("group","issue","old","new","origin","baseline","offered","category"))
    need(expected==actual,"Route "+str((kind,day,name)))


def kp(data,home,reference,answer):
    truth={}
    for p in ("decade","kp","kp/data-2026"):
        for q in read(home/p/("observations.csv" if "/"in p else "data/observations.csv")):
            need(q["target_utc"] not in truth,"Duplicate cell")
            truth[q["target_utc"]]=int(q["kp_thirds"])
    need(len(truth)==40168,"Kp coverage")
    for period,roster in data.items():
        full=flat=align=maef=maep=0
        hits=[0]*8
        warnings=events=0
        actual=Counter()
        for r in roster:
            y=[int(truth[r["date"]+f"T{i:02d}:00:00Z"])for i in range(0,24,3)]
            x=list(map(int,r["offered"].split()))
            m=sum(x)
            dy=any(v>=15 for v in y)
            for i,(a,b) in enumerate(zip(x,y,strict=True)):
                full+=64*(a-b)**2
                flat+=(m-8*b)**2
                maef+=abs(m-8*b)
                maep+=8*abs(a-b)
                align+=2*(8*a-m)*(8*b-sum(y))
                events+=int(b>=15)
                warnings+=int(a>=15)
                for shift in range(8):
                    hits[shift]+=int(b>=15 and x[(i-shift)%8]>=15)
            actual["issued",max(x)>=15,dy]+=1
            actual["mean",m>=120,dy]+=1
        size=len(roster)*8
        delta=(flat-full)/576/size
        ref=reference["profiles",period]
        close(ref["gain"],delta,"Profile loss")
        close(ref["mae_gain"],(maef-maep)/24/size,"Profile absolute loss")
        close(reference["alignment",period]["alignment"],align/576/size,"Alignment")
        for j,h in enumerate(hits):
            ref=reference["phase",period,str(j)]
            close(h,ref["hits"],"Count at phase")
            close(warnings-h,ref["false_alarms"],"Phase false alarms")
            close(sum(hits)/8,ref["expected_hits"],"Slot chance")
        for k in ("issued","mean"):
            ref=reference["events",period,k]
            for field,v in (("hits",actual[k,True,True]),("false_alarms",actual[k,True,False]),
                            ("misses",actual[k,False,True])):
                need(int(ref[field])==v,"Event operating point")
        answer["kp_days"]+=len(roster)
        answer["kp_rotations"]+=len(hits)


def catalog(home):
    labels={}
    for p in ("decade/data/days.csv","flare/data/days.csv"):
        for r in read(home/p):
            fields={r[k]for k in ("flux","edited","code","start","scale")if k in r}
            unknown=len(fields)!=1 or r["uncertain"]=="1"
            labels[r["target_utc"][:10]]=(int(r["flux"]),unknown,unknown or int(r["flares"])==0)
    need(len(labels)==5021,"X roster")
    return labels

def decisions(u,v,outcome,mask,checkpoints,answer):
    """Enumerate changed costs instead of integrating the probability histograms."""
    values={k:[[0,0]for _ in range(200)]for k in ("low","nominal","high")}
    truth=[]
    for a,b,y,free in zip(u,v,outcome,mask,strict=True):
        if a==b:
            continue
        one=1 if b>a else -1
        truth.append((a,b,y,one,free))
        for i in range(min(a,b),max(a,b)):
            for j in (0,1):
                options=[one*(200*z-i-j)for z in ((0,1) if free else (y,))]
                values["low"][i][j]+=min(options)
                values["nominal"][i][j]+=one*(200*y-i-j)
                values["high"][i][j]+=max(options)
    for idx,r in enumerate(checkpoints):
        for key,vec in values.items():
            need(vec[idx]==[int(r[key+"_left"]),int(r[key+"_right"])],"Action interval")
        need(int(r["denom"])==200*len(u) and int(r["left"])==idx,"Cost units")
        answer["cost_segments"]+=1


def visit(sums):
    """All attainable integer totals with their fewest label changes."""
    attainable={0:0}
    for x in sums:
        new=dict(attainable)
        for base,n in attainable.items():
            new[base+x]=min(n+1,new.get(base+x,n+1))
        attainable=new
    return attainable


def xcheck(data,home,refs,curves,answer):
    labels=catalog(home)
    for period,pair in sorted(data.items()):
        dates=sorted(pair["PRE_TDF"])
        need(set(dates)==set(pair["DSF_TDF"]),"Target mismatch")
        y=[labels[d][0]for d in dates]
        for version,field in (("disputed",1),("wide",2)):
            can=[labels[d][field] for d in dates]
            joint=Counter()
            before=0
            for name in ("PRE_TDF","DSF_TDF"):
                rows=pair[name]
                u=[int(rows[d]["baseline"]) for d in dates]
                v=[int(rows[d]["offered"]) for d in dates]
                mark=(name+".48_24.cap",period,version)
                tips=refs[("tips",)+mark]
                base=0
                wiggle={}
                for d,a,b,t,allow in zip(dates,u,v,y,can,strict=True):
                    nominal=(a-100*t)**2-(b-100*t)**2
                    base+=nominal
                    if allow and a!=b:
                        wiggle[d]=(a-100+100*t)**2-(b-100+100*t)**2-nominal
                weight=1 if name=="PRE_TDF"else -1
                before+=base*weight
                for d,inc in wiggle.items():
                    joint[d]+=inc*weight
                attainable=visit(wiggle.values())
                answer["binary_assignments_checked"]+=2**len(wiggle)
                flips=[n for delta,n in attainable.items()if (delta+base)*base<=0]
                count=min(flips,default=None)
                need(int(tips["numerator"])==base and tips["min_flips"]==("" if count is None else str(count)),
                     "Exact label changes")
                if count:
                    solution=tips["assignment"].split()
                    ids=[s.split(">")[0]for s in solution]
                    need(len(set(ids))==count and all(int(s[-1])!=labels[s[:-2]][0]for s in solution),
                         "Witness labels")
                    need(base+sum(wiggle[d]for d in ids)==int(tips["attained"]),"Witness result")
                denom=10000*len(dates)
                lower,upper=(base+min(attainable))/denom,(base+max(attainable))/denom
                bound=refs[("fractions",)+mark]
                close(lower,bound["gain_low"],"Lower endpoint")
                close(upper,bound["gain_high"],"Upper endpoint")
                # Example fraction chosen to illustrate an interval after seeing both results.
                for frac in (Fraction(1,2),Fraction(3,5)):
                    mixed=[(1-frac)*a+frac*b for a,b in zip(u,v)]
                    gain=sum((a-100*t)**2-(b-100*t)**2 for a,b,t in zip(u,mixed,y))
                    for key,delta in (("lower",min(attainable)),("upper",max(attainable))):
                        actual=(gain+frac*delta)/denom
                        nominal=frac*(base+delta)/denom+float(bound["movement"])*frac*(1-frac)
                        close(actual,nominal,"Mixture identity")
                a2,b2=[2*v0 for v0 in u],[2*v0 for v0 in v]
                mid=[l+r for l,r in zip(u,v)]
                for step,z,w in (("full",a2,b2),("half",a2,mid),("finish",mid,b2)):
                    decisions(z,w,y,can,curves[mark+(step,)],answer)
            support=visit(joint.values())
            both=refs["shared",period,version]
            close((before+min(support))/denom,both["low"],"Shared lower")
            close((before+max(support))/denom,both["high"],"Shared upper")
            answer["joint_assignments_checked"]+=2**len(joint)


def verify(main,ledger,mid,second,third,dest):
    sources=source(main/"experiments")
    answer=Counter()
    profiles=defaultdict(list)
    x=defaultdict(lambda:defaultdict(dict))
    seen=set()
    for file in (ledger/"reports.csv",mid/"midnight.csv"):
        for r in read(file):
            k,n,p,d=(r[v]for v in ("task","comparison","group","date"))
            need((k,n,d)not in seen,"Duplicate route")
            seen.add((k,n,d))
            check_route(r,sources)
            answer[k+"_routes"]+=1
            if k=="Kp" and n=="P1":
                profiles[p].append(r)
            if n in ("PRE_TDF.48_24.cap","DSF_TDF.48_24.cap"):
                x[p][n.split(".")[0]][d]=r
    refs={}
    for label,f in (("alignment",second/"alignment.csv"),("profiles",second/"profiles.csv"),
                    ("phase",third/"phase_warnings.csv"),("events",second/"kp_events.csv")):
        for r in read(f):
            if r["verifier"]=="gfz" and r["scope"]=="calendar" and r["comparison"]=="P1":
                if r.get("comparator","mean")!="mean" or r.get("unit","day")!="day":
                    continue
                key=(label,r["period"])
                if label in ("phase","events"):
                    key+=(r["shift"if label=="phase"else "method"],)
                refs[key]=r
    kp(profiles,main/"experiments",refs,answer)
    for key,file in (("tips",second/"x_tips.csv"),("fractions",third/"fractions.csv"),("shared",third/"shared.csv")):
        for r in read(file):
            if r["task"]!="X":
                continue
            k=(key,) if key=="shared"else (key,r["comparison"])
            refs[k+(r["period"],r["version"])]=r
    curves=defaultdict(list)
    for r in read(third/"utility_curve.csv"):
        curves[r["comparison"],r["period"],r["version"],r["step"]].append(r)
    xcheck(x,main/"experiments",refs,curves,answer)
    need(answer["Kp_routes"]==27843 and answer["X_routes"]==150630 and answer["kp_days"]==5021
         and answer["cost_segments"]==9600,"Incomplete clocks")
    with dest.open("x",encoding="utf8",newline="\n")as io:
        json.dump(answer,io,sort_keys=True,indent=2)
        io.write("\n")
    print(dict(answer))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for arg in ("main","ledger","mid","second","third","dest"):
        ap.add_argument(arg,type=Path)
    verify(**vars(ap.parse_args()))
