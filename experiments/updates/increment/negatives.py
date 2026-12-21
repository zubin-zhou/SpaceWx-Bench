"""Small executable counterexamples. Work on disposable copies in a fresh run."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path

from estimate import check_row
from locked import KEY, load, must, read, save, sha, verify, write
from participant import project, validate
from review import Reviewer, verify_bands
from score_radio import SEAL
from supply import construct

from datetime import date
import numpy as np


def run(menu,views,original,out):
    failed = []
    def reject(tag,callback):
        try:
            callback()
        except ValueError as e:
            failed.append(dict(case=tag,message=str(e)))
            return
        raise RuntimeError(f"Accepted {tag}")

    key = views/"2024-21"
    train = list(read(key/"train.csv"))
    test = list(read(key/"test.csv"))
    sample = test[:2]+[next(r for r in test if r["pair"]=="0")]
    eligible = [{k:r[k] for k in KEY} | dict(as_of_utc=r["decision_utc"],prediction=r["x"])
                for r in sample]
    must(validate(sample,eligible)==[int(r["x"]) for r in sample],"Invalid test fixture")
    must(validate(sample,list(reversed(eligible)))==[int(r["x"]) for r in sample],"Requires ordering")
    reject("duplicate",lambda:validate(sample,eligible[:2]+eligible[:1]))
    reject("omission",lambda:validate(sample,eligible[1:]))
    for name,index,change in [
        ("lead",0,dict(lead="22")), ("target",0,dict(target_utc="2024-01-01T21:00:00Z")),
        ("late",0,dict(as_of_utc="2023-12-31T23:00:01Z")),
        ("too_early",0,dict(as_of_utc="2023-12-31T19:00:00Z")),
        ("non_utc",0,dict(as_of_utc="2023-12-31T23:00:00")),
        ("missing_value",0,dict(prediction="nan")),("infinite",0,dict(prediction="+inf")),
        ("fallback",2,dict(prediction="0")),("new_column",0,dict(observed="123")),
    ]:
        patched = deepcopy(eligible)
        patched[index].update(change)
        reject(name,lambda:validate(sample,patched))
    reject("late_training_label",lambda:check_row(
        {**train[0],"label_release":"2023-12-05T00:00:00Z"},2024,21,True))
    reject("test_truth",lambda:check_row({**test[0],"observed":"1"},2024,21,False))
    reject("late_input",lambda:check_row({**test[0],"latest_release":"2023-12-31T23:00:01Z"},
                                        2024,21,False))
    reject("test_wrong_lead",lambda:check_row(test[0],2024,45,False))
    for older in (False,True):
        r = test[0]
        base = project(r,"base",older)
        plus = project(r,"plus",older)
        must(set(plus)-set(base)=={"step"} and "step" not in base and
             not any(q.startswith("other") for q in plus) and (("old1" in base)==older),"Blind arms")
    # Positive boundary at 23:00:00. Move the source timestamp just one second.
    origin,target = date(2024,2,1),date(2024,2,2)
    stamp = "2024-02-01T23:00:00Z"
    fixture = {origin:dict(name="fixture",release=stamp,obs=103,curve={target:108})}
    good,_ = construct(fixture,target,21)
    fixture[origin]["release"]="2024-02-01T23:00:01Z"
    unavailable,_ = construct(fixture,target,21)
    must(good["step"]==5 and good["pair"]==1 and unavailable["pair"]==0 and unavailable["x"]==100,
         "Clock boundary")
    t = list(read(menu/"menu.csv"))
    must(len(t)==4107 and len(train)==273, "Grid")
    out.mkdir(exist_ok=False,parents=True)
    forged = out/"tampered.csv"
    write(forged,[{**test[0],"step":"1000000"},*test[1:]])
    reject("view_digest",lambda:verify(forged,load(key/"fold.json")["test_sha"]))
    verify(original/"seal.json",SEAL)
    wrong = out/"tampered.json"
    save(wrong,{**load(original/"seal.json"),"rows":3011})
    reject("prediction_receipt",lambda:verify(wrong,SEAL))
    for label in ("joint_hi", "point_lo"):
        u = np.arange(10000,dtype=float)
        t1 = dict(family="a",unit="day",width="28",contrast="b",size="1",included="1",estimate="4999.5",
                  sd=str(u.std(ddof=1)),point_lo=str(np.quantile(u,.025)),
                  point_hi=str(np.quantile(u,.975)))
        z = np.quantile(np.abs(u-4999.5),.95)
        t1.update(critical=str(z/u.std(ddof=1)),joint_lo=str(4999.5-z),joint_hi=str(4999.5+z))
        args = ({"b":4999.5},{"b":u},"a",28,"day","fixture")
        verify_bands(Reviewer(),[t1],*args)
        reject("corrupt_"+label,lambda:verify_bands(Reviewer(),[{**t1,label:"0"}],*args))
    must(len(failed)==19,"Cases")
    save(out/"checks.json",dict(rejected=failed,ordering=True,cutoff_inclusive=True,
                                program=sha(Path(__file__))))
    print("Rejected",len(failed),"mutations. Keyed order and deadline boundary accepted.")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for s in ("menu","views","original","out"):
        p.add_argument(s,type=Path)
    a=p.parse_args()
    run(a.menu,a.views,a.original,a.out)
