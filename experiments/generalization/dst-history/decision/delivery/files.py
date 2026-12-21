"""Provenance and data access for the controlled Dst forecast delivery experiment."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PLAN = "9572f794c09b97967890b70ddb3e8f5afec10e704b320a81cfcb7a8aed5e1554"
sys.path.insert(0,str(HERE.parent))
from choose import BENCH, EPS, now, panel_inputs, quarterly, stamp


def check(ok,why):
    if not ok:
        raise ValueError(why)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data(path):
    return json.loads(path.read_bytes())


def read(path):
    with path.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def write(path,rows):
    with path.open("x",encoding="utf8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save(path,record):
    with path.open("x",encoding="utf8",newline="\n") as f:
        f.write(json.dumps(record,indent=2,allow_nan=False)+"\n")


def cli(doc):
    p = argparse.ArgumentParser(description=doc)
    p.add_argument("--run",type=Path,required=True,help="Verified extended CPU replay")
    p.add_argument("--out",type=Path,help="New output folder, defaults to RUN/delivery")
    p.add_argument("--cache",type=Path,help="Defaults to RUN/inputs")
    p.add_argument("--expected",type=Path,help="Defaults to CACHE/expected")
    a = p.parse_args()
    a.out = a.out or a.run/"delivery"
    a.cache = a.cache or a.run/"inputs"
    a.expected = a.expected or a.cache/"expected"
    check(digest(HERE/"protocol.md")==PLAN, "Changed study design")
    cert = data(a.run/"verification.json")
    check(cert["status"]=="passed" and cert["extended"],"Finish the extended workflow first")
    for key in ("comparison.json","decision/verification.json","decision/forecast-seal.json",
                "decision/choice-seal.json"):
        check(digest(a.run/key)==cert["proofs"][key],"Changed "+key)
    summary = data(a.run/"comparison.json")
    lock = data(ROOT/"reproduce/decision-hashes.json")
    for k,h in lock.items():
        item = summary["files"][k]
        check(item["sha256"]==digest(a.run/k) and item["reference"]==h,"Original results changed")
    return a


def inputs(a,era):
    cfg = SimpleNamespace(run=a.run,out=a.run/"decision",reference=a.expected/"dst-history",
                          recent=a.run/"calendar/dst-grid/source/omni",cache=a.cache/"decision",
                          history=a.cache/"early")
    return panel_inputs(era,cfg)


def designs():
    """Suppression in percent. A zero period means an analytic comparison."""
    for pct in (0,25,50,75):
        yield pct,0,0
        if pct:
            for days in (4,28):
                for phase in range(days):
                    yield pct,days,phase


def retention(t,pct,days,phase):
    if days:
        return (((t//24+phase)%days)>=days*pct//100).astype(float)
    return 1.-pct/100.
