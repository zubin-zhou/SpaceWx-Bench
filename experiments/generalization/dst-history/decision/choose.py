"""Lock validation choices before evaluating the later quarters."""
import json
import numpy as np

from prepare import (BENCH, archive, cli, digest, manifest, now, periods,
                     predictions, quarterly, records, require, save, stamp, table)

SELECTORS = ("common", "service", "own")
EPS = 1.e-9


def decide(a, b, fallback, y):
    """A is the strict tree. B is the Ridge. Only validation rows enter."""
    active = np.isfinite(a)
    count = int(active.sum())
    require(len(a) == len(b) == len(fallback) == len(y) == 2696, "Wrong validation size")
    require(np.isfinite([b, fallback, y]).all() and not np.isinf(a).any(), "Incomplete Dst")
    err_a = (a-y)**2
    err_b = (b-y)**2
    substitute = np.where(active, err_a, (fallback-y)**2)
    # Using B itself as backup must preserve rankings whenever a comparison exists.
    control = np.where(active, err_a, err_b)
    check = float(control.mean() - err_b.mean())
    direct = float(err_a[active].mean()-err_b[active].mean()) if count else 0.
    require(abs(check - direct * count / len(y)) < 1.e-8, "Ridge fallback identity")
    unavailable = count == 0
    result = dict(common_n=count, no_common=int(unavailable))
    for rule, x, z in [("common", err_a[active], err_b[active]),
                       ("service", substitute, err_b), ("own", err_a[active], err_b)]:
        valid = len(x) > 0
        result[rule+"_t_mse"] = float(x.mean()) if valid else None
        result[rule+"_r_mse"] = float(z.mean()) if len(z) else None
        contrast = float(x.mean()-z.mean()) if valid else None
        result[rule+"_tie"] = int(valid and abs(contrast) <= EPS)
        result[rule] = "T" if valid and contrast < -EPS else "R"
    result["control_delta"] = check
    result["control_choice"] = "T" if check < -EPS else "R"
    if result["common"] != result["control_choice"]:
        require(min(abs(check), abs(direct)) <= EPS, "Control decision changed")
    return result


def panel_inputs(era, args):
    seal = json.loads((args.out / "forecast-seal.json").read_bytes())
    require(seal["calendars"] == digest(args.out / "calendars.json"), "Calendar seal")
    cal = json.loads((args.out / "calendars.json").read_bytes())
    name = era + "-calendar.csv"
    require(cal["files"][name] == digest(args.out / name), "Calendar changed")
    file = (args.out if era == "early" else args.reference) / (era + "-models.csv")
    require(seal["forecasts"][era] == digest(file), "Forecast seal")
    rows = predictions(era, args)
    t = periods(era)
    require(len(t) == len(rows) and all(r["issue_utc"] == stamp(i)
            and r["target_utc"] == stamp(i+24) for i, r in zip(t, rows)), "Key mismatch")
    first, values = archive(era, args)
    require(all((r["strict"] == "") == (int(r["missing_cells"]) > 0) for r in rows), "Mask drift")
    a = np.array([float(r["strict"] or "nan") for r in rows])
    b = np.array([float(r["ridge"]) for r in rows])
    return t, a, b, first, values[:, 0]


def validation(t, a, b, first, values, q):
    past = np.flatnonzero((t >= q-365*24) & (t < q-28*24))
    require(len(past) == 2696 and t[past[-1]]+26 < q-27*24, "Validation embargo")
    # The selector never receives future targets, issues or predictions.
    times = t[past]-first
    require(times.min() >= 2 and times.max()+24 < len(values), "Invalid validation read")
    return decide(a[past], b[past], values[times-2], values[times+24])


def choose(args):
    manifest()
    choices = []
    for era in BENCH:
        t, a, b, first, values = panel_inputs(era, args)
        for year, quarter, q, end in quarterly(era):
            available = values[:q-first-27*24]
            head = np.searchsorted(t, q)
            d = validation(t[:head], a[:head], b[:head], first, available, q)
            choices.append(dict(era=era, year=year, quarter=quarter,
                         valid_first=stamp(q-365*24), valid_last=stamp(q-28*24-3),
                         test_first=stamp(q), test_last=stamp(end-3), validation_n=2696, **d))
    table(args.out / "choices.csv", choices)
    save(args.out / "choice-seal.json", dict(forecasts=digest(args.out / "forecast-seal.json"),
         choices=digest(args.out / "choices.csv"), n=len(choices), created_utc=now()))
    print("Frozen", len(choices), "validation decisions per rule before scoring.")


if __name__ == "__main__":
    choose(cli(__doc__))
