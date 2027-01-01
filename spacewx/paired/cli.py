"""Reproduce the paper or submit one forecast for each possible surviving state."""

import sys, csv, argparse, json, hashlib
from pathlib import Path
from ..core import task_key
from ..core import write, check, number, sha
from .models import pack, issue
from .engine import Panel, bounds, negative, encode, runs


def save(f, obj):
    with f.open("xb") as stream:
        stream.write(encode(obj) + b"\n")


def options(task, data):
    rows = []
    form = []
    for date, t, h, ids, states, p in data[2]:
        for j, state in enumerate(states):
            v = ("full", "no_prior")[j] if task == "D6" else ids[j]
            k = dict(issue_utc=date, target_utc=t, lead=str(h), version=v)
            rows.append(dict(**k, **state))
            form.append(dict(**k, prediction=p["midpoint" if task == "D6" else "half"][j]))
    return rows, form


def submit(task, data, f):
    form = options(task, data)[1]
    with f.open(encoding="utf-8-sig", newline="") as stream:
        parse = csv.DictReader(stream, strict=True)
        check(parse.fieldnames == list(form[0]), "Keep template header")
        rows = list(parse)
    check(len(form) == len(rows), "Wrong number of forecasts")
    vec = []
    for item, r in zip(form, rows):
        value = r.pop("prediction")
        item.pop("prediction")
        check(item == r and value is not None, "Keep template keys in order")
        vec.append(number(task, float(value)))
    seq = iter(vec)
    for *_, states, models in data[2]:
        models["custom"] = [next(seq) for state in states] + [
            100.0 if task == "D6" else models["cal"][-1]
        ]


def result(d, a, b, k, l, out):
    p, _ = d.problem(a, b)
    low, x = bounds(p, [k], [l])[k, l]
    high, y = bounds(negative(p), [k], [l])[k, l]
    r = dict(
        first=a,
        second=b,
        cap=k,
        segments=l,
        nominal=p.gain / d.den,
        minimum=low / d.den,
        maximum=-high / d.den,
        denominator=d.den,
    )
    for side, mask, value in [("min", x, low), ("max", y, -high)]:
        r[side + "_runs"] = runs(mask)
        r[side + "_units"] = value
        r[side + "_removed"] = [d.names[i] for i in mask]
        trace = d.replay(a, b, mask, value, True)
        name = f"{a}-{b}-{l}-{side}.csv"
        write(out / name, trace)
        r[side + "_trace"] = name
        r[side + "_sha256"] = sha(out / name)
    return r


def reproduce(d, out):
    contrasts = [
        ("joint", "native", 2),
        ("joint", "cal", 2),
        ("joint", "matched", 1),
        ("joint", "matched", 2),
        ("joint", "matched", "free"),
        ("joint", "tuned", 2),
        ("joint", "tuned", "free"),
        ("joint", "boost", 2),
        ("joint", "boost", "free"),
    ]
    records = [result(d, a, b, 33, l, out) for a, b, l in contrasts]
    for i, e in enumerate([2.18176267, 1.42383365, 1.47272946]):
        check(abs(records[i]["nominal"] - e) < 1.0e-7, "Nominal regression")
    for i, e in enumerate(
        [0.59687828, -0.23158591, -1.13101868, 0.19745326, -0.32960842, 0.16770060, -0.23371572], 2
    ):
        check(abs(records[i]["minimum"] - e) < 1.0e-7, "Witness regression")
    p = d.problem("joint", "matched")[0]
    free = bounds(p, list(range(34)), ["free"])
    check(next(k for k in range(34) if free[k, "free"][0] <= 0) == 10, "First loss regression")
    return records


def compare(
    out,
    task="KP",
    year="2025",
    clock="header",
    first=None,
    second=None,
    cap=None,
    segments=2,
    submission=None,
    paper=False,
):
    solar = task == "D6"
    data = issue(task, year, clock)
    a = first or ("trend" if solar else "joint")
    b = second or ("midpoint" if solar else "tuned")
    if submission:
        check(not first, "Do not combine --submission and --first")
        submit(task, data, Path(submission))
        a = "custom"
    names = data[2][0][-1]
    check(a != b and a in names and b in names, "Use distinct models from " + ", ".join(names))
    k = len(data[0]) // 20 if cap is None else cap
    check(
        0 <= k <= 100 and segments in (1, 2, 3, 4, "free"),
        "Use 0 to 100 losses and 1 to 4 runs or free",
    )
    if paper:
        check(
            (task, year, clock, k, submission) == ("KP", "2025", "header", 33, None), "Paper preset"
        )
    out = Path(out)
    out.mkdir(parents=True)
    d = Panel(task, data, seal=out / "forecasts.json")
    report = dict(
        task=task,
        period="N24" if solar else year,
        clock="triples" if solar else clock,
        training="fixed rules"
        if solar
        else "covered 2023-24 for joint, matched, boost and tuned. Full calibration on all training rows",
        terminal="100 sfu, lost history suppressed"
        if solar
        else "full calibration except native itself stays raw",
        unit="sfu MAE" if solar else "1000 x Brier",
        sign="loss(second) - loss(first)",
        weight="equal mean across leads",
        counts=d.counts,
        reports=len(d.names),
        sha256=d.pin,
    )
    records = reproduce(d, out) if paper else [result(d, a, b, k, segments, out)]
    report["records"] = records
    if paper:
        report["joint_matched_first_free_nonpositive"] = 10
    save(out / "report.json", report)
    fields = [
        "first",
        "second",
        "cap",
        "segments",
        "nominal",
        "minimum",
        "maximum",
        "min_runs",
        "max_runs",
    ]
    write(out / "summary.csv", [{k: r[k] for k in fields} for r in records])
    return report


def replay(folder):
    folder = Path(folder)
    report = json.loads((folder / "report.json").read_bytes())
    f = folder / "forecasts.json"
    check(sha(f) == report["sha256"], "Forecast hash changed")
    d = Panel(report["task"], json.loads(f.read_bytes()))
    for r in report["records"]:
        p, _ = d.problem(r["first"], r["second"])
        check(r["nominal"] == p.gain / d.den and r["denominator"] == d.den, "Nominal changed")
        for side, sign in [("min", 1), ("max", -1)]:
            names = r[side + "_removed"]
            check(all(k in d.index for k in names), "Unknown loss")
            mask = tuple(d.index[k] for k in names)
            l = r["segments"]
            k = r["cap"]
            check(
                len(mask) <= k
                and runs(mask) == r[side + "_runs"]
                and (l == "free" or runs(mask) <= l),
                "Loss budget",
            )
            u = r[side + "_units"]
            check(u == p.value(mask) and u / d.den == r[side + "imum"], "Score changed")
            check(
                bounds(p if sign == 1 else negative(p), [k], [l])[k, l][0] == sign * u,
                "Not an endpoint",
            )
            trace = d.replay(r["first"], r["second"], mask, u, True)
            path = folder / r[side + "_trace"]
            check(sha(path) == r[side + "_sha256"], "Trace changed")
            with path.open(encoding="utf8", newline="") as stream:
                check(
                    list(csv.DictReader(stream))
                    == [{k: str(v) for k, v in row.items()} for row in trace],
                    "Trace mismatch",
                )
    return len(report["records"])


def main():
    p = argparse.ArgumentParser(description="Compare released forecasts on a common outage list")
    c = p.add_subparsers(dest="cmd", required=True)
    c.add_parser("replay").add_argument("folder", type=Path)
    for name in ("paper", "compare", "options"):
        parser = c.add_parser(name)
        parser.add_argument("--out", required=True, type=Path)
        if name == "paper":
            continue
        parser.add_argument("task", type=task_key, choices=["D6", "KP"])
        parser.add_argument("--year", choices=["2025", "2026"])
        parser.add_argument("--clock", choices=["header", "modified", "wmo"])
        if name == "compare":
            parser.add_argument("--cap", type=int)
            parser.add_argument("--segments", choices=["1", "2", "3", "4", "free"], default="2")
            parser.add_argument(
                "--first",
                help="KP: joint tuned boost half cal matched native. D6: trend midpoint persistence bulletin",
            )
            parser.add_argument("--second")
            parser.add_argument("--submission", type=Path)
    a = p.parse_args()
    if a.cmd == "replay":
        print("Recomputed both endpoints for", replay(a.folder), "comparisons")
        return
    if a.cmd == "paper":
        compare(a.out, paper=True)
    else:
        if a.task == "D6" and (a.year or a.clock):
            p.error("Year and clock apply to KP only")
        year = a.year or "2025"
        clock = a.clock or "header"
        if a.cmd == "options":
            data = issue(a.task, year, clock)
            features, form = options(a.task, data)
            a.out.mkdir(parents=True)
            if a.task == "KP":
                write(a.out / "train.csv", pack(clock)["train"])
            write(a.out / "features.csv", features)
            write(a.out / "template.csv", form)
            print(
                "Replace only prediction in template.csv. Fixed no-report states are scored automatically."
            )
            return
        compare(
            a.out,
            a.task,
            year,
            clock,
            a.first,
            a.second,
            a.cap,
            "free" if a.segments == "free" else int(a.segments),
            a.submission,
        )
    print((a.out / "summary.csv").read_text())
    print("Positive favors first. Inspect report.json and min/max traces in", a.out)
