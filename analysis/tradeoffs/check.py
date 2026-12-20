"""Check the published counts from yearly curves and individual storm notices."""
import csv
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parent


def read(name):
    with (root / (name + '.csv')).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def require(ok, field):
    if not ok:
        raise ValueError(field)


events = read("events")
require(len({r["onset"] for r in events}) == len(events) == 104, "storm calendar")
grid = read("grid")
curves = {(r["model"], int(r["year"]), int(r["cap"])): (int(r["H"]), int(r["F"])) for r in grid}
require(len(curves) == len(grid) == 8*2*231, "curve coverage")
caps = range(25, 256)
print("Learner       At validation count 127 (H/F)    Max H up to 1089 false hours")
for name in ("", "LightGBM", "TCN", "Patch"):
    pair = []
    for service in ("B", "R"):
        key = name + service
        for year in (2025, 2026):
            count = sum(int(r[key]) > 0 for r in events if r["onset"].startswith(str(year)))
            require(count == curves[key, year, 127][0], key)
        pair.append([tuple(sum(v) for v in zip(curves[key,2025,k],curves[key,2026,k])) for k in caps])
    b, h = pair
    top = [max(n for n,f in rows if f <= 1089) for rows in pair]
    print(f"{name or 'Ridge':13} {b[102]} -> {h[102]}          {top[0]} -> {top[1]}")
    if not name:
        require(all(h[i][0]>b[i][0] for i in range(62,215)), "ridge range")
        require(sum(h[i][1]<=b[i][1] for i in range(62,215)) == 150, "ridge false hours")
    if name in ("TCN","Patch"):
        require(all(y[1]<x[1] for x,y in zip(b,h)), key)
        require(sum(y[0]<x[0] for x,y in zip(b,h)) == (231 if name=="TCN" else 230), key)

miss = [r for r in events if int(r["length"])<=9 and int(r["B"])==0]
gains = [r for r in miss if int(r["R"])>0]
require(Counter(r["context"] for r in miss)==dict(H=35,C=15,M=14,U=4), "context")
require(Counter(r["context"] for r in gains)==dict(H=9,C=3), "gains")
print("Short storms recovered by solar wind context: H 9/35, C 3/15, mixed or unclear 0/18")
for mode in ("legal","common","last"):
    for model in ("B","R"):
        rows = [r for r in read("leak") if r["mode"]==mode and r["model"]==model]
        calls, hits, false = [sum(int(r[k]) for r in rows) for k in ("calls","H","F")]
        require(calls==9648, "paired calls")
        print(mode, model, hits, false, round(sum(float(r["sse"]) for r in rows)/calls,6))
for group in ("open","common"):
    rows = [r for r in read("discrimination") if r["group"]==group and r["task"]!="D6"]
    print("Without D6", group, sum(int(r["sig"]) for r in rows), sum(int(r["pairs"]) for r in rows))
