"""Check a fresh historical intake against the frozen numerical records, without fitting."""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from archive_id import match
from audit_sources import main as audit
from prepare import build
from table_versions import recorded, recover, verify
from wxio import CREDIT, HERE, check, dump, load_bundle, sha


def probe(folder):
    raw = (folder / "pre/sidc_202609.csv").read_bytes()
    snapshot = verify(raw, (folder / "sidc/2003-01-01.txt").read_bytes())
    rec, _ = recorded()
    frozen = {r.split(",")[0].encode() for r in rec["restore"]}
    rows = raw.splitlines()
    unlisted = next(i for i, r in enumerate(rows) if i and r.split(b",")[0] not in frozen)
    changed = rows[:]
    changed[unlisted] = changed[unlisted].rsplit(b",", 1)[0] + b",-99999.0"
    tests = [
        [b"unexpected"] + rows[1:],
        rows + rows[1:2],
        rows[:unlisted] + rows[unlisted + 1 :],
        changed,
    ]
    for invalid in tests:
        try:
            recover(b"\n".join(invalid))
        except ValueError:
            continue
        raise ValueError("missed archive drift")
    snapshot["rejections"] = len(tests)
    return snapshot


def corroborate(folder, root, download):
    """Optional second copies for the four marked US dates."""
    files = json.loads((HERE / "extra_checks.json").read_bytes())["payloads"]
    if download:
        from retrieve import fetch

        root.mkdir(exist_ok=True, parents=True)
        for k, s in files.items():
            if not k.endswith(".txt") or (root / k).exists():
                continue
            b = fetch(s["url"], 500000)
            check(sha(b) == s["sha256"], "additional NCEI copy changed")
            with (root / k).open("xb") as f:
                f.write(b)
    out = {}
    for day in ("20240227", "20250207", "20260704", "20260822"):
        name = day + "RSGA.txt"
        full = (root / name).read_bytes()
        check(sha(full) == files[name]["sha256"], name)
        txt = full.decode("latin1").split("IV.  Penticton 10.7 cm Flux")[1]
        line = txt.split("Predicted", 1)[1].splitlines()[0]
        tail = re.search(r"(?:\d+|NA)\s*/\s*(?:\d+|NA)\s*/\s*(?:\d+|NA)\s*$", line)
        check(tail is not None, "three fields")
        vector = "".join(tail[0].split())
        forecast = ""
        if day != "20240227":
            name = day + "daypre.txt"
            dest, meta = (
                (root, files[name])
                if day == "20260704"
                else (
                    folder / "iem",
                    json.loads((HERE / "archives.json").read_bytes())["iem/" + name],
                )
            )
            raw = (dest / name).read_bytes()
            check(sha(raw) == meta["sha256"], name)
            forecast = "/".join(
                raw.decode("latin1").split(":10cm_flux:")[1].strip().splitlines()[0].split()
            )
        out[day] = [vector, forecast]
    check(
        out
        == {
            "20240227": ["170/175/170", ""],
            "20250207": ["185/182/180", "185/182/18"],
            "20260704": ["NA/NA/NA", "0/0/0"],
            "20260822": ["120/115/110", "120/115/11"],
        },
        "literal values",
    )
    return out


def main():
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--corroborate", type=Path, help="separate folder with optional extra NCEI copies"
    )
    parser.add_argument(
        "--download-extras",
        action="store_true",
        help="allow five dated NOAA downloads under --corroborate",
    )
    args = parser.parse_args()
    if args.download_extras and not args.corroborate:
        parser.error("set --corroborate")
    records = build(args.raw, args.out)
    check(records == json.loads((HERE / "inputs.json").read_bytes()), "source identity")
    for root in [args.out, HERE]:
        load_bundle(root / "inputs.zip", records)
    result = dict(
        credit=CREDIT, sources=match(args.raw), audit=audit(args.raw), table=probe(args.raw)
    )
    if args.corroborate:
        result["extra_us"] = corroborate(args.raw, args.corroborate, args.download_extras)
    dump(args.out / "verification.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
