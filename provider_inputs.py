"""Restore provider-only inputs in a private copy of the V15 kits."""
import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile
import zlib

ROOT = Path(__file__).resolve().parent
TRANSFER = ROOT / "experiments/generalization/transfer"
RECORDS = ROOT / "experiments/records"
GUIDE = ".provider"
NAMES = {"B01-base.csv", "B13-base.csv", "INDO.csv", "NDFD.csv"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(ok, label):
    if not ok:
        raise ValueError(f"Edition mismatch: {label}")


def rebuild(data, changes):
    """Preserve untouched compressed streams, ordering and ZIP metadata."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        dst.comment = src.comment
        entries = src.infolist()
        for i, old in enumerate(entries):
            info = copy.copy(old)
            if old.filename in changes:
                info.filename, content, level = changes[old.filename]
                dst.writestr(info, content, compresslevel=level)
            else:
                end = entries[i+1].header_offset if i+1 < len(entries) else src.start_dir
                info.header_offset = out.tell()
                out.write(data[old.header_offset:end])
                dst.filelist.append(info)
                dst.NameToInfo[info.filename] = info
                dst.start_dir = out.tell()
    return out.getvalue()


def restore(data, plan, inputs, memo):
    key = sha(data)
    if key in memo:
        return memo[key]
    node = plan[key]
    changes = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name, level in node["members"].items():
            if name in node.get("pins", {}):
                original = name
                content = z.read(name)
                for a, b in reversed(node["pins"][name]):
                    content = content.replace(b.encode(), a.encode())
            elif name.endswith(GUIDE):
                original = name[:-len(GUIDE)]
                content = inputs[original]
            else:
                original = name
                content = restore(z.read(name), plan, inputs, memo)
            changes[name] = original, content, level
    result = rebuild(data, changes)
    check(sha(result) == node["original"], node["name"])
    memo[key] = result
    return result


def belgian(cache, kit, download):
    sys.path.insert(0, str(TRANSFER))
    import prepare
    import forecast
    import table_versions
    from wxio import table, data_rows

    with zipfile.ZipFile(kit) as z:
        proof = z.read("transfer/table-proof.zip")
        part = z.read("transfer/inputs.zip")
    # Use the original bounded TAP repair and witness in a private directory.
    table_versions.ROOT = cache
    spec = (TRANSFER / "archives.json").read_bytes()
    (cache / "archives.json").write_bytes(spec)
    (cache / "table-proof.zip").write_bytes(proof)
    if download:
        import requests
        import sidc_fetch
        res = requests.get(json.loads(spec)["pre/sidc_202609.csv"]["url"], timeout=90)
        res.raise_for_status()
        (cache / "tap").write_bytes(res.content)
        sidc_fetch.download(cache / "sidc")
    restored, count = table_versions.recover((cache / "tap").read_bytes())
    (cache / "pre").mkdir(exist_ok=True)
    (cache / "pre/sidc_202609.csv").write_bytes(restored)
    print("TAP vintage corrections:", count, flush=True)
    be = prepare.belgium(cache)
    with zipfile.ZipFile(io.BytesIO(part)) as z:
        other = z.read("events.csv.provider").split(b"\n", 3)[3]
    events = sorted(data_rows(other) + be, key=lambda r: (
        r["group"], r["day"], r["stamp"], r["second"], r["key"]))
    raw = table(events)
    check(sha(raw) == json.loads((TRANSFER / "inputs.json").read_bytes())["events.csv"], "events")
    parts = {"events.csv": raw}
    groups = forecast.by_origin(data_rows(raw))
    for panel in ("B01", "B13"):
        ledger, _ = forecast.pool(groups, panel, "base")
        parts[panel + "-base.csv"] = table(forecast.schedule(panel, "base", ledger))
    return parts


def electricity(cache, download):
    sys.path.insert(0, str(RECORDS))
    import normalize
    import get_bmrs

    out = {}
    for kind, days in (("NDFD", 90), ("INDO", 27)):
        if download:
            get_bmrs.fetch(cache, kind, days)
        out[kind + ".csv"] = normalize.normalize(cache, kind, True)
    return out


def main():
    import shutil
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path, help="private provider cache outside this repository")
    parser.add_argument("output", type=Path, help="new private replay directory")
    parser.add_argument("--download", action="store_true", help="contact ROB and Elexon")
    args = parser.parse_args()
    cache, dest = args.cache.resolve(), args.output.resolve()
    if dest.exists() or any(p.is_relative_to(ROOT) for p in (dest, cache)):
        parser.error("Use an external cache and a new external output directory")
    cache.mkdir(exist_ok=True, parents=True)
    manifest = "experiments/support/SHA256SUMS"
    spec = json.loads((ROOT / "provider-plan.json").read_bytes())
    parts = belgian(cache, ROOT / "kits/studies/SpaceWx-Bench-Transfer.zip", args.download)
    parts.update(electricity(cache / "bmrs", args.download))
    expected = json.loads((RECORDS / "inputs.json").read_bytes())
    for name in NAMES:
        check(sha(parts[name]) == expected[name], name)
    print("Verified five reconstructed tables.", flush=True)
    memo = {}
    listing = []
    for row in (ROOT / manifest).read_text(encoding="utf8").splitlines():
        digest, name = row.split("  ", 1)
        if name in spec["added"]:
            continue
        src, target = (ROOT / name).resolve(), (dest / name).resolve()
        check(src.is_relative_to(ROOT) and target.is_relative_to(dest), name)
        target.parent.mkdir(exist_ok=True, parents=True)
        data = src.read_bytes()
        check(sha(data) == digest, name)
        if name in spec["files"]:
            data = restore(data, spec["plan"], parts, memo)
        for start, stop, text in spec["undo"].get(name, []):
            data = data[:start] + text.encode() + data[stop:]
        target.write_bytes(data)
        listing.append(sha(data) + "  " + name + "\n")
    lock = "".join(listing).encode()
    check(sha(lock) == spec["lock"], "complete private file manifest")
    (dest / manifest).write_bytes(lock)
    print("Restored and verified the frozen research checkout:", dest)


if __name__ == "__main__":
    main()
