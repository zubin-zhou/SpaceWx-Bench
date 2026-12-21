"""Freeze a single legacy Kp amplitude without consulting later labels."""
import csv
from fractions import Fraction
from pathlib import Path
from argparse import ArgumentParser
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from issue import rows, need, sha, save, checked, inputs, HERE, get


def checkpoint():
    need(sha(HERE/"second.json")=="771581875b4192bdd6bcf9bea16a7291432371a17379f7260aeac3f0b1ae2229",
         "Second receipt")
    for name,digest in get(HERE/"second.json")["inputs"].items():
        if name.startswith("src/"):
            need(sha(HERE/name[4:])==digest,"Earlier stage mismatch "+name)


def issue(main,ledger,out):
    checkpoint()
    need(sha(ledger/"reports.csv")=="efcebd1e05c5efcb83ad0d56faed894e9ba01a8285594bd2d62ccebef18097c5",
         "Issued reports")
    pre=checked(main,"experiments/decade/data/observations.csv",inputs()["main"])
    obs={r["target_utc"]:int(r["kp_thirds"]) for r in rows(pre) if r["target_utc"][:4]<"2020"}
    need(len(obs)==2556*8, "Legacy dates")
    product=square=0
    future=[]
    for r in rows(ledger/"reports.csv"):
        if r["task"]!="Kp" or r["comparison"]!="P1":
            continue
        d=r["date"]
        model=list(map(int,r["offered"].split()))
        profile=[8*z-sum(model) for z in model]
        if d[:4]<"2020":
            truth=[obs[d+f"T{h:02d}:00:00Z"]for h in range(0,24,3)]
            product+=sum(p*8*y for p,y in zip(profile,truth,strict=True))
            square+=sum(p*p for p in profile)
        if d[:4]>="2023":
            need(r["issue"][:4]>="2022" and r["issue"][:10]<d, "Feedback boundary")
            future.append((d,r["issue"],sum(model),profile))
    need(len(future)==1369 and square>0, "Forecast counts")
    beta=min(Fraction(1),max(Fraction(0),Fraction(product,square)))
    out.mkdir(parents=True)
    file=out/"shape.csv"
    with file.open("x",encoding="utf8",newline="")as io:
        c=csv.writer(io,lineterminator="\n")
        c.writerow(["date","issue","forecast"])
        for d,issued,total,profile in future:
            c.writerow([d,issued," ".join(str((total+beta*q)/24)for q in profile)])
    result={"training_days":2556,"train_end":"2019-12-31","cases":len(future),"beta":str(beta),
            "product":product,"power":square,"source":sha(HERE/"amplitude.py"),"shape":sha(file)}
    save(out/"amplitude.json",result)
    print(result)


if __name__=="__main__":
    ap=ArgumentParser(description=__doc__)
    for key in ("main","ledger","out"):
        ap.add_argument(key,type=Path)
    issue(**vars(ap.parse_args()))
