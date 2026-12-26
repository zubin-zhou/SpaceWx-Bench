"""Offline reader and runner for the pre-test risk fit."""
from pathlib import Path
from zipfile import ZipFile
from functools import lru_cache
import csv
import hashlib
import io
import tempfile

ROOT = Path(__file__).resolve().parents[2]
NAME = "SpaceWx-Bench-Frozen"
SHA = "9cdbc89004e9c0cd592c721a4f6ac1316fea9c461babdaadcd60716981a609c9"


@lru_cache(1)
def contents():
    raw = (ROOT / "kits" / (NAME + ".zip")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Frozen kit checksum mismatch. Use the matching release.")
    return raw


def read_member(name):
    with ZipFile(io.BytesIO(contents())) as z:
        return z.read(NAME + "/" + name)


def rows(name):
    return list(csv.DictReader(io.StringIO(read_member(name).decode("utf-8-sig"))))


def summary():
    scores = {r["model"]: r for r in rows("policy.csv") if r["year"] == "all"}
    limits = {r["model"]: int(r["used"]) for r in rows("limits.csv")}
    events = rows("events.csv")
    print("V12 Frozen | R1 proxy | 127 matched quiet validation targets")
    for m, estimate in (("Bulletin", (29, 1080)), ("History", (30, 897))):
        notices = {r["onset"]: int(r["notice_h"]) for r in events if r["model"] == m}
        h, f = (int(scores[m][k]) for k in ("H", "F"))
        if (limits[m] != 127 or len(notices) != 104 or sum(v >= 12 for v in notices.values()) != h
                or (h, f) != estimate or int(scores[m]["U48"]) != 48*h - f):
            raise ValueError("Frozen event totals disagree for " + m)
        print(f"{m} covers {h}/104 storms with {f:,} false-alarm hours")
    bounds = [r for r in rows("paired.csv") if r["runs"] == "2"]
    for metric, ref in (("H", [-6, 5]), ("U48", [-81, 429])):
        subset = {(r["year"], r["side"]): int(r["endpoint"]) for r in bounds if r["metric"] == metric}
        ends = [sum(subset[y, side] for y in ("2025", "2026")) for side in ("min", "max")]
        if ends != ref:
            raise ValueError("Frozen bounds disagree")
        print("Two runs per window | History minus Bulletin", metric, ends)
    d7 = [r for r in rows("checks/D7_summary.csv") if r["vintage"] == "fixed"
          and r["roster"] == "fixed" and r["span"] == "28"]
    if len(d7) != 1 or (d7[0]["resolved"], d7[0]["total"]) != ("1", "21"):
        raise ValueError("Unexpected D7 pair count")
    print("D7 | initial roster, 28 days | 1/21 pairs resolved")


def reproduce(call, out=None, all_pairs=False):
    with tempfile.TemporaryDirectory() as tmp:
        with ZipFile(io.BytesIO(contents())) as z:
            z.extractall(tmp)
        dest = out.resolve() if out else Path(tmp) / "results"
        args = ["--all-pairs"] if all_pairs else []
        call(Path(tmp) / NAME / "run.py", "--out", dest, *args)
        if out:
            print("Results saved in", dest)




def tradeoff(out):
    """Aggregate matched warning curves from both frozen windows."""
    by = {}
    for r in rows("checks/curves.csv"):
        if (r["family"], r["vintage"]) != ("Ridge", "fixed"):
            continue
        k = (int(r["cap"]), r["arm"], r["year"])
        if k in by:
            raise ValueError("Duplicate cap")
        by[k] = (int(r["H"]), int(r["F"]))
    data = []
    for cap in range(25, 256):
        b, h = [[sum(by[cap, arm, y][i] for y in ("2025", "2026")) for i in (0, 1)]
                for arm in ("B", "R")]
        data.append([cap, *b, *h, h[0]-b[0], h[1]-b[1], 48*(h[0]-b[0])-h[1]+b[1]])
    if data[127-25][:5] != [127, 29, 1080, 30, 897] or sum(r[5] > 0 for r in data) != 138:
        raise ValueError("Unexpected warning curve")
    out.mkdir(parents=True, exist_ok=False)
    fields = ["cap", "Bulletin_H", "Bulletin_F", "History_H", "History_F", "dH", "dF", "dU48"]
    with (out / "curves.csv").open("x", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([fields, *data])
    html = """<!doctype html><meta charset="utf-8"><title>V12 Frozen | R1</title>
<style>body{font:16px system-ui;max-width:950px;margin:3em auto;color:#19364d}
td,th{padding:.35em;text-align:right}th{position:sticky;top:0;background:#19364d;color:white}
tr:nth-child(odd){background:#f0f6fa}#main{background:#fbe4a6}</style>
<h1>R1 proxy replay · Frozen ridge services</h1>
<p>Choose a cap on quiet validation targets. H counts storms warned at least 12 hours before onset.
F counts false-alarm hours. Differences are History minus Bulletin.
Utility uses 48 hours per storm. <a href="#main">Go to the matched cap of 127</a>.</p><table>"""
    html += "<tr>" + "".join("<th>" + f + "</th>" for f in fields) + "</tr>"
    for row in data:
        html += ('<tr id="main">' if row[0] == 127 else "<tr>")
        html += "".join(f"<td>{v}</td>" for v in row) + "</tr>"
    (out / "report.html").write_text(html + "</table>", encoding="utf-8")
    print("V12 Frozen | 231 validation caps. Open", out / "report.html")
