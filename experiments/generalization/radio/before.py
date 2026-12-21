"""Compare the shifted deadline and shifted models to their midpoint counterparts."""

from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from panel import (
    np,
    TIME,
    CALENDARS,
    HORIZONS,
    KEY,
    LEARNED,
    count,
    available,
    build,
    scope,
    require,
    sha,
    read,
    archived_labels,
)
from grid import export, save
from opening import PLAN
from fit_opening import EXPECTED
from intervals import Contrasts
from score import errors

SHIFT = "564700015636bbd96ea0487d657f971e148b872056680d97734e174bc1ef6645"
ROUTES = "241468f25739e70e13c990757c051c2a2fa35cb995914042ea228bc77b2437e8"


def panels(opening, shift):
    require(
        sha(opening / "routes.csv") == ROUTES and sha(shift / "seal.json") == SHIFT,
        "Opening identity",
    )
    seal = json.loads((shift / "seal.json").read_bytes())
    require(
        seal["views"] == EXPECTED and sha(shift / "predictions.csv") == seal["predictions"],
        "Opening forecasts",
    )
    labels = {tuple(r[k] for k in KEY): r for r in read(shift / "predictions.csv")}
    slots = defaultdict(list)
    for r in read(opening / "routes.csv"):
        slots[int(r["lead"])].append(r)
    require(len(labels) == 8490 and set(slots) == set(HORIZONS), "Shifted predictions")
    result = {}
    for h, examples in slots.items():
        dates = [r["target_utc"] for r in examples]
        require(dates == [d + "T19:30:00Z" for d in TIME], "Shifted schedule")
        x = np.asarray([float(r["persistence"]) for r in examples])
        raw = {
            name: np.asarray(
                [float(r[name] or np.nan) if r[name + "_doc"] else np.nan for r in examples]
            )
            for name in ("daily", "weekly", "rotation", "report", "long")
        }
        raw["persistence"] = np.array(
            [float(r["persistence"]) if r["obs_doc"] else np.nan for r in examples]
        )
        raw["combined"] = np.where(available(raw["daily"]), raw["daily"], raw["weekly"])
        raw["blend"] = (raw["combined"] + x) / 2
        filled = {k: np.where(available(value), value, x) for k, value in raw.items()}
        model = [
            labels.pop(tuple(r[k] for k in KEY)) if r["target_utc"] >= "2019" else {}
            for r in examples
        ]
        for k in LEARNED:
            filled[k] = raw[k] = np.array([float(r.get(k, np.nan)) for r in model])
            require(np.all(available(filled[k]) == scope(k)), "Missing estimate")
        result[h] = (raw, filled)
    require(not labels, "Unused keys")
    return result


def score(a):
    require(sha(HERE / "window.md") == PLAN, "Plan identity")
    opening = panels(a.opening, a.shift)
    midpoint = build(a.grid, a.fit)
    truth = archived_labels()
    y = np.array([float(truth[d + "T20:00:00Z"]["flux"] or np.nan) for d in TIME])
    data = defaultdict(list)
    for era, scope_days in CALENDARS.items():
        c = Contrasts(era, y)
        for lead in HORIZONS:
            raw, early = opening[lead]
            full = midpoint[lead]
            for k, pred in early.items():
                m = scope_days & scope(k)
                if not np.any(m):
                    continue
                mid = full.values[k]
                old = full.raw.get(k, mid)
                base = raw[k]
                data["scores"].append(
                    dict(
                        era=era,
                        lead=lead,
                        method=k,
                        scheduled=count(m),
                        earlier_direct=count(m & available(base)),
                        midpoint_direct=count(m & available(old)),
                        changed=count(m & (abs(pred - mid) > 1e-10)),
                        direct_mae=errors(y, base, m)["mae"],
                        direct_rmse=errors(y, base, m)["rmse"],
                        **errors(y, pred, m),
                    )
                )
                c.add("policy", lead, "full", k, "midpoint_" + k, pred, mid, m)
                if k != "persistence":
                    c.add("opening", lead, "full", k, "persistence", pred, early["persistence"], m)
            if np.any(scope_days & scope("tree_both")):
                for model in ("tree", "ridge"):
                    first = model + "_both"
                    for relative in ("obs", "weekly", "daily"):
                        b = model + "_" + relative
                        c.add(
                            "opening_inputs",
                            lead,
                            "full",
                            first,
                            b,
                            early[first],
                            early[b],
                            scope(first),
                        )
        data["contrasts"].extend(c.finish())
    a.out.mkdir(parents=True, exist_ok=False)
    tables = {}
    for k, rows in data.items():
        path = a.out / (k + ".csv")
        export(path, rows)
        tables[k] = dict(rows=len(rows), sha256=sha(path))
    save(a.out / "before.json", dict(fit=SHIFT, plan=PLAN, tables=tables))
    print(sum(map(len, data.values())), sha(a.out / "before.json"))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("opening", "shift", "grid", "fit", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    score(p.parse_args())
