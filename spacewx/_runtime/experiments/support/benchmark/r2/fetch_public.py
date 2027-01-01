"""Resolve frozen R2 source bytes through official public HTTP endpoints only."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile

from manifest_gate import verify_manifest

GFZ_NAME = "Kp_ap_Ap_SN_F107_since_1932.txt"


def inventory(manifest):
    verify_manifest(manifest)
    with ZipFile(manifest) as archive:
        wind = json.loads(archive.read("wind_raw_file_manifest.json"))
        scalar = json.loads(archive.read("c2_scalar_raw_file_manifest.json"))
    entries = [(f"wind/{r['path']}", r) for r in wind
               if re.fullmatch(r"\d{6}_wind_mag_1hour\.asc|wind_merged_hr\d{4}\.txt", r["path"])]
    entries.extend((f"omni/omni2_{r['year']}.dat", r) for r in scalar["OMNI2_and_Kyoto_Dst"])
    entries.append((f"kp_f107/{GFZ_NAME}", scalar["GFZ_Kp_and_F107"]))
    if len(entries) != 237:
        raise ValueError("Unexpected registered source count")
    return entries


def alternatives(name, url):
    host = urlsplit(url).netloc
    mirrors = {"spdf.gsfc.nasa.gov": "cdaweb.gsfc.nasa.gov", "cdaweb.gsfc.nasa.gov": "spdf.gsfc.nasa.gov"}
    urls = [url]
    if host in mirrors:
        urls.append(url.replace(host, mirrors[host], 1))
    if name.startswith("kp_f107/"):
        urls.append(f"https://www-app3.gfz-potsdam.de/kp_index/{GFZ_NAME}")
    return urls


def get(url):
    rec = {"url": url}
    try:
        with urlopen(Request(url, headers={"Accept-Encoding": "identity", "User-Agent": "AlphaSolar-Bench public replay"}),
                     timeout=18) as response:
            raw = response.read(32 * 1024 * 1024 + 1)
            if len(raw) > 32 * 1024 * 1024:
                raise ValueError("Response exceeds declared download limit")
            rec.update(status=response.status, response_url=response.url,
                       last_modified=response.headers.get("Last-Modified"), content_type=response.headers.get("Content-Type"),
                       etag=response.headers.get("ETag"), bytes=len(raw), sha256=sha256(raw).hexdigest())
            return rec, raw
    except HTTPError as ex:
        rec.update(status=ex.code, error=str(ex))
    except (URLError, TimeoutError, OSError, ValueError) as ex:
        rec["error"] = str(ex)
    return rec, None


def resolve(root, entry):
    name, expected = entry
    receipts = []
    for index, url in enumerate(alternatives(name, expected["url"])):
        receipt, raw = get(url)
        receipts.append(receipt)
        if raw is None:
            continue
        if receipt["sha256"] == expected["sha256"]:
            if not (root / "exact" / name).exists():
                (root / "exact" / name).write_bytes(raw)
            break
        (root / "changed" / (name + f".{index}")).write_bytes(raw)
    exact = any(r.get("sha256") == expected["sha256"] for r in receipts)
    state = "exact" if exact else "version_mismatch" if any(r.get("sha256") for r in receipts) else "unreachable"
    return name, {"expected_sha256": expected["sha256"], "status": state, "responses": receipts}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--scope", choices=("full", "public-subset"), default="full")
    args = parser.parse_args()
    entries = inventory(args.manifest)
    if args.scope == "public-subset":
        entries = [(name, source) for name, source in entries
                   if name != "omni/omni2_2026.dat" and not name.startswith("kp_f107/")]
    args.work.mkdir(parents=True)
    for role in ("exact", "changed"):
        for sub in ("wind", "omni", "kp_f107"):
            (args.work / role / sub).mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = dict(pool.map(lambda item: resolve(args.work, item), entries))
    for key in ("exact", "version_mismatch", "unreachable"):
        print(key, sum(row["status"] == key for row in rows.values()))
    (args.work / "public_receipts.json").write_text(json.dumps({
        "completed_utc": datetime.now(timezone.utc).isoformat(), "rows": rows,
        "exact_missing": {name: row for name, row in rows.items() if row["status"] != "exact"},
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
