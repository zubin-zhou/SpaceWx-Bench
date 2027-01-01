"""Replay both endpoints without optimization. Optionally check the published reference files."""

from pathlib import Path
import csv, sys, json, itertools
from tasks import load, need, sha, HERE
from guarantees import check


def verify(path, task=None):
    meta = json.loads((path / "witnesses.json").read_bytes()) if task else None
    inputs = []
    if meta:
        need(meta["task"] == task and meta["protocol"] in ("shared-1", "joint-5", "matched-5"), "task")
        inputs = [
            path / (n + ".csv") for n in ["entry", "other"][: len(meta["inputs"])]
        ]
        need([sha(x) for x in inputs] == meta["inputs"], "predictions")
    with (path / "pairs.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    count = 0
    for k in [task] if task else load:
        joint = meta and meta["protocol"] == "joint-5"
        need(not joint or k == "KP", "invalid protocol")
        matched = meta and meta["protocol"] == "matched-5"
        need(not matched or k == "D5", "invalid T2 protocol")
        kwargs = {"matched": True} if matched else {"joint": True} if joint else {}
        for t in load[k](inputs, **kwargs):
            group = [r for r in rows if (r["task"], r["period"]) == (k, t.period)]
            if meta:
                need(len(group) == 1, "one pair")
                w = meta["periods"][t.period]
                need((w["a"], w["b"]) == (group[0]["a"], group[0]["b"]), "direction")
            else:
                expected = {frozenset(x) for x in itertools.combinations(t.names, 2)}
                need(
                    len(group) == len(expected)
                    and {frozenset([r["a"], r["b"]]) for r in group} == expected,
                    "roster",
                )
            for r in group:
                need(
                    r["calendar"] == t.calendar
                    and int(r["cap"]) == t.cap
                    and int(r["den"]) == t.den,
                    "calendar",
                )
                for tag in ["full", "low", "high"]:
                    ids = list(map(int, r[tag + "_ids"].split()))
                    check(t, ids)
                    if tag == "full":
                        need(not ids, "intact list")
                    if meta and tag != "full":
                        from interface import details

                        need(w[tag] == details(t, ids, [r["a"], r["b"]]), "witness")
                    d = t.direct(ids)
                    for s in "ab":
                        v, f, _ = d[r[s]]
                        need(
                            int(r[tag + "_" + s]) == v
                            and r[tag + "_false_" + s] == ("" if f is None else str(f)),
                            "scores",
                        )
                    need(
                        d[r["a"]][0] - d[r["b"]][0]
                        == int(r["intact" if tag == "full" else tag]),
                        "gap",
                    )
                count += 1
    need(len(rows) == count, "unexpected rows")
    print("Direct replay passed:", count, "pairs,", 2 * count, "endpoints")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        verify(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None)
    else:
        verify(HERE / "tables")
