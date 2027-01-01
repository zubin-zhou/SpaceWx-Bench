"""Common file contract for the shared-outage tasks."""

import csv, json, io, math
from datetime import datetime, timedelta
from pathlib import Path
from tasks import (
    entrant,
    flare,
    BANK,
    panel,
    outcomes,
    issue,
    radio_queries,
    load,
    sha,
    need,
    write,
    save,
)
from spacewx.development import history
from guarantees import solve, check


def splits(task):
    if task == "KP":
        d = outcomes(panel(BANK, entrant.PANELS[0]))
        labels = dict(zip(d.target, d.y))
        return list(entrant.trainrows()), list(entrant.queries()), labels
    if task == "D5":
        d = flare.source()

        def row(r):
            return dict(issue_utc=r.pop("issued"), target_utc=r.pop("target"), **r)

        tr = [
            row(dict(**flare.features(i, t, c, x), y=y)) for i, t, c, x, y in d["train"]
        ]
        count = 0
        for r in tr:
            for i in range(4):
                t = datetime.fromisoformat(r["target_utc"]) - timedelta(
                    minutes=2850 - 720 * i
                )
                if str(t.date()) == "2023-05-27" and r["value_" + str(i)] != "":
                    r["value_" + str(i)] = ""
                    count += 1
        need(count == 6, "D5 development exclusion changed")
        return (
            tr,
            [row(r) for r, _ in flare.queries(d)],
            {k: v["y"] for k, v in d["panels"]["val"].items()},
        )
    tr = []
    val = []
    for r in history():
        target = r["target_utc"]
        if not r["flux"]:
            continue
        if target < "2021":
            dest, freeze = tr, "2021-02-01"
        elif target >= "2021-02-04" and r["issue_utc"] >= "2021-02-01":
            dest, freeze = val, "2023-12-31T23:00:00Z"
        else:
            continue
        if r["label_copy_utc"] >= freeze:
            continue
        need(target < r["label_copy_utc"], "D6 label time")
        dest.append(
            dict(
                **{
                    k: r[k]
                    for k in (
                        "issue_utc",
                        "target_utc",
                        "lead_h",
                        "current",
                        "forecast",
                        "prior",
                    )
                },
                y=r["flux"],
            )
        )
    need((len(tr), len(val)) == (6576, 2082), "D6 development split")
    return tr, list(radio_queries(issue("D6"))), val


def csvbytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def prepare(task, path, verify=False):
    from hashlib import sha256

    tr, q, labels = splits(task)
    val = (
        labels
        if task == "D6"
        else [
            dict(**r, y=labels[r["target_utc"]])
            for r in q
            if r["split"] == "validation"
        ]
    )
    test = [r for r in q if r["split"] == "test"]
    ids = {r["id"] for r in q}
    need(len(q) == len(ids), "query IDs")
    panels = list(load[task]())
    data = dict(train=tr, validation=val, test=test, queries=q)
    manifest = dict(
        protocol="shared-1",
        task=task,
        rows={k: len(v) for k, v in data.items()},
        sha256={},
        calendars={
            t.period: dict(
                sha256=t.calendar,
                cap=t.cap,
                cuts=t.cuts,
                files=t.n,
                step_h=t.rules["step_h"],
                max_runs=2,
            )
            for t in panels
        },
    )
    if not verify:
        path.mkdir(parents=True)
    for t in panels:
        data["files-" + t.period] = [
            dict(index=i, slot=s, file=f, break_before=int(i in t.cuts))
            for i, (s, f) in enumerate(t.rules["files"])
        ]
    for name, rows in data.items():
        p = path / (name + ".csv")
        blob = csvbytes(rows)
        manifest["sha256"][p.name] = sha256(blob).hexdigest()
        if verify:
            need(sha(p) == manifest["sha256"][p.name], "changed " + p.name)
        else:
            p.write_bytes(blob)
    p = path / "manifest.json"
    if verify:
        need(json.loads(p.read_bytes()) == manifest, "wrong task or manifest")
    else:
        save(p, manifest)
    return ids


def validate(task, ids, path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f, strict=True)
        need(next(rows, None) == ["id", "p"], "use CSV header id,p")
        remain = ids.copy()
        for row in rows:
            need(
                len(row) == 2 and row[0] in remain, "unknown, duplicate or malformed ID"
            )
            remain.remove(row[0])
            v = float(row[1])
            need(
                math.isfinite(v) and 0 <= v <= (10000 if task == "D6" else 1),
                "prediction outside accepted range",
            )
        need(not remain, f"missing {len(remain)} predictions")


def example(task, data, path):
    with (data / "queries.csv").open(encoding="utf8", newline="") as f:
        q = list(csv.DictReader(f))

    def predict(r):
        if task == "KP":
            return float(r["native"]), float(r["bulletin_kp"]) / 9
        if task == "D5":
            x = [float(r["value_" + str(i)]) for i in range(4) if r["value_" + str(i)]]
            return x[-1], sum(x) / len(x)
        return (float(r["current"]) + float(r["forecast"])) / 2, float(r["current"])

    path.mkdir(parents=True)
    for j, name in enumerate(["entry", "other"]):
        write(path / (name + ".csv"), [dict(id=r["id"], p=predict(r)[j]) for r in q])


def details(t, ids, names):
    check(t, ids)
    before = t.direct([])
    after = t.direct(ids)
    out = {}
    for n in names:
        score, f, events = after[n]
        full, base, orig = before[n]
        row = dict(full=full / t.den, score=score / t.den)
        if t.task == "D6":
            row.update(changed=sorted(events))
        else:
            row.update(
                full_false=base,
                false=f,
                lost=sorted(orig - events),
                gained=sorted(events - orig),
            )
        out[n] = row
    return dict(
        calendar=t.calendar, indices=ids, missing=[t.files[i] for i in ids], models=out
    )


def report(task, paths, out, reference=None, quiet=False, joint=False, matched=False):
    joint = joint and task == "KP"
    meta = dict(
        protocol="matched-5" if matched else "joint-5" if joint else "shared-1",
        task=task,
        inputs=[sha(x) for x in paths],
        reference=reference,
        periods={},
    )
    rows = []
    brief = []
    events = []
    need(not matched or task == "D5", "matched fits are for T2")
    kwargs = {"matched": True} if matched else {"joint": True} if joint else {}
    for t in load[task](paths, **kwargs):
        defaults = {
            "D5": ("mlp", "latest"),
            "KP": ("residual", "linear"),
            "D6": ("trend", "midpoint"),
        }[task]
        names = (
            list(defaults)
            if not paths
            else ["entry", "other" if len(paths) == 2 else (reference or defaults[1])]
        )
        need(
            len(set(names)) == 2 and all(n in t.names for n in names),
            "invalid reference",
        )
        r = solve(t, names)[0]
        rows.append(r)
        if paths and (joint or matched):
            raw = t.direct([], raw=True)
            key = "leads" if joint else "event_leads"
            left, right = (raw[n][key] for n in names)
            for u in t.units:
                events.append(dict(period=t.period, event=u.label,
                                   entry_h=left.get(u.label, ""),
                                   reference_h=right.get(u.label, "")))
        a, b = r["a"], r["b"]
        rec = dict(
            a=a,
            b=b,
            cap=t.cap,
            cuts=t.cuts,
            step_h=t.rules["step_h"],
            max_runs=2,
            threshold_order=t.names,
            thresholds=t.q,
        )
        for side in ["low", "high"]:
            ids = list(map(int, r[side + "_ids"].split()))
            rec[side] = details(t, ids, [a, b])
        meta["periods"][t.period] = rec
        brief.append(
            dict(
                task=task,
                period=t.period,
                a=a,
                b=b,
                metric={"KP": "hits", "D5": "days", "D6": "negative_MAE_sfu"}[task],
                **{k: r[k] / t.den for k in ["intact", "best", "low", "high"]},
                status="strict"
                if r["low"] > 0
                else "nonnegative"
                if r["low"] == 0 and r["high"]
                else "equal"
                if r["low"] == r["high"] == 0
                else "nonpositive"
                if not r["high"]
                else "both_signs",
            )
        )
    out.mkdir(parents=True)
    for p, n in zip(paths, ["entry", "other"]):
        (out / (n + ".csv")).write_bytes(p.read_bytes())
    save(out / "witnesses.json", meta)
    if events:
        write(out / "events.csv", events)
    write(out / "pairs.csv", rows)
    write(out / "summary.csv", brief)
    if not quiet:
        print((out / "summary.csv").read_text().strip())


def replay(task, path, out):
    from verify import verify

    verify(path, task)
    m = json.loads((path / "witnesses.json").read_bytes())
    need(
        m["task"] == task and m["protocol"] in ("shared-1", "joint-5", "matched-5") and len(m["inputs"]) <= 2,
        "wrong report",
    )
    paths = [path / (k + ".csv") for k in ["entry", "other"][: len(m["inputs"])]]
    need([sha(p) for p in paths] == m["inputs"], "changed prediction")
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder) / "verified"
        report(task, paths, tmp, m["reference"], quiet=True, joint=m["protocol"] == "joint-5", matched=m["protocol"] == "matched-5")
        for name in ["witnesses.json", "pairs.csv", "summary.csv"]:
            need(sha(tmp / name) == sha(path / name), "replay mismatch in " + name)
    out.mkdir(parents=True)
    save(
        out / "verified.json",
        dict(
            task=task,
            report=sha(path / "witnesses.json"),
            verified=True,
            periods=m["periods"],
        ),
    )
