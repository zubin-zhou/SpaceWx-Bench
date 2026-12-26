"""Build a machine-readable description and check the dated split registry."""
from pathlib import Path
import csv,json,sys,hashlib

ROOT=Path(__file__).resolve().parents[2]
WEB="https://github.com/zubin-zhou/SpaceWx-Bench"
RAW="https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/"
VERSION="2026.12.26.1"


def build():
    access=json.loads((ROOT/"docs/access.json").read_bytes())
    res=ROOT/"experiments/resource"
    def rows(name):
        with (res/name).open(encoding="utf8") as f:
            return list(csv.DictReader(f))
    reg=rows("registry.csv")
    folds=rows("manifest.csv")
    schedule=rows("schedule.csv")
    assert sum(int(x["calls"]) for x in reg)==len(schedule)==67028
    assert len(reg)==len(folds)==13 and reg==[x for d in access for x in d["splits"]]
    fields=[]
    for d in access:
        task=d["task"]
        props=[]
        for x in d["splits"]:
            f,=[y for y in folds if (y["task"],y["fold"])==(x["key"],x["fold"])]
            issued=[a for a in schedule if a["task"]==task and a["fold"]==x["fold"]]
            assert min(a["issue_utc"]for a in issued)==x["first_issue"]==f["test_start"]
            assert max(a["target_utc"]for a in issued)==x["last_target"]==f["test_end"]
            assert len(issued)==int(f["test"])==int(x["calls"])
            assert f["train_end"]<f["val_start"] and f["val_end"]<f["test_start"]
            assert (f["train"],f["val"],f["test_targets"])==(x["train"],x["validation"],x["targets"])
            props.append({"@type":"Dataset","name":task+" · "+x["fold"],
                "identifier":task+"/"+x["fold"],"temporalCoverage":x["first_issue"]+"/"+x["last_target"],
                "description":x["input"]+" / "+x["target"]+" / "+x["metric"],
                "additionalProperty":[{"@type":"PropertyValue","name":k,"value":v} for k,v in
                {**{k:f[k] for k in ("train_start","train_end","val_start","val_end")},
                 **{k:int(f[k]) for k in ("train","val","test","test_targets")},
                 "last_issue_utc":max(a["issue_utc"]for a in issued),"test_sha256":x["test_sha256"]}.items()]})
        fields.append({"@type":"Dataset","identifier":task,"name":task+" · "+d["providers"],
            "description":d["access"]+". "+d["terms_summary"]+".",
            "usageInfo":[WEB+"/blob/main/"+f for f in d["terms_files"]],
            "isAccessibleForFree":True if not d["external"] else None,
            "hasPart":props,"additionalProperty":[{"@type":"PropertyValue","name":"reliability",
            "value":d["view"] or "none"}]})
        if d["external"]:
            fields[-1].pop("isAccessibleForFree")
    files=["schedule.csv","registry.csv","manifest.csv","bridge.csv","development.csv"]
    return {"@context":"https://schema.org","@type":"Dataset","name":"SpaceWx-Bench",
        "version":VERSION,"url":WEB,"creator":{"@type":"Organization","name":"SpaceWx-Bench contributors"},
        "description":"Seven chronological space weather tasks. Three evaluations reuse decisions and version dependencies for common-outage replay. The temporal coverage of each fold refers to testing only.",
        "keywords":["space weather","forecast verification","versioned inputs","time series"],
        "usageInfo":WEB+"/blob/main/SOURCES.md","hasPart":fields,
        "distribution":[{"@type":"DataDownload","name":k,"encodingFormat":"text/csv",
          "contentUrl":RAW+"experiments/resource/"+k,
          "contentSize":str((res/k).stat().st_size)+" bytes",
          "identifier":"sha256:"+hashlib.sha256((res/k).read_bytes()).hexdigest()} for k in files]}


if __name__=="__main__":
    data=build()
    if len(sys.argv)==2:
        with Path(sys.argv[1]).open("x",encoding="utf8",newline="\n")as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
            f.write("\n")
    elif json.loads((ROOT/"docs/dataset.jsonld").read_bytes())!=data:
        raise ValueError("Resource metadata differs from this checkout")
    print("Seven tasks, thirteen chronological splits and five file checksums agree.")
