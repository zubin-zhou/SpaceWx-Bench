"""Read-only edition check for D1-D3. No imports outside Python's standard library."""

import argparse
import json
import re
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
CORE = "4d4a0ff1c7d8a08c4a4bbb20f7fdbdffdd2ae160ea62df0e364162d94470b9ba"
PINS = "61cf6ec9a17c5a73aa08f97282dfc9c45d5848e032f8ab6d415cd860efa22ec9"


def verified(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("Unexpected local manifest. Restore the matching release for " + path.name)
    return data


def specs(task):
    if task == "D2":
        omni = json.loads(verified(ROOT / "spacewx/data/pins.json", PINS))["omni"]
        for f, h in sorted(omni.items()):
            yield dict(file=f, sha256=h, part="file", provider="NASA SPDF OMNI2")
        return
    with ZipFile(BytesIO(verified(ROOT / "kits/calendar-input.zip", CORE))) as z:
        if task == "D1":
            with ZipFile(BytesIO(z.read("r2/public_manifest.zip"))) as inner:
                wind = json.loads(inner.read("wind_raw_file_manifest.json"))
            for r in wind:
                if re.fullmatch(r"\d{6}_wind_mag_1hour\.asc|wind_merged_hr\d{4}\.txt", r["path"]):
                    yield dict(
                        file=r["path"],
                        sha256=r["sha256"],
                        bytes=r["bytes"],
                        part="file",
                        provider=r["url"],
                    )
        else:
            vec = json.loads(z.read("c5/core/vector_hashes.json"))
            saved = json.loads(z.read("c5/core/results/receipts.json"))["files"]
            for k, v in sorted(saved.items()):
                yield dict(
                    file=v["file"],
                    receipt=k + "_receipt.json",
                    sha256=vec.get(k, v["sha256"]),
                    part="JPL table" if k in vec else "file",
                    provider="JPL Horizons" if k in vec else v["url"],
                )


def inspect_item(src, r):
    f = src / r["file"]
    item = dict(r)
    if not f.is_file():
        return dict(item, status="missing")
    try:
        data = f.read_bytes()
        item["observed_bytes"] = len(data)
        digest = sha256(data).hexdigest()
        item["observed_file_sha256"] = digest
        if "receipt" in r:
            note = src / r["receipt"]
            if not note.is_file():
                return dict(item, status="missing receipt")
            rec = json.loads(note.read_bytes())
            if (rec["file"], rec["sha256"], rec["bytes"]) != (r["file"], digest, len(data)):
                return dict(item, status="receipt mismatch")
        if r["part"] == "JPL table":
            text = json.loads(data)["result"]
            if text.count("$$SOE") != 1 or text.count("$$EOE") != 1:
                return dict(item, status="invalid JPL section")
            digest = sha256(text.split("$$SOE")[1].split("$$EOE")[0].encode()).hexdigest()
            item["observed_table_sha256"] = digest
        if digest == r["sha256"]:
            return dict(item, status="ok")
        if (
            r["file"] == "wind_merged_hr2026.txt"
            and len(data) > r["bytes"]
            and sha256(data[: r["bytes"]]).hexdigest() == r["sha256"]
        ):
            return dict(item, status="matching prefix only")
        return dict(item, status="different edition")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, OSError) as e:
        return dict(item, status="unreadable data or receipt", error=type(e).__name__)


def report(task, source):
    expected = list(specs(task))
    if len(expected) != {"D1": 219, "D2": 16, "D3": 16}[task]:
        raise ValueError("Unexpected inventory length")
    rows = expected
    errors = []
    if source is not None:
        src = source.resolve()
        if task == "D1":
            if (src / "wind").is_dir():
                src = src / "wind"
            if src.name != "wind":
                errors.append("D1 requires a folder named wind or its immediate parent.")
        if not src.is_dir():
            errors.append("Source folder does not exist.")
        rows = [inspect_item(src, r) for r in expected]
    counts = Counter(r.get("status", "expected") for r in rows)
    return dict(
        task=task,
        source_checked=source is not None,
        counts=dict(counts),
        errors=errors,
        matched=(not errors and counts["ok"] == len(rows)) if source is not None else None,
        items=rows,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=["D1", "D2", "D3"])
    p.add_argument(
        "--source", type=Path, help="Same local folder as prepare. Omit to list editions."
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Print all expected hashes, observed hashes and statuses.",
    )
    a = p.parse_args()
    out = report(a.task, a.source)
    if a.json:
        print(json.dumps(out, indent=2))
    else:
        print(out["task"], len(out["items"]), "items", out["counts"])
        for reason in out["errors"]:
            print(reason)
        for r in out["items"]:
            if r.get("status") != "ok":
                print(
                    r["file"],
                    r.get("status", "expected"),
                    r["part"],
                    r["sha256"],
                    r.get("receipt", ""),
                )
        if out["matched"]:
            print(
                "All input identities match. Next run prepare with this source and a new output folder."
            )
        elif out["matched"] is False:
            print(
                "Keep other editions separate. Recover the indicated versions or pair the correct receipt with each file."
            )
            if out["counts"].get("matching prefix only"):
                print(
                    "Wind has extra rows. In a separate cache retain only the verified prefix length shown by --json."
                )
            print("If unavailable, use the practice data or published summaries. See docs/START.md.")
        else:
            print("Inventory only. Use --source to check local files.")
    return 2 if out["matched"] is False else 0


if __name__ == "__main__":
    raise SystemExit(main())
