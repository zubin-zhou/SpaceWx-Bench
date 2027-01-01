"""Replay the same missing SWPC editions for R1 and R3 in a checkout."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from .warning import run_warning

DEFAULT = ["202511060030", "202511061230", "202511070030"]


def write(path, rows):
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run_joint(out, *, storm=None, flare=None, missing=None, year=2025):
    """Each model is a trusted adapter file or an existing warning output root."""
    root = Path(__file__).resolve().parents[1]
    if not (root / "experiments/certify/tasks.py").is_file():
        raise ValueError("Run from the GitHub checkout")
    out = Path(out).resolve()
    if out.exists():
        raise ValueError("Choose a fresh output directory")
    if missing is None:
        if str(year) != "2025":
            raise ValueError("Provide missing editions for this year")
        missing = DEFAULT
    if isinstance(missing, str) or not missing or len(set(missing)) != len(missing):
        raise ValueError("Pass a nonempty list of distinct UTC edition stamps")
    args = [str(out), str(year), json.dumps(list(missing))]
    out.mkdir(parents=True)
    for task, source in (("R1", storm), ("R3", flare)):
        if source is None:
            args.append("-")
            continue
        folder = Path(source).resolve()
        if folder.is_file():
            run_warning(task, out / task, model=folder)
            folder = out / task
        report = folder / task / "report"
        pred = report / "entry.csv"
        meta = json.loads((report / "witnesses.json").read_bytes())
        if meta["inputs"] != [hashlib.sha256(pred.read_bytes()).hexdigest()]:
            raise ValueError("Changed prediction file: " + str(pred))
        args.append(str(pred))
    subprocess.run([sys.executable, "-B", "-m", "spacewx.joint", *args], cwd=root,
                   env=dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                            OMP_NUM_THREADS="1"), check=True)
    return out / "joint.csv"


def worker(folder, year, encoded, storm, flare):
    sys.path.insert(0, str(Path("experiments/certify").resolve()))
    from tasks import kp, days
    out = Path(folder)
    stamps = json.loads(encoded)
    services = []
    for make, path, default, key, options in (
        (kp, storm, "linear", "leads", {"joint": True}),
        (days, flare, "latest", "event_leads", {"matched": True}),
    ):
        files = [] if path == "-" else [Path(path)]
        t = next(p for p in make(files, **options) if str(p.period) == year)
        services.append((t, "entry" if files else default, key))
    shared = sorted(set(services[0][0].files) & set(services[1][0].files))
    mapping = {f[:12]: f for f in shared}
    if len(mapping) != len(shared):
        raise ValueError("Ambiguous edition timestamp")
    write(out / "calendar.csv", [dict(utc=k, file=v) for k, v in mapping.items()])
    if any(k not in mapping for k in stamps):
        raise ValueError("Unknown or unshared edition. See calendar.csv")
    manifest = dict(year=year, missing=stamps, services={})
    states = [("intact", []), ("outage", stamps)]
    states += [(s, [k for k in stamps if k != s]) for s in stamps]
    scores, events, outage = [], [], {}
    for scenario, lost in states:
        row = dict(scenario=scenario)
        for task, (t, name, key), path, cost in zip(
                ("storm", "flare"), services, (storm, flare), ("false_hours", "false_days")):
            ids = sorted(t.files.index(mapping[k]) for k in lost)
            if scenario == "outage" and (len(ids) > t.cap or sum(i-1 not in ids or i in t.cuts for i in ids) > 2):
                raise ValueError("Use at most 5% of files in at most two runs per service")
            if scenario == "intact":
                manifest["services"][task] = dict(model=name, calendar=t.calendar,
                    sha256=None if path == "-" else hashlib.sha256(Path(path).read_bytes()).hexdigest())
            data = t.direct(ids, raw=True)[name]
            leads = data[key]
            row[task + "_hits"] = len(leads)
            row[cost] = int(data["false"])
            intact = t.direct([], raw=True)[name][key]
            row[task + "_lost"] = len(set(intact)-set(leads))
            row[task + "_gained"] = len(set(leads)-set(intact))
            if scenario == "outage":
                outage[task] = set(leads)
            if scenario not in ("outage", "intact"):
                row[task + "_recovered"] = len((set(intact) - outage[task]) & set(leads))
            for u in t.units:
                events.append(dict(scenario=scenario, service=task, event=u.label,
                    intact_h=intact.get(u.label, ""), notice_h=leads.get(u.label, "")))
        scores.append(row)
    for r in scores[2:]:
        for task, cost in (("storm", "false_hours"), ("flare", "false_days")):
            def better(x):
                h = task + "_hits"
                return x[h] >= r[h] and x[cost] <= r[cost] and (x[h], x[cost]) != (r[h], r[cost])
            r[task + "_preferred"] = int(not any(better(x) for x in scores[2:]))
        r["shared_choice"] = r["storm_preferred"] * r["flare_preferred"]
    write(out / "joint.csv", [{k: r.get(k, "") for k in scores[-1]} for r in scores])
    write(out / "events.csv", events)
    (out / "scenario.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")


def main(argv):
    p = argparse.ArgumentParser(prog="spacewx joint", description=__doc__)
    p.add_argument("--out", required=True)
    p.add_argument("--year", choices=["2025", "2026"], default="2025")
    p.add_argument("--missing", nargs="+", help="Shared UTC editions YYYYMMDDhhmm")
    for name in ("storm", "flare"):
        p.add_argument("--" + name, help="Trusted adapter.py or warning output directory")
    try:
        print(run_joint(**vars(p.parse_args(argv))))
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    worker(*sys.argv[1:])

