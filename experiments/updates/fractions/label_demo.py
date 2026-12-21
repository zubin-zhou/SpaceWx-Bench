"""Apply the generic seal and verification API to the two 48-to-24 h X services.

This check uses the locked historical calendar. The 3/5 fraction illustrates an overlap
found after outcomes were known. It is not trained or recommended for deployment.
"""
from pathlib import Path
from collections import defaultdict
from fractions import Fraction as F
from argparse import ArgumentParser
import csv
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import certificate as api
from clock_audit import catalog


def dump(path,obj):
    with path.open("x",encoding="utf8",newline="\n")as io:
        json.dump(obj,io,sort_keys=True,indent=2,default=str)
        io.write("\n")


def write(p,cols,seq):
    with p.open("x",encoding="utf8",newline="")as io:
        out=csv.writer(io,lineterminator="\n")
        out.writerow(cols)
        out.writerows(seq)


def prepare(file,folder):
    api.check(api.digest(file)=="8e3f192730c98bf5edd5905be5523b846c3bd1058ce5b1fc25cbc071c55858dc","Issuance")
    folder.mkdir(parents=True)
    entries=defaultdict(list)
    with file.open(encoding="utf8",newline="")as stream:
        for r in csv.DictReader(stream):
            if r["comparison"] not in ("DSF_TDF.48_24.cap","PRE_TDF.48_24.cap"):
                continue
            name=r["comparison"][:3]
            t=r["issue"]
            api.check(t==r["date"]+"T00:00:00Z","Deadline")
            def ready(slot):
                return t if slot=="-"else slot.split("/")[1]
            a,b=F(int(r["baseline"]),100),F(int(r["offered"]),100)
            entries[r["group"],name].append((t,t,t,t,ready(r["old"]),ready(r["new"]),a,b,1))
    api.check(len(entries)==8,"Eras")
    index={}
    for pair,seq in sorted(entries.items()):
        key="_".join(pair)
        file=folder/(key+".csv")
        write(file,api.PRED,seq)
        index[key]=api.seal(file)
        dump(folder/(key+".json"),index[key])
    dump(folder/"index.json",index)


def compare(main,folder,out):
    index=json.loads((folder/"index.json").read_bytes())
    for k,signature in index.items():
        api.check(api.seal(folder/(k+".csv"))==signature,"Seal mismatch")
    out.mkdir(parents=True)
    spec=json.loads(Path(__file__).with_name("inputs.json").read_bytes())
    for name in ("experiments/decade/data/days.csv","experiments/flare/data/days.csv"):
        api.check(api.digest(main/name)==spec["main"][name],"Label source")
    truth=catalog(main/"experiments")
    records=[]
    for code in sorted(index):
        period,service=code.rsplit("_",1)
        path=folder/(code+".csv")
        for kind,j in (("disputed",1),("wide",2)):
            seq=[]
            for r in api.load(path,api.PRED):
                t=r["target"]
                data=truth[t[:10]]
                lo,hi=(0,1)if data[j]else (data[0],data[0])
                seq.append((t,t,lo,hi))
            labels=out/(code+"_"+kind+".csv")
            write(labels,api.TRUTH,seq)
            result=api.verify(path,folder/(code+".json"),labels,"squared")
            z=result["result"]
            fraction=F(3,5)
            hold=fraction*(z["gain_low"]+(1-fraction)*z["movement"])
            full=(1-fraction)*(fraction*z["movement"]-z["gain_high"])
            records.append(dict(period=period,service=service,version=kind,days=len(seq),
                                better_than_old=hold,better_than_full=full,**z))
            dump(out/(code+"_"+kind+".json"),result)
    intervals=[]
    for version in ("disputed","wide"):
        for period in sorted({q["period"]for q in records}):
            a,b=[v["interior_beats_both"]for v in records if v["period"]==period and v["version"]==version]
            joint=None
            if a and b:
                l,r=max(a[0],b[0]),min(a[1],b[1])
                if l<r:
                    joint=[l,r]
            intervals.append(dict(period=period,version=version,intersection=joint))
    api.check(len(records)==16 and sum(x["days"]for x in records)==4*5021,"Missing service")
    dump(out/"summary.json",dict(services=records,common=intervals))
    print("Label certificates",api.digest(out/"summary.json"))


if __name__=="__main__":
    ap=ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="mode",required=True)
    pre=sub.add_parser("prepare")
    pre.add_argument("ledger",type=Path)
    pre.add_argument("folder",type=Path)
    verify=sub.add_parser("score")
    for key in ("main","folder","out"):
        verify.add_argument(key,type=Path)
    p=ap.parse_args()
    if p.mode=="prepare":
        prepare(p.ledger,p.folder)
    else:
        compare(p.main,p.folder,p.out)
