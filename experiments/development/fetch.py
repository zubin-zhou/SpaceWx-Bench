"""Retrieve fixed D1-D3 provider editions into a new private directory."""
import argparse
import csv
import hashlib
import json
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
from zipfile import ZipFile
from check_inputs import ROOT, report, specs


def acquire(item, *, local_only=False):
    task, folder, spec, meta, reuse, provider_only = item
    name = spec["file"]
    url = spec["provider"]
    if task == "D2":
        url = "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/" + name
    if task == "D3":
        url = meta["url"]
    if Path(name).name != name or urlparse(url).scheme != "https" or urlparse(url).hostname not in {
        "cdaweb.gsfc.nasa.gov", "spdf.gsfc.nasa.gov", "ssd.jpl.nasa.gov"
    }:
        raise ValueError("Unexpected provider or filename")
    row = dict(task=task, file=name, status="", expected=spec["sha256"], observed="",
               full_sha256="", bytes_read=0)
    tables = ROOT / "experiments/support/companions/horizons-vectors"
    preserved = spec["part"] == "JPL table" and not provider_only and (tables/name).is_file()
    cached = reuse and (reuse/name).is_file()
    if preserved or cached:
        raw = ((tables if preserved else reuse)/name).read_bytes()
        row["source"] = "preserved vector" if preserved else "local copy"
    else:
        if local_only:
            raise ValueError("Missing local input: " + name)
        row["source"] = "provider"
        for attempt in range(2):
            try:
                with urllib.request.urlopen(url, timeout=25) as response:
                    raw = response.read(8_000_001)
                    if len(raw) > 8_000_000:
                        raise ValueError("Response too large")
                break
            except (OSError, ValueError) as exc:
                if attempt:
                    return dict(row,status="access error " + type(exc).__name__ + str(getattr(exc,"code","")))
                time.sleep(1)
    digest = hashlib.sha256(raw).hexdigest()
    row.update(full_sha256=digest,bytes_read=len(raw))
    status = "exact"
    if spec["part"] == "JPL table":
        try:
            text = json.loads(raw)["result"]
            if text.count("$$SOE") != 1 or text.count("$$EOE") != 1:
                raise ValueError()
            content = text.split("$$SOE")[1].split("$$EOE")[0]
            digest = hashlib.sha256(content.encode()).hexdigest()
        except (IndexError, KeyError, TypeError, ValueError, AttributeError):
            return dict(row,status="invalid table")
        status = "verified table"
    if name == "wind_merged_hr2026.txt" and len(raw) > spec["bytes"]:
        raw = raw[:spec["bytes"]]
        digest = hashlib.sha256(raw).hexdigest()
        status = "verified prefix"
    row.update(observed=digest)
    if digest != spec["sha256"]:
        return dict(row,status="different bytes")
    with (folder / name).open("xb") as f:
        f.write(raw)
    if task == "D3":
        note = dict(meta,sha256=row["full_sha256"],bytes=len(raw),original_sha256=meta["sha256"],
                    receipt_type="exact" if row["full_sha256"]==meta["sha256"] else "identical_vector_table")
        note.pop("retrieved_utc",None)
        note["source_of_bytes"] = row["source"]
        (folder / spec["receipt"]).write_text(json.dumps(note,indent=2),encoding="utf8")
    return dict(row,status=status)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tasks", nargs="+", choices=["D1","D2","D3"], default=["D1","D2","D3"])
    p.add_argument("--out", type=Path, required=True)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--reuse", type=Path, help="Prior fetch root. Recheck copies and request missing files only.")
    group.add_argument("--provider-only", action="store_true", help="Also request JPL tables over the network")
    a = p.parse_args()
    if a.reuse and not a.reuse.is_dir():
        p.error("The reuse directory is missing")
    if a.out.exists() or len(set(a.tasks)) != len(a.tasks):
        p.error("Use a fresh folder and choose each task once")
    start = time.monotonic()
    a.out.mkdir(parents=True,mode=0o700)
    jobs = []
    for task in a.tasks:
        items = list(specs(task))
        if task == "D3":
            with ZipFile(ROOT / "kits/calendar-input.zip") as z:
                saved = json.loads(z.read("c5/core/results/receipts.json"))["files"]
        folder = a.out / task
        if task == "D1":
            folder = folder / "wind"
        folder.mkdir(parents=True)
        for spec in items:
            meta = saved[spec["receipt"][:-13]] if task=="D3" else None
            reuse = a.reuse / folder.relative_to(a.out) if a.reuse else None
            jobs.append((task,folder,spec,meta,reuse,a.provider_only))
    counts = Counter()
    with ThreadPoolExecutor(max_workers=3) as pool, (a.out / "audit.csv").open("x",newline="") as f:
        for i,row in enumerate(pool.map(acquire,jobs)):
            if not i:
                w = csv.DictWriter(f,fieldnames=list(row),lineterminator="\n")
                w.writeheader()
            counts[row["task"],row["status"]] += 1
            w.writerow(row)
            f.flush()
    matched = True
    for task in a.tasks:
        check = report(task,a.out / task)
        matched &= check["matched"]
        print(task, {k:v for (t,k),v in counts.items() if t==task},check["counts"])
    print("Elapsed seconds",round(time.monotonic()-start,2))
    if not matched:
        print("Incomplete. See audit.csv. Never substitute a changed edition. Offline tasks remain available.")
    return 0 if matched else 2


if __name__ == "__main__":
    raise SystemExit(main())
