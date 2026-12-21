"""Compare two entries on one official forecast calendar, or use ridge by default."""
import argparse
import csv
import hashlib
from html import escape
import io
import json
import math
from pathlib import Path
import sys
import tempfile

TASKS = {f"D{i}": unit for i, unit in enumerate(
    ["RMSE (nT)", "RMSE (nT)", "orbit-weighted RMSE (km/s)", "Brier loss",
     "Brier loss", "MAE (sfu)", "Brier loss"], 1)}


def read_calls(path, index, task, bench):
    raw = path.read_bytes()
    data = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    if next(data, None) != bench.FIELDS:
        raise ValueError(f"{path}: use the official calls.csv header")
    values = {}
    for i, row in enumerate(data, 2):
        if len(row) != 5 or index.get(row[0]) != row[:-1] or row[0] in values:
            raise ValueError(f"{path}:{i}: changed, unknown or duplicate call")
        try:
            v = float(row[-1])
        except ValueError:
            raise ValueError(f"{path}:{i}: missing or non-numeric prediction") from None
        if (not math.isfinite(v) or (task in ("D4","D5","D7") and not 0 <= v <= 1)
                or (task == "D6" and v < 0)):
            raise ValueError(f"{path}:{i}: invalid prediction")
        values[row[0]] = v
    if len(values) != len(index):
        raise ValueError(f"{path}: missing {len(index)-len(values)} scheduled calls")
    return [values[k] for k in index], hashlib.sha256(raw).hexdigest()


def score(args, root):
    # Load only the checksum-pinned scorer. No submitted Python model is executed.
    sys.path[:0] = [str(root/"analysis/primary"), str(root/"experiments/controls"), str(root)]
    import numpy as np
    import bench
    from spacewx import core
    import entry_review as er
    t = args.task
    ds = core.load_dataset("KP" if t == "D7" else t, bench.calendar(t, args.calendars))
    index = {bench.ident(p,k): bench.row(p,k) for p,k in bench.schedule(ds,core)}
    a, ah = read_calls(args.entry, index, t, bench)
    splits = er.folds(t, ds)
    expected = [(i,u) for s in splits for i,u in zip(s.test.issue,s.test.target)]
    if expected != [(row[2],row[3]) for row in index.values()]:
        raise ValueError("Calendar alignment failed")
    if args.reference:
        b, bh = read_calls(args.reference, index, t, bench)
    else:
        b, _ = er.reference(t,splits)
        bh = None
    points = [r for r in er.panels(t,ds,splits) if r[-1] != ""]
    ii, panel, date, group, y = map(np.asarray,zip(*points))
    rows = er.paired(t,ii,y.astype(float),date,group,panel,np.array(a),np.array(b))
    return rows, dict(entry_sha256=ah, reference_sha256=bh, scheduled=len(index))


def report(out, rows, ref="Ridge", metadata=None):
    from train import SHA
    clean = []
    for sample in rows:
        r = {k: (v if k == "task" else int(v) if k in ("days","clusters","verified")
                 else float(v) if v not in ("",None) else None) for k,v in sample.items()}
        r["reference"] = r.pop("ridge")  # pinned scorer calls its second input ridge
        r["interval"] = ("favors entry" if r["lo"] > 0 else "favors reference"
                         if r["hi"] < 0 else "includes zero")
        clean.append(r)
    first = clean[0]
    task = first["task"]
    title = f"{task} · {TASKS[task]}"
    record = dict(task=task, metric=TASKS[task], reference=ref, starter_sha256=SHA,
                  draws=20000, alpha=0.05, power=0.8, comparison="reference minus entry",
                  rows=clean, **(metadata or {}))
    def num(x):
        return "unavailable" if x is None else f"{x:.6g}"
    out.mkdir(exist_ok=True, parents=True)
    (out/"resolution.json").write_text(json.dumps(record, indent=2, allow_nan=False)+"\n", encoding="utf8")
    scale = max([abs(r[k]) for r in clean for k in ("lo","hi","gain")] + [1e-14])*1.08
    body = ""
    for r in clean:
        unit = f'{r["days"]} days' if r["days"] else "Orbits"
        body += f"""<tr><th>{unit}</th><td>{r['clusters']}</td>
        <td><div class="bar"><i style="left:{50+50*r['lo']/scale}%;width:{50*(r['hi']-r['lo'])/scale}%"></i>
        <b style="left:{50+50*r['gain']/scale}%"></b></div>
        [{num(r['lo'])}, {num(r['hi'])}]</td><td>{r['interval']}</td>
        <td>{num(r['mde80_gain'])}</td><td>{num(r['mde80_loss'])}</td></tr>"""
    unit = "Whole orbits are resampled within direction." if task == "D3" else (
        "Use 28 days for the primary comparison. The other block lengths check sensitivity to dependence within years.")
    html = f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width">
    <title>{title} | SpaceWx-Bench</title><style>
    body{{font:16px/1.55 system-ui;color:#183654;margin:5vh auto;max-width:1040px;padding:0 16px}}
    header{{color:#007763;font-weight:700}}h1{{margin:.25em 0}}section{{overflow:auto}}
    table{{border-collapse:collapse;width:100%;text-align:left;font-variant-numeric:tabular-nums}}
    td,th{{padding:12px 9px;border-bottom:1px solid #cbd8e4}}thead{{background:#edf4fa}}
    tbody tr:first-child{{background:#e2f6f0}}.bar{{position:relative;height:22px;min-width:225px;
    background:linear-gradient(90deg,transparent 49.7%,#718496 49.7% 50.3%,transparent 50.3%)}}
    i,b{{position:absolute;background:#007763;top:10px;height:3px}}b{{width:10px;height:10px;
    transform:translateX(-50%);border-radius:50%;top:6px}}a{{color:#00695c}}</style>
    <header>SpaceWx-Bench / Forecast comparison</header><h1>{title}</h1>
    <p>{first['verified']:,} verified targets or calls · Entry {num(first['entry'])} · {escape(ref)} {num(first['reference'])}</p>
    <h2>Gain {num(first['gain'])} · 95% interval {first['interval']}</h2>
    <p>Gain is reference loss minus entry loss. The dot shows the gain. Right of the vertical zero line favors the entry.</p>
    <section><table><thead><tr><th>Unit</th><th>Groups</th><th>Paired 95% interval</th><th>Direction</th>
    <th>Detectable gain</th><th>Detectable loss</th></tr></thead><tbody>{body}</tbody></table></section>
    <p>{unit} An interval containing zero leaves the ordering unresolved.</p>
    <p>Detectable shifts estimate 80% power for one two-sided 5% comparison using 20,000 paired draws.
    They depend on this pair and calendar. Use the interval for the observed difference.
    A missing estimate means insufficient variation. Intervals condition on fitted models and do not
    correct for trying many entries. Forecast losses alone cannot establish warning coverage.</p>
    <a href="resolution.json">Full precision and pointwise p values</a></html>"""
    (out/"resolution.html").write_text(html,encoding="utf8")
    print(f"{title} | gain {num(first['gain'])} vs {ref} | paired 95% interval "
          f"[{num(first['lo'])}, {num(first['hi'])}] | detectable gain {num(first['mde80_gain'])}")
    print("Open", (out/"resolution.html").resolve())


def summarize(out, task):
    folder = out/"forecast" if task == "D7" else out/"run"/task
    with (folder/"paired.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    report(out, rows, metadata={"entry_sha256": hashlib.sha256(
        ((out if task == "D7" else folder)/"calls.csv").read_bytes()).hexdigest()})


def main():
    from train import unpack
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task", required=True, choices=TASKS)
    p.add_argument("--entry", required=True, type=Path, help="Scored calls.csv")
    p.add_argument("--reference", type=Path, help="Another calls.csv on the same schedule")
    p.add_argument("--calendars", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new --out directory")
    if args.task in ("D1","D2","D3") and not args.calendars:
        p.error("Provide --calendars full/scalar/calendars")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            unpack(tmp)
            rows, meta = score(args,Path(tmp))
        report(args.out, rows, "Custom reference" if args.reference else "Ridge", meta)
    except (ValueError, OSError, csv.Error) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
