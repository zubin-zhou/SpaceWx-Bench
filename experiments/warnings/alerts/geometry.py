"""Reconstruct orbit-level summaries from decision keys and JPL coordinates."""

import sys
import csv
import json
import hashlib
import statistics
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

data = Path(sys.argv[1])


def rows(f):
    with f.open() as fp:
        return list(csv.DictReader(fp))


def verify(archive, private, full):
    root = full / "companions/horizons-vectors"
    seals = json.loads((archive / "experiments/fractions/inputs.json").read_bytes())
    assert (
        hashlib.sha256((private / "evaluation.csv").read_bytes()).hexdigest()
        == seals["private"]["evaluation.csv"]
    )
    maps = json.loads(
        (full / "companions/updates/forecasts/registered/seal.json").read_bytes()
    )
    index = {
        (f["task"], f["fold"]): f["fit"]
        for f in maps["folds"]
        if f["lead"] == 72 and f["task"] in ("psp", "solo")
    }
    keys = {
        (r["task"], r["target_utc"], r["lead"]): r
        for r in rows(private / "evaluation.csv")
        if r["task"] in ("solo", "psp")
    }
    ans = defaultdict(lambda: [0, 0, 0, 0, 0.0])
    for loc in ["solo", "psp"]:
        raw = json.loads((root / (loc + "_orbits.json")).read_bytes())["result"]
        vector = {}
        for r in csv.reader(raw.splitlines()[1:-1]):
            stamp = datetime.strptime(
                r[1].strip(), "A.D. %Y-%b-%d %H:%M:%S.%f"
            ) - timedelta(seconds=69.184)
            vector[stamp.strftime("%Y-%m-%dT%H:%M:%SZ")] = int(
                sum(float(x) ** 2 for x in r[2:5]) >= (149597870.7 / 2) ** 2
            )
        for (task, target, lead), a in keys.items():
            if task != loc or lead != "24":
                continue
            b = keys.get((loc, target, "72"))
            cell = ans[a["group"], vector[target]]
            cell[0] += 1
            cell[1] += bool(a["truth"])
            if not b or not a["flex"] or not b["flex"]:
                continue
            cell[2] += 1
            if a["truth"]:
                assert a["truth"] == b["truth"]
                cell[3] += 1
                m = index[loc, b["fold"]]

                def residual(r):
                    return (
                        m["intercept"]
                        - float(a["truth"])
                        + m["slopes"][0]
                        * (float(r["last"]) - m["mean"][0])
                        / m["scale"][0]
                    )

                cell[4] += residual(b) ** 2 - residual(a) ** 2
    for r in rows(data):
        *n, s = ans.pop((r["orbit"], int(r["outer"])))
        assert (
            n == list(map(int, list(r.values())[2:6]))
            and abs(s - float(r["sum_gain"])) < 1e-5
        )
    assert not ans
    print("Two independent geometry, forecast and label joins agree.")


if len(sys.argv) > 2:
    verify(*map(Path, sys.argv[2:]))
for name, n, hit, both, gain in [
    ("psp", 818, 349, 193, 1203),
    ("solo", 522, 419, 349, 2725),
]:
    pairs = {}
    for r in rows(data):
        if r["orbit"].startswith(name):
            pairs.setdefault(r["orbit"], {})[int(r["outer"])] = [
                int(r[k]) for k in ("scheduled", "verified", "paired", "scored")
            ] + [float(r["sum_gain"])]

    def mean(z):
        return statistics.mean(z)

    assert [
        sum(a[j] for g in pairs.values() for a in g.values()) for j in (0, 1, 3)
    ] == [n, hit, both]
    assert (
        round(
            mean(
                sum(a[4] for a in d.values()) / sum(a[3] for a in d.values())
                for d in pairs.values()
            )
        )
        == gain
    )
    for k in (0, 1):
        e = [d[k] for d in pairs.values() if d[k][3]]
        print(
            name,
            k,
            len(e),
            sum(a[3] for a in e),
            sum(a[4] > 0 for a in e),
            round(mean(a[4] / a[3] for a in e), 3),
        )
    diff = [
        a[4] / a[3] - b[4] / b[3]
        for a, b in [(d[0], d[1]) for d in pairs.values()]
        if min(a[3], b[3]) > 0
    ]
    delete = [mean(diff[:i] + diff[i + 1 :]) for i in range(len(diff))]
    print(
        "inside minus outside",
        len(diff),
        sum(x > 0 for x in diff),
        round(mean(diff), 3),
        round(min(delete), 3),
        round(max(delete), 3),
    )
