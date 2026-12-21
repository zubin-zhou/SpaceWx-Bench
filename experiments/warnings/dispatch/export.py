"""Project the US reports and GFZ verification fields from the source folders.

This optional source audit is separate from the offline scorer. Australian
bulletin values and email headers never enter the distributable projections.
"""

import argparse
from datetime import date
from pathlib import Path
import json
from zipfile import ZipFile
from route import write, parse_us, ut, design, days
from fetch import HERE, need, digest, START, END, CUTOFF
from history import reports, fingerprint, specifications
from score import observations
from email.utils import parsedate_to_datetime


def export(older, later, dest):
    design()
    spec = specifications()
    index = json.loads((later / "index.json").read_bytes())
    need(index == json.loads((HERE / "index.json").read_bytes()), "Inventory")
    with ZipFile(older / "rsga.zip") as z:
        old = reports(z)
    need(fingerprint(old) == spec["reports"], "Historical documents")
    data = []
    with ZipFile(later / "later.zip") as z:
        for source, a, b in [
            ("early", date(2009, 12, 31), date(2022, 12, 31)),
            ("RSGA", START, END),
            ("daypre", date(2024, 2, 1), END),
        ]:
            for day in days(a, b):
                name = (
                    day.strftime("%Y%m%d") + ("daypre" if source == "daypre" else "RSGA") + ".txt"
                )
                modified = None
                if source == "early":
                    v = old.get(name)
                elif index[name]["status"] == 200:
                    v = z.read(name)
                    need(digest(v) == index[name]["sha256"], "Changed NCEI document")
                    modified = parsedate_to_datetime(index[name]["modified"])
                    need(modified <= CUTOFF, "New document")
                else:
                    v = None
                state, r = parse_us(v, day, source == "daypre") if v else ("absent", None)
                q = r[1] if r else [""] * 3
                data.append(
                    dict(
                        source=source,
                        nominal=str(day),
                        state=state,
                        issued_utc=ut(r[0]) if r else "",
                        copy_utc=ut(modified),
                        day1=q[0],
                        day2=q[1],
                        day3=q[2],
                        sha256=digest(v) if v else "",
                    )
                )
    y = observations(older)
    outcomes = [
        dict(target=str(t), daily_ap=y[t][0], kp_ge5=int(y[t][1]))
        for t in sorted(y)
        if t >= date(2010, 1, 3)
    ]
    dest.mkdir(parents=True, exist_ok=False)
    write(dest / "noaa.csv", data)
    write(dest / "gfz.csv", outcomes)
    print(len(data), len(outcomes), {p.name: digest(p.read_bytes()) for p in dest.iterdir()})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for n in ("older", "later", "dest"):
        p.add_argument(n, type=Path)
    a = p.parse_args()
    export(a.older, a.later, a.dest)
