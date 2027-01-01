"""Assemble the paper tables from the released cells. No fitting or network."""
from pathlib import Path
import csv
import shutil
import sys

BASE = Path(__file__).resolve().parents[1] / "resource"


def rows(name):
    with (BASE / (name+".csv")).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def save(f, data):
    with f.open("x", encoding="utf8", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(data[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(data)


def assemble(out):
    out.mkdir(parents=True)
    reg = rows("registry")
    if len(reg)!=13 or sum(int(x["calls"]) for x in reg)!=67028:
        raise ValueError("Invalid registry")
    save(out / "folds.csv",reg)
    dev = rows("development")
    deep = {(x["panel"],x["model"]):x for x in rows("tests/deep") if x["span_days"] in ("28","0")}
    if len(dev)!=75 or len(deep)!=12:
        raise ValueError("Wrong model tables")
    extra = rows("../atlas/models/scores")
    fits = {(r["task"], r["panel"], r["model"]): r for r in extra}
    if len(fits) != len(extra):
        raise ValueError("Duplicate fit")
    # All three models below see the same target history for these seven panels.
    matched = {}
    for x in rows("model/metrics"):
        if x["subset"] != "all" or x["model"] not in ("matched", "bolt", "chronos2"):
            continue
        key = (x["task"], x["panel"], x["model"])
        if key in matched:
            raise ValueError(f"Repeated history control {key}")
        matched[key] = x
    if len(matched) != 21:
        raise ValueError("Expected three history controls on seven panels")
    panels, cells, full = [], [], []
    for x in dev:
        t,p = x["task"],x["panel"]
        row = dict(x)
        row["patch_mixer"] = row.pop("patch")
        for key in ("patch","channel"):
            match = deep.get((p,key))
            if match and any(match[k]!=x[k] for k in ("task","scheduled","verified","metric")):
                raise ValueError("Inconsistent attention panel")
            row[key+"_attention"] = match["loss"] if match else ""
        for model in ("lightgbm", "gru", "coupled", "delta"):
            fit = fits.get((t, p, model))
            if fit and (any(fit[k] != x[k] for k in ("scheduled", "verified", "metric"))
                        or abs(float(fit["ridge"]) - float(x["ridge"])) > 1e-8):
                raise ValueError(f"Inconsistent {model} calendar on {t} {p}")
            row[model] = fit["loss"] if fit else ""
        row["history_ridge"] = ""
        if row["bolt"] or row["chronos2"]:
            for name in ("matched", "bolt", "chronos2"):
                item = matched[t,p,name]
                if any(item[k] != x[k] for k in ("scheduled","verified","metric")):
                    raise ValueError(f"Unmatched history panel {t} {p}")
                if name == "matched":
                    row["history_ridge"] = item["loss"]
                elif abs(float(row[name]) - float(item["loss"])) > 1e-9:
                    raise ValueError(f"Inconsistent frozen forecast {t} {p}")
        full.append(row)
        if t in ("D4","D5","D7") and p[4:]!={"D4":"/header/2/gfz","D5":"/header/2/edited",
                                           "D7":"/header/24/gfz"}[t]:
            continue
        line = dict(task=t,panel=p)
        for k in ("mean","rule","ridge","boost","lightgbm","mlp","gru",
                  "channel_attention","history_ridge","bolt","chronos2"):
            v = row[k]
            fmt = ".4f" if x["metric"]=="Brier" else ".2f"
            line[k] = format(float(v),fmt) if v else "---"
            if v:
                att = k.endswith("_attention")
                added = k in ("lightgbm", "gru")
                if k == "history_ridge":
                    cells.append(dict(task=t,panel=p,column=k,loss=v,display=line[k],
                        source="model/metrics.csv",field="loss",model="matched",
                        span_days=matched[t,p,"matched"]["span_days"]))
                    continue
                if added:
                    cells.append(dict(task=t,panel=p,column=k,loss=v,display=line[k],
                        source="../atlas/models/scores.csv",field="loss",model=k,
                        span_days=fits[t,p,k]["span_days"]))
                    continue
                cells.append(dict(task=t,panel=p,column=k,loss=v,display=line[k],
                    source="tests/deep.csv" if att else "development.csv",
                    field="loss" if att else k,model=k.split("_")[0] if att else "",
                    span_days=deep[p,k.split("_")[0]]["span_days"] if att else ""))
        panels.append(line)
    if len(panels)!=13 or len(cells)!=105:
        raise ValueError(f"Unexpected table shape {len(panels)}, {len(cells)}")
# Display the matched paper panels.
    save(out / "reference_cells.csv",cells)
    pool={(z["task"],z["panel"],z["column"]):z for z in cells}
    more=rows("../findings/scores")
    fits={(z["task"],z["panel"],z["model"]):z for z in more if z["subset"]=="all"}
    matrix=rows("../findings/matrix")
    if [(r["task"],r["panel"]) for r in matrix]!=[(r["task"],r["panel"]) for r in panels]:
        raise ValueError("Mismatched table calendars")
    columns="rule history DLinear PatchTST TimesFM ridge LightGBM CatBoost iTransformer channel_attention MagNetAdapt boost mlp Direct27 Direct81".split()
    display=[]
    evidence=[]
    for r in matrix:
        t,p=r["task"],r["panel"]
        selected=(columns[:11] if t in ("D1","D2","D3") else
                  "rule history TimesFM ridge LightGBM CatBoost Direct27 Direct81".split() if t=="D6" else
                  "rule ridge boost mlp LightGBM CatBoost".split())
        line=dict(task=t,panel=p,**{m:"" for m in columns})
        for m in selected:
            if not r[m]:
                if m=="MagNetAdapt" and t=="D3":
                    continue
                raise ValueError((t,p,m))
            old=pool.get((t,p,{"LightGBM":"lightgbm","history":"history_ridge"}.get(m,m)))
            if old:
                a=dict(old,column=m)
            else:
                q=fits[t,p,m]
                if r["verified"]!=q["verified"] or r["metric"]!=q["metric"]:
                    raise ValueError((t,p,m))
                a=dict(task=t,panel=p,column=m,loss=q["loss"],source="../findings/scores.csv",
                       field="loss",model=m,span_days=q["span_days"])
            if abs(float(a["loss"])-float(r[m]))>1e-7:
                raise ValueError((t,p,m))
            line[m]=a["display"]=format(float(r[m]),".4f" if r["metric"]=="Brier" else ".2f")
            evidence.append(a)
        display.append(line)
    if len(evidence)!=102:
        raise ValueError(len(evidence))
    save(out / "table3.csv",display)
    save(out / "cells.csv",evidence)
    save(out / "matrix.csv",matrix)

    save(out / "all_panels.csv",full)
    for name in ("summary","attenuation","ci","alerts"):
        shutil.copyfile(BASE / "tests" / (name+".csv"),out / (name+".csv"))
    print("Table 3: 13 rows, 102 numeric cells. See cells.csv for sources.")


if __name__ == "__main__":
    assemble(Path(sys.argv[1]))
