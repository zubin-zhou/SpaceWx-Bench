"""Wind counterfactuals at issue time. Uses only locked observations and eligible training targets."""
import argparse
import csv
import sys
from pathlib import Path
from itertools import product
from types import SimpleNamespace

import numpy as np
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parent))
from issue import (inputs, sha, get, save, rows, checked, need, PFX, HERE, parse, HOUR)

MAG = list(range(24)) + list(range(72, 96))
PLASMA = list(range(24, 72))
CHANNELS = {"mag": MAG, "b": MAG[:24], "plasma": PLASMA, "all": list(range(96))}
BITS = tuple("".join(x) for x in product("01", repeat=3))


def locked_arrays(main, kit, cache, full):
    sys.path.insert(0, str(main/"experiments/revision"))
    import generate as gen
    need(Path(gen.__file__).resolve() == (main/"experiments/revision/generate.py").resolve(),
         "Use the original forecast generator")
    args = SimpleNamespace(cache=cache, kit=kit)
    seal = get(checked(full, PFX+"seal.json", inputs()["full"]))
    fitinfo = {(q["fold"],q["lead"]):q for q in seal["folds"] if q["task"]=="Wind"}
    result = {}
    with gen.kit(args) as bundle:
        get_x, truth = gen.pipeline(args, bundle, "Wind")
        spec = gen.json.loads(bundle.read("folds.json"))["c1_wind_b72"]
        t = gen.core.schedule(gen.TASK["Wind"])
        year = gen.replay.year_of(t)
        for fold in gen.TASKS[gen.TASK["Wind"]]:
            eligible = t[year==int(fold)]
            train = gen.replay.clocks(spec[fold]["target_valid_fit_origins_utc"])
            cut = gen.replay.clocks([spec[fold]["fit_cutoff_utc"]])[0]
            need((np.diff(train)>0).all() and gen.utc(cut)==f"{int(fold)-1}-12-05T00:00:00Z"
                 and cut < eligible.min(), "Fold clock")
            z = get_x(eligible)
            hist = get_x(train)
            need(z.shape==(len(eligible),96) and np.isfinite(hist).all(), "Wind features")
            for h in (24,48,72):
                card = fitinfo[fold,h]
                keep = train+(h+2)*gen.HOUR < cut
                labels = truth(train[keep]+h*gen.HOUR)
                good = np.isfinite(labels)
                fit = train[keep][good]
                x,y = hist[keep][good],labels[good]
                need(gen.utc(fit[-1]+(h+2)*gen.HOUR)==card["last_ready"] and
                     gen.utc(cut)==card["cutoff"] and len(fit)==card["n"], "Late labels")
                for k,array in (("train_issue",fit),("x",x),("y",y),("history",z)):
                    need(gen.h(array)==card[k], f"Locked Wind array mismatch {fold} {h} {k}")
                result[fold,h] = (x,y,z,list(map(gen.utc,eligible)))
    need(len(result)==len(fitinfo)==12, "Wind fit roster")
    return result, gen


def learn(gen, x, y, cols):
    scale = gen.StandardScaler()
    train = scale.fit_transform(np.asfortranarray(x[:,cols]))
    model = gen.Ridge(alpha=1.0).fit(train,y)
    # Independent direct linear solve on the same standardized training matrix.
    c = train-train.mean(axis=0)
    beta = np.linalg.solve(c.T @ c + np.eye(len(cols)), c.T @ (y-y.mean()))
    need(np.allclose(beta, model.coef_, rtol=0, atol=2e-11), "Independent solution")
    def predict(raw):
        zr = raw[:,cols]
        a = scale.transform(np.asfortranarray(np.where(np.isnan(zr),scale.mean_,zr)))
        p = model.predict(a)
        need(np.max(np.abs(p-(y.mean()+(a-train.mean(axis=0))@beta)))<2e-10, "Linear prediction check")
        return p
    return predict


def fmt(n):
    need(np.isfinite(n), "Invalid prediction")
    # Common numerical precision for the new contrasts on different BLAS builds.
    return format(n,".9f")


def refit(main, full, registered, kit, cache, out):
    need(sha(HERE/"progress.json")=="01f10ebdbe1c8a5bd58dac34d415fb5fbb3ffb37cc9f46ecd3cae2bde215b0d0",
         "Changed follow-up record")
    for k,v in get(HERE/"progress.json")["phase1_digest"].items():
        if k.startswith("src/"):
            need(sha(HERE/k[4:])==v, "Changed first-pass code or plan")
    arrays,gen = locked_arrays(main, kit, cache, full)
    src = checked(registered, "predictions.csv", inputs()["private"])
    archive = {(r["issue_utc"],int(r["lead"])):r for r in rows(src) if r["task"]=="Wind"}
    models, store, ledger = {},{},[]
    for (year,h),(x,y,z,times) in arrays.items():
        maps = {k:learn(gen,x,y,c) for k,c in CHANNELS.items()}
        models[year,h] = maps["all"]
        pred = {k:fn(z) for k,fn in maps.items()}
        for i,t in enumerate(times):
            r = archive[t,h]
            u = r["target_utc"]
            need(r["fold"]==year and parse(t)+h*HOUR==parse(u), "Lead or fold")
            v = z[i]
            ok = np.isfinite(v)
            check = dict(flex=pred["all"][i],constant=y.mean(),base=v[0] if ok[0] else y.mean())
            check["current"] = pred["b"][i] if ok[:24].all() else check["base"]
            if ok.all():
                check["strict"] = check["flex"]
            need((r["strict"]!="")==ok.all() and int(r["gaps"])==(~ok).sum(), "Eligibility mismatch")
            need(all(abs(float(r[k])-val)<2e-10 for k,val in check.items()), "Prior regressions or backups changed")
            item = dict(issue=t, target=u, lead=h, fold=year, complete=int(ok.all()),
                        mag_ready=int(ok[MAG].all()), b_ready=int(ok[:24].all()),
                        plasma_ready=int(ok[PLASMA].all()), persistence=fmt(check["base"]),
                        current=fmt(check["current"]), mean=fmt(check["constant"]))
            item.update({k:fmt(a[i]) for k,a in pred.items()})
            need((u,h) not in store, "Duplicate Wind decision")
            store[u,h] = (v, item)
            ledger.append(item)
    pairs = []
    for (u,h),(fresh,later) in sorted(store.items()):
        if h!=24 or not later["complete"] or (u,72) not in store:
            continue
        old,earlier = store[u,72]
        if not earlier["complete"]:
            continue
        need(parse(earlier["issue"])+48*HOUR==parse(later["issue"]), "Pair order")
        row = dict(target=u, earlier=earlier["issue"], issue=later["issue"],
                   same_fold=int(earlier["fold"]==later["fold"]))
        for m,p,l in BITS:
            vec = old.copy()
            if m=="1":
                vec[MAG] = fresh[MAG]
            if p=="1":
                vec[PLASMA] = fresh[PLASMA]
            fn = models[(later["fold"],24) if l=="1" else (earlier["fold"],72)]
            row["f"+m+p+l] = fmt(fn(vec[None,:])[0])
        need(abs(float(row["f000"])-float(earlier["all"]))<2e-9 and
             abs(float(row["f111"])-float(later["all"]))<2e-9, "Hybrid endpoints")
        pairs.append(row)
    need(len(archive)==len(ledger)==2076, "Issued Wind roster")
    out.mkdir(parents=True)
    report = dict(fits=len(models), regressions=4*len(models), cache_files=219,
                  core=sha(kit), source=sha(HERE/"wind.py"), registered=sha(src))
    for name,seq in (("nested",ledger),("hybrid",pairs)):
        file = out/(name+".csv")
        with file.open("x",encoding="utf8",newline="") as io:
            w = csv.DictWriter(io,list(seq[0]),lineterminator="\n")
            w.writeheader()
            w.writerows(seq)
        report[name] = dict(rows=len(seq), sha256=sha(file))
    save(out/"wind.json",report)
    print(report)


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for item in ("main","full","registered","kit","cache","out"):
        ap.add_argument(item,type=Path)
    with threadpool_limits(limits=1):
        refit(**vars(ap.parse_args()))
