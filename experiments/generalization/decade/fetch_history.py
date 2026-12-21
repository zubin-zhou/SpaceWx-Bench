"""Optional retrieval of closed verification records for the extended DAYTDF comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
from pathlib import Path
from messages import HERE, require, digest, DESIGN, SELECTION
from fetch_sources import one, requests, url
from read_bulletins import CUTOFF, utc
from email.utils import parsedate_to_datetime

FIRST = datetime(2013, 1, 1)
END = datetime(2023, 1, 1)
PRED = "3555bb93ddb04d840d466192898eb366a02f4a48c57e010aaea5fc8f465cf1d6"


def names():
    for y in range(FIRST.year, END.year):
        yield f"sci_xrsf-l2-flrpt_geo_y{y}_v1-0-1.csv"
    for d in range(-1, (END - FIRST).days):
        yield (FIRST + timedelta(days=d)).strftime("%Y%m%devents.txt")


def safely(task):
    try:
        name, folder, lock = task
        try:
            value = one(task)
        except ValueError as exc:
            if str(exc) != "Wrong file " + name or not name.endswith(".txt"):
                raise
            # A zero-byte file is retained in the archive. Verify via a separate request.
            with requests.get(url(name), stream=True, timeout=(15, 35)) as r:
                modified = utc(parsedate_to_datetime(r.headers["Last-Modified"]))
                require(
                    modified <= CUTOFF and r.status_code == 200 and r.content == b"",
                    "Check empty file " + name,
                )
            (folder / name).write_bytes(b"")
            value = dict(url=url(name), modified=modified, bytes=0, sha256=digest(folder / name))
            (folder / (name + ".json")).write_bytes((json.dumps(value) + "\n").encode())
        if value.get("bytes") == 0:
            require(
                name.endswith(".txt") and (folder / name).stat().st_size == 0,
                "Unexpected empty file",
            )
            value.update(empty=True)
        if lock:
            require(
                {k: v for k, v in value.items() if k != "url"} == lock, "Source metadata change"
            )
        return value
    except requests.RequestException as exc:
        print("Unretrieved", task[0], str(exc)[:170], flush=True)
        return None


def run(out, inventory):
    require(
        digest(HERE / "design.md") == DESIGN
        and digest(HERE / "curation.md") == SELECTION
        and digest(HERE / "messages.csv") == PRED,
        "Forecast freeze",
    )
    seal = HERE / "sources.json"
    if inventory:
        require(not seal.exists(), "Initial preparation only")
        expected = {}
    else:
        expected = json.loads(seal.read_bytes())
        require(list(expected) == list(names()), "Changed roster")
    out.mkdir(exist_ok=True, parents=True)
    tasks = [(n, out, expected.get(n)) for n in names() if not expected.get(n, {}).get("missing")]
    actual = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, ((n, _, _), v) in enumerate(zip(tasks, pool.map(safely, tasks), strict=True), 1):
            if v is not None:
                actual[n] = {k: x for k, x in v.items() if k != "url"}
            if i <= 10 or i % 200 == 0:
                print(i, n, len(actual), flush=True)
    require(len(actual) == len(tasks), "Incomplete retrieval, rerun with the same cache")
    if inventory:
        with (out / "inventory.json").open("x", encoding="utf8", newline="") as f:
            json.dump(actual, f, indent=1)
            f.write("\n")
    print(
        "Completed",
        len(actual),
        "including missing",
        sum(v.get("missing", False) for v in actual.values()),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--inventory", action="store_true", help="Before publication only")
    a = p.parse_args()
    run(a.out, a.inventory)
