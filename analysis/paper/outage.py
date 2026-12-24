"""Independent finite-memory scan of two strict-ceiling comparisons in 2025."""
from pathlib import Path
import csv
import json

D = Path(__file__).resolve().parent / "data"


def notice(calls, lost, column):
    return max((h for h, records in calls
                if next(row for row in records if row[0] not in lost)[column]), default=0)


def solve(data, columns):
    """Charge each event at its last file. Keep exact counts and four prior flags."""
    import numpy as np
    n = len(data["files"])
    # Local table index: bit zero is the current file, bit one its predecessor.
    due = np.zeros((n,32),dtype=np.int32)
    for _, calls in data["events"]:
        ids = {row[0] for _, records in calls for row in records if row[0] >= 0}
        last = max(ids,default=0)
        if last-min(ids,default=0)>4:
            raise ValueError("Unexpected dependence beyond four previous files")
        for mask in range(32):
            lost = {j for j in ids if mask & (1 << (last-j))}
            a,b = [int(notice(calls,lost,k)>0) for k in columns]
            due[last,mask] += a-b
    # Minimize A-B and B-A simultaneously. The terminal count may use less than the cap.
    inf = 1000000
    best = np.full((2,n//20+1,5,16),inf,dtype=np.int32)
    best[:,0,0,0] = 0
    sign = np.array([1,-1])[:,None,None]
    for j, contribution in enumerate(due):
        nxt = np.full_like(best,inf)
        for mask in range(32):
            missing = mask & 1
            start = int(missing and (j in data["gaps"] or not (mask & 2)))
            prev = best[:,:best.shape[1]-missing,:5-start,mask>>1]
            dest = nxt[:,missing:,start:,mask & 15]
            np.minimum(dest,prev+sign*contribution[mask],out=dest)
        best = nxt
    low,negative_high = best.min(axis=(1,2,3))
    return int(low),-int(negative_high)


def audit():
    data = json.loads((D/"outage.json").read_bytes())
    print("Table 8B | strict joint ceiling | 2025 | at most 33 files in four runs")
    for case in data["cases"]:
        columns = [1+data["names"].index(name) for name in case["pair"]]
        print(" vs ".join(case["pair"]))
        low, high = solve(data,columns)
        if (low,high)!=(case["low"],case["high"]):
            raise ValueError("Unexpected optimum")
        print("  independently solved range",low,high)
        for label, ids in [("intact",[]),("greedy",case["greedy_ids"]),("exact",case["exact_ids"])]:
            lost = set(ids)
            runs = sum(k-1 not in lost or k in data["gaps"] for k in lost)
            if runs>4 or len(lost)>33 or any(i<0 or i>=662 for i in ids):
                raise ValueError("Outage exceeds the budget")
            hours = [[notice(calls,lost,k) for k in columns] for _,calls in data["events"]]
            a,b = [sum(v>0 for v in col) for col in zip(*hours)]
            print(" ",label,":",a,"vs",b,"|",len(lost),"files in",runs,"runs")
            if label=="intact":
                initial=hours
            elif a-b != (case["greedy"] if label=="greedy" else low):
                raise ValueError("Replay and recorded margin disagree")
            if label=="exact":
                print("  files:",", ".join(data["files"][i] for i in ids))
                for (onset,_),old,new in zip(data["events"],initial,hours):
                    if old!=new:
                        print(" ",onset,"hours of notice",old,"->",new)
    with (D.parents[1]/"history/data/method_pairs.csv").open() as stream:
        two = [r for r in csv.DictReader(stream) if r["runs"]=="2"]
    miss = [(r["period"],r["metric"],r["a"],r["b"],side,r["segment_"+side],r[side])
            for r in two for side in ("low","high") if r["segment_"+side]!=r[side]]
    if len(two)!=220 or miss!=[("2026","U","residual","tab","high","162","159")]:
        raise ValueError(miss)
    print("Two runs: 439/440 segment endpoints match. Residual - Tabular, 2026 U48 upper: 162 -> 159.")


if __name__=="__main__":
    audit()
