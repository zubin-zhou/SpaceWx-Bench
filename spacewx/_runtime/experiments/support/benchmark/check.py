"""Verify manuscript numbers, roster templates and external submission behavior."""
import argparse, json, tempfile
from pathlib import Path
from benchmark import ROOT, TASKS, FIELDS, read, write, score, digest, save, verify

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def compare(run):
    full = json.loads((run/"main.json").read_bytes())
    indexed = {(a["task"],a["method"]):a for a in full}
    require(len(indexed)==len(full)==26,"Expected 26 unique rows")
    expected = json.loads((ROOT/"expected_table.json").read_bytes())
    require(len(expected)==len(set((e["task"],e["id"]) for e in expected))==16,"Manuscript coverage")
    errors=[]
    for e in expected:
        a = indexed[e["task"],e["id"]]
        require(a["eligible"]==e["eligible"] and a["matched"]==e["scored"],e)
        measured = [a["rmse"],a["matched_reference"],a["delta"]]+a["ci95"]
        registered = [e["rmse"],e["reference"],e["delta"]]+e["ci95"]
        for x,y in zip(measured,registered):
            require(abs(x-y) < 1e-8, (e,x,y))
            errors.append(abs(x-y))
    report = dict(paper_rows=len(expected),numeric_checks=len(errors),max_error=max(errors),
                  all_rows=len(full),table_sha256=digest(run/"main.csv"),tasks={})
    with tempfile.TemporaryDirectory() as tmp:
        for task,model in zip(TASKS,("ridge160_real","lag_gru","last","last")):
            f=run/"examples"/task/(model+".csv")
            values=[tuple(r[k] for k in FIELDS) for r in read(f)]
            roster=read(ROOT/"origins"/(task+".csv"))
            require([v[:2] for v in values]==[(r["issue_utc"],r["target_utc"]) for r in roster],task)
            expected=indexed[task,model]
            def attempt(tag,rows,partial):
                target=Path(tmp)/(task+"_"+tag+".csv")
                write(target,FIELDS,rows)
                return score(run,task,target,partial)
            actual=attempt("shuffle",values[::-1],False)
            require(all(v==expected[k] for k,v in actual.items()),"Order dependence")
            i,t,p=values[0]
            failures={"duplicate":[values[0]]*2,"wrong_lead":[(i,i,p)],"nonfinite":[(i,t,"NaN")],
                      "unregistered":[("1900"+i[4:],"1900"+t[4:],p)],"empty":[],
                      "wrong_zone":[(i[:-1],t,p)],"not_full":values[1:]}
            if task.startswith("c5"):
                missing={r["issue"].replace("+00:00","Z") for r in read(run/"c5/base/daily_pairs.csv")
                         if task=="c5-"+r["mission"] and not r["truth"]}
                failures["drop_unscorable"]=[v for v in values if v[0] not in missing]
                failures["only_unscorable"]=[v for v in values if v[0] in missing]
                single=failures["drop_unscorable"][:1]
            else:
                single=values[:1]
            for name,case in failures.items():
                try:
                    attempt(name,case,name not in ("not_full","drop_unscorable"))
                except ValueError:
                    continue
                raise ValueError("Unexpected acceptance: "+name)
            one=attempt("one",single,True)
            require(one["matched"]==1 and one["ci95"] is None and one["groups"]==1,one)
            report["tasks"][task]=dict(eligible=actual["eligible"],matched=actual["matched"],
                                       order_invariant=True,one_group_no_interval=True,
                                       rejected=list(failures))
    report["passed"]=True
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",type=Path,required=True)
    a=p.parse_args()
    verify()
    checks=compare(a.run)
    save(a.run/"checks.json",checks)
    print("Verified",checks["paper_rows"],"manuscript rows and four submission protocols")
