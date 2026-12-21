"""Reproduce the Australian and US comparison using public monthly mail downloads.

Use a private local cache and a fresh output folder. With --download, missing
official ASWFC months are fetched once. Without that flag this is fully offline.
US forecasts and verification fields are provided as numerical projections.
"""

import argparse
from datetime import date
import json
from pathlib import Path
from zipfile import ZipFile
import requests
from threadpoolctl import threadpool_limits
from fetch import HERE, MAIL, need, digest
from history import get, specifications
from route import design, au_read, assemble
from submit import released
from score import run
import check


def mailbox(folder, download, split=None):
    legacy = specifications()["mail"]
    new = json.loads((HERE / "index.json").read_bytes())
    months = {**legacy, **{k: s["sha256"] for k, s in new.items() if k.endswith(".gz")}}
    need(len(months) == 203, "Calendar months")
    rows = {}
    folder.mkdir(exist_ok=True, parents=True)
    if split:
        with ZipFile(split / "later.zip") as z:
            for k in z.namelist():
                if k.endswith(".gz"):
                    need(k in months, "Month outside study")
                    rows[k] = z.read(k)
    with requests.Session() as session:
        session.headers["User-Agent"] = "SpaceWx-Bench/1 historical report reconstruction"
        for k, h in sorted(months.items()):
            f = folder / k
            if k in rows:
                data = rows[k]
            elif f.is_file():
                data = f.read_bytes()
            else:
                need(download, "Missing " + k + ". Check --cache or add --download")
                data = get(session, MAIL + k, 400000)
                need(digest(data) == h, "Public monthly archive changed " + k)
                with f.open("xb") as stream:
                    stream.write(data)
            need(digest(data) == h, "Monthly archive " + k)
            rows[k] = data
    return rows


def reproduce(a):
    lock = design()
    lock["later"] = digest((HERE / "index.json").read_bytes())
    docs = mailbox(a.cache, a.download, a.split)
    au, info = au_read(docs)
    us = {}
    for r in released("noaa.csv"):
        if r["state"] == "ok":
            k = r["source"], date.fromisoformat(r["nominal"])
            need(k not in us, "US issue collision")
            us[k] = (
                check.time(r["issued_utc"]),
                tuple(int(r[f"day{i}"]) for i in (1, 2, 3)),
                check.time(r["copy_utc"]),
            )
    # These rejection counts are metadata of the export, not re-parsed raw US documents.
    frozen = json.loads((HERE / "seal.json").read_bytes())
    info["noaa"] = frozen["sources"]["noaa"]
    a.out.mkdir(parents=True, exist_ok=False)
    first = a.out / "private"
    assemble(au, us, info, lock, first)
    need(
        digest((first / "seal.json").read_bytes()) == digest((HERE / "seal.json").read_bytes()),
        "Routing seal",
    )
    obs = {
        date.fromisoformat(q["target"]): (int(q["daily_ap"]), q["kp_ge5"] == "1")
        for q in released("gfz.csv")
    }
    tables = a.out / "outputs/dispatch"
    run(None, first, tables, projected=obs)
    local, panels = check.revisit(first)
    proof = check.check_scores(tables, panels, local, obs)
    if a.reference:
        from sys import path

        path.insert(0, str(HERE.parents[1] / "reproduce"))
        from updates import compare

        comparisons = {
            k: compare(tables / (k + ".csv"), a.reference / "outputs/dispatch" / (k + ".csv"))
            for k in proof["tables"]
        }
        proof.update(comparison=comparisons)
    (a.out / "report.json").write_bytes(
        (
            json.dumps(
                dict(
                    status="passed",
                    mail_months=len(docs),
                    sources="US and GFZ projections plus ASWFC monthly downloads",
                    **proof,
                ),
                indent=2,
            )
            + "\n"
        ).encode()
    )
    print("Ap reconstruction passed.", sum(proof["tables"].values()), "rows")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True, help="Directory for monthly ASWFC archives")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--download", action="store_true")
    p.add_argument(
        "--split",
        type=Path,
        help="Optional recent cache from fetch.py when using history.py as --cache",
    )
    p.add_argument("--reference", type=Path, help="Root of the matching results companion")
    with threadpool_limits(limits=1):
        reproduce(p.parse_args())
