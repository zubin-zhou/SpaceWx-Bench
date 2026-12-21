"""Minimal entrant. The standalone process needs just one arm of one split."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path


def predict(folder, destination):
    meta = json.loads((folder/"task.json").read_bytes())
    test = folder/"test.csv"
    if sha256(test.read_bytes()).hexdigest()!=meta["test"]:
        raise ValueError("Input versions disagree")
    destination.parent.mkdir(exist_ok=True, parents=True)
    with test.open(encoding="ascii",newline="") as f,destination.open("x",encoding="ascii",newline="\n") as g:
        writer = csv.writer(g,lineterminator="\n")
        key = ("target_utc","lead","decision_utc")
        writer.writerow((*key,"as_of_utc","prediction"))
        for r in csv.DictReader(f):
            # Use one quarter of the previous forecast anomaly when permitted.
            # The update admits half the new anomaly. No learned parameters.
            x = int(r["x"])
            pred = x
            if r["pair"]=="1":
                old = int(r.get("old1",0))
                if r.get("old1_absent","1")=="1":
                    old = int(r.get("old2",0))
                pred += old/4+int(r.get("step",0))/2
            writer.writerow((*(r[k] for k in key),r["decision_utc"],pred))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("predictions",type=Path)
    args = parser.parse_args()
    predict(args.input,args.predictions)
