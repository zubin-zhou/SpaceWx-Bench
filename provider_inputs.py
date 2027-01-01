"""Restore provider-only inputs in a private copy of the V15 kits."""

import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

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
                end = (
                    entries[i + 1].header_offset
                    if i + 1 < len(entries)
                    else src.start_dir
                )
                info.header_offset = out.tell()
                out.write(data[old.header_offset : end])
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
                original = name[: -len(GUIDE)]
                content = inputs[Path(original).name]
            else:
                original = name
                content = restore(z.read(name), plan, inputs, memo)
            changes[name] = original, content, level
    result = rebuild(data, changes)
    check(sha(result) == node["original"], node["name"])
    memo[key] = result
    return result


def stage(folder, dest):
    edits = json.loads((ROOT / "experiments/support/studies.json").read_bytes())[
        "edits"
    ]
    dest.mkdir(exist_ok=True)
    for src in folder.iterdir():
        if src.suffix in {".md", ".json", ".py"}:
            data = src.read_bytes()
            for start, end, text in edits.get(
                "experiments/" + folder.name + "/" + src.name, []
            ):
                data = data[:start] + text.encode() + data[end:]
            (dest / src.name).write_bytes(data)


def historical(cache, kit, download):
    import tempfile

    with tempfile.TemporaryDirectory(dir=cache) as temp:
        stage(TRANSFER, Path(temp))
        sys.path.insert(0, temp)
        return build_history(cache, kit, download)


def witness(cache, kit, download):
    """Supply forecast values from provider rows and printed reports only."""
    import re
    from datetime import datetime

    source = cache / "table-proof.zip"
    expected = "c484f1724c92672638caf21b7a82606633467fdd8e18c4c876ca95606acceba7"
    if source.exists():
        check(sha(source.read_bytes()) == expected, "local TAP witness")
        return source.read_bytes()
    with zipfile.ZipFile(kit) as z:
        recipe = z.read("transfer/table-proof.zip.provider")
    with zipfile.ZipFile(io.BytesIO(recipe)) as z:
        rec = json.loads(z.read("record.json"))
    tap = cache / "tap"
    if download:
        import requests
        import sidc_fetch

        if not tap.exists():
            res = requests.get(rec["endpoint"], timeout=90)
            res.raise_for_status()
            tap.write_bytes(res.content)
        sidc_fetch.download(cache / "sidc")
    rows = {
        line.split(",")[0]: line.split(",")
        for line in tap.read_text(encoding="utf8").splitlines()[1:]
    }
    months = {}
    example = rec["example"]
    for day in {key[5:15] for key, _, _ in rec["restore"]}:
        date = datetime.fromisoformat(day)
        month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[
            date.month - 1
        ]
        stamp = f"{date.year} {month} {date.day:02d}".encode()
        for path in (cache / "sidc").glob(day[:4] + "-*.txt"):
            body = path.read_bytes()
            marker = b":Issued: " + stamp + b" "
            if marker not in body:
                continue
            block = body.split(marker, 1)[1].split(b":Issued: ", 1)[0]
            months[day] = [
                int(s)
                for s in re.findall(
                    rb"(?m)^PREDICTIONS FOR .*?10CM FLUX: +(\d+)", block
                )
            ]
            break
    printed = months[example["day"]]
    example["printed"] = [printed[:3], printed[3:]]

    def resolve(entry):
        key, issue_time, digest = entry
        fields = rows[key].copy()
        fields[-2] = issue_time
        for value in [fields[-1]] + [str(float(v)) for v in months.get(key[5:15], [])]:
            fields[-1] = value
            line = ",".join(fields)
            if sha(line.encode()) == digest:
                return line
        raise ValueError("Request the registered TAP export from ROB for " + key)

    rec["restore"] = [resolve(x) for x in rec["restore"]]
    for row in rec["changes"]:
        for k in ("comparison", "printed_original"):
            row[k] = resolve(row[k])
    level = rec.pop("level")
    body = (json.dumps(rec, sort_keys=True, indent=2) + "\n").encode()
    data = rebuild(recipe, {"record.json": ("record.json", body, level)})
    check(sha(data) == expected, "TAP witness reconstructed from source")
    source.write_bytes(data)
    return data


def build_history(cache, kit, download):
    """Reconstruct the separate US and Belgian F10.7 extensions."""
    import shutil
    import tempfile

    import prepare
    import forecast
    import table_versions
    from wxio import table, data_rows

    archive = cache / "historical-inputs.zip"
    proof = witness(cache, kit, download)
    if not archive.exists():
        table_versions.ROOT = cache
        shutil.copyfile(TRANSFER / "archives.json", cache / "archives.json")
        shutil.copyfile(
            ROOT / "kits/studies/SpaceWx-Bench-Action.zip",
            cache / "SpaceWx-Bench-Action.zip",
        )
        if download:
            import retrieve

            path = cache / "pre/sidc_202609.csv"
            if not path.exists():
                path.parent.mkdir(exist_ok=True)
                restored, _ = table_versions.recover((cache / "tap").read_bytes())
                path.write_bytes(restored)
            retrieve.run(cache, restore_tap=True)
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            out = Path(temp) / "build"
            check(
                prepare.build(cache, out)
                == json.loads((TRANSFER / "inputs.json").read_bytes()),
                "cross-archive reconstruction",
            )
            shutil.copyfile(out / "inputs.zip", archive)
    expected = json.loads((TRANSFER / "inputs.json").read_bytes())
    with zipfile.ZipFile(archive) as z:
        parts = {k: z.read(k) for k in ("events.csv", "target.csv")}
    for name, data in parts.items():
        check(sha(data) == expected[name], name)
    groups = forecast.by_origin(data_rows(parts["events.csv"]))
    for panel in ("B01", "B13", "N96", "N15", "N24"):
        ledger, _ = forecast.pool(groups, panel, "base")
        parts[panel + "-base.csv"] = table(forecast.schedule(panel, "base", ledger))
    parts["table-proof.zip"] = proof
    return parts


DECADE = "experiments/generalization/decade/"
TABLES = ["messages.csv"] + [
    "data/" + name + ".csv"
    for name in ("days", "observations", "peaks", "reports", "xra")
]


def bulletin_sources(d, folder):
    """Accept IEM duplicate suffixes only when every original byte digest matches."""
    import re
    import requests
    import warnings
    from collections import Counter

    sys.path.insert(0, str(d.parent / "kp"))
    import build  # noqa: F401  (initialize the original wire parser before wire_fetch)
    import wire_fetch

    folder.mkdir(exist_ok=True)
    inventory = json.loads((d / "messages.json").read_bytes())
    for name, rows in inventory.items():
        target = folder / name
        if target.exists():
            continue
        with requests.Session() as session:
            raw = wire_fetch.get(session, name[:10], name[11:21])
        expected = Counter(map(tuple, rows))
        out = io.BytesIO()
        with (
            zipfile.ZipFile(io.BytesIO(raw)) as src,
            zipfile.ZipFile(out, "w", 8) as dst,
        ):
            check(len(src.infolist()) == len(rows), name)
            for info in src.infolist():
                check(info.file_size <= 50000, info.filename)
                data = src.read(info)
                key = (info.filename, sha(data))
                if not expected[key]:
                    key = (re.sub(r"_\d{3}(?=\.txt$)", "", info.filename), key[1])
                check(expected[key] > 0, "IEM source drift " + info.filename)
                expected[key] -= 1
                with warnings.catch_warnings():
                    warnings.filterwarnings("ignore", message="Duplicate name:")
                    dst.writestr(key[0], data)
        check(not any(expected.values()), name)
        target.write_bytes(out.getvalue())


def earlier(cache, download):
    """Build pre-2023 DAYTDF and verification tables outside the source tree."""
    import shutil
    import subprocess
    import tempfile

    local = cache / "decade"
    local.mkdir(exist_ok=True)
    if not all((local / n).is_file() for n in TABLES):
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            base = Path(temp)
            d = base / "decade"
            stage(ROOT / DECADE, d)
            for folder in ("kp", "generalization/flare", "warnings/dispatch"):
                shutil.copytree(
                    ROOT / "experiments" / folder,
                    base / Path(folder).name,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )

            def run(script, *args):
                subprocess.run([sys.executable, "-B", script, *args], cwd=d, check=True)

            if download:
                bulletin_sources(d, local / "wire")
            run("messages.py", local / "wire", d / "messages.csv")
            if download:
                import requests

                run("fetch_history.py", local / "xrs")
                gfz = "https://datapub.gfz.de/download/10.5880.Kp.0001/Kp_definitive/"
                (local / "kp").mkdir(exist_ok=True)
                lock = json.loads((base / "dispatch/history.json").read_bytes())[
                    "indices"
                ]
                for year in range(2013, 2023):
                    name = f"Kp_def{year}.wdc"
                    path = local / "kp" / name
                    if not path.exists():
                        res = requests.get(gfz + name, timeout=60)
                        res.raise_for_status()
                        check(sha(res.content) == lock[name], name)
                        path.write_bytes(res.content)
            run("outcomes.py", local / "xrs", local / "kp", d / "data")
            for n in TABLES:
                (local / n).parent.mkdir(exist_ok=True)
                shutil.copyfile(d / n, local / n)
    return {Path(n).name: (local / n).read_bytes() for n in TABLES}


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "cache", type=Path, help="private provider cache outside this repository"
    )
    parser.add_argument("output", type=Path, help="new private replay directory")
    parser.add_argument(
        "--download",
        action="store_true",
        help="retrieve selected historical inputs from providers",
    )
    parser.add_argument("--study", choices=("all", "transfer", "decade", "electricity", "records"), default="all")
    args = parser.parse_args()
    cache, dest = args.cache.resolve(), args.output.resolve()
    if dest.exists() or any(p.is_relative_to(ROOT) for p in (dest, cache)):
        parser.error("Use an external cache and a new external output directory")
    cache.mkdir(exist_ok=True, parents=True)
    manifest = "experiments/support/SHA256SUMS"
    from replay import source_path, study_bytes, study_manifest
    spec = json.loads(study_bytes("provider-plan.json"))
    study = args.study
    parts = {}
    if study in ("all", "transfer", "records"):
        parts.update(historical(cache, ROOT / "kits/studies/SpaceWx-Bench-Transfer.zip", args.download))
    if study in ("all", "electricity", "records"):
        parts.update(electricity(cache / "bmrs", args.download))
    expected = json.loads((RECORDS / "inputs.json").read_bytes())
    for name in NAMES | {"N96-base.csv", "N15-base.csv", "N24-base.csv", "target.csv"}:
        if study == "all" or name in parts:
            check(sha(parts[name]) == expected[name], name)
    if study in ("all", "decade"):
        parts.update(earlier(cache, args.download))
    if study == "electricity":
        dest.mkdir(parents=True)
        for name in ("INDO.csv", "NDFD.csv"):
            (dest / name).write_bytes(parts[name])
        print("Verified BMRS tables:", dest)
        return
    selected = {
        "transfer": {"Transfer"},
        "decade": {"Alerts", "Deadlines", "Fractions", "Value"},
        "records": {"Records"},
    }
    wanted = set()
    if study != "all":
        wanted = {name for name in spec["files"]
                  if Path(name).stem.removeprefix("SpaceWx-Bench-") in selected[study]}
        check(len(wanted) == len(selected[study]), study)
        if study == "decade":
            wanted.update(spec["standalone"])
    print(
        "Checked cross-archive tables. Validating each historical file against its digest.",
        flush=True,
    )
    memo = {}
    listing = []
    for row in study_manifest():
        digest, name = row.split("  ", 1)
        if name in spec["added"] or (wanted and name not in wanted):
            continue
        src, target = source_path(name), (dest / name).resolve()
        check(src.is_relative_to(ROOT) and target.is_relative_to(dest), name)
        target.parent.mkdir(exist_ok=True, parents=True)
        data = study_bytes(name)
        check(sha(data) == digest, name)
        if name in spec["standalone"]:
            data = parts[Path(name).name]
            check(sha(data) == spec["standalone"][name], name)
        if name in spec["files"]:
            data = restore(data, spec["plan"], parts, memo)
        for start, stop, text in spec["undo"].get(name, []):
            data = data[:start] + text.encode() + data[stop:]
        target.write_bytes(data)
        listing.append(sha(data) + "  " + name + "\n")
    if wanted:
        check(len(listing) == len(wanted), "missing study files")
        print("Verified selected inputs:", dest)
        return
    lock = "".join(listing).encode()
    check(sha(lock) == spec["lock"], "complete private file manifest")
    (dest / manifest).write_bytes(lock)
    print("Restored and verified the frozen research checkout:", dest)


if __name__ == "__main__":
    main()
