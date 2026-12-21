"""Reconstruct the starter data from the public studies and compare every uncompressed member."""

import sys
import json
import subprocess as sp
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import csv, io, zipfile

if not __debug__:
    raise ValueError("Run without -O")
repository = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repository / "experiments/linked"))
from feeds import install, issue


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


tmp = TemporaryDirectory()
base = Path(tmp.name)
root = base / "inputs"
root.mkdir()
install(repository / "kits/SpaceWx-Bench-Decisions.zip", root / "data")
issue(root / "data", root)
d = base / "api"
d.mkdir(exist_ok=True)
train = base / "train"
if not train.exists():
    sp.run(
        [
            sys.executable,
            "-IBS",
            str(repository / "experiments/learning/snapshots.py"),
            str(train),
        ],
        check=True,
    )
sys.path.insert(0, str(repository / "experiments/learning"))
import offline

truth = offline.read_truth()
sys.path.insert(0, str(base / "inputs/data/horizon"))
import protocol

t, solar = protocol.observations(["target", "N24-base"])
radio = {r["day"]: r["flux"] for r in t}
dest = d / "data"
dest.mkdir(exist_ok=True)
cards = {}


def write(key, sets):
    with zipfile.ZipFile(dest / (key + ".zip"), "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, rows in sets.items():
            fp = io.StringIO()
            fields = list(rows[0])
            w = csv.DictWriter(fp, fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
            info = zipfile.ZipInfo(name + ".csv", (2026, 12, 13, 0, 0, 0))
            info.compress_type = 8
            z.writestr(info, fp.getvalue().encode())
    cards[key] = sha(dest / (key + ".zip"))


for k in ["D4", "D5"]:
    result = {}
    for s in ("train", "test"):
        r = [v for v in csv.DictReader((train / (s + ".csv")).open()) if v["task"] == k]
        result[s] = r
    result["verify"] = [
        dict(target_utc=x, **{s: q[x] for s, q in truth[k].items()})
        for x in sorted(set(i["target_utc"] for i in result["test"]))
    ]
    write(k, result)
rows = []
for r in solar:
    rows.append(
        dict(
            issue_utc=r["deadline"],
            target_utc=r["target"] + "T20:00:00Z",
            lead_h=21 + 24 * (int(r["step"]) - 1),
            report=r["forecast"],
            prior_id=r["history"],
            current=int(r["x"]) / 2 if r["active"] == "1" else "",
            forecast=int(r["raw"]) / 2 if r["active"] == "1" else "",
            prior=r["prior"],
            reserve=r["backup"],
        )
    )
write(
    "D6",
    dict(
        test=rows,
        verify=[
            dict(target_utc=t + "T20:00:00Z", flux=radio[t])
            for t in sorted(set(r["target"] for r in solar))
        ],
    ),
)
reg = repository / "experiments/support/companions/updates/forecasts/registered"
cards["registered"] = sha(reg / "predictions.csv")
cards["seal"] = sha(reg / "seal.json")
for k, v in {"D1": "issue_grid", "D2": "dst_grid", "D3": "issue_grid/d3"}.items():
    cards[k + "_protocol"] = sha(repository / "experiments/support/benchmark" / v / "protocol.md")
with (
    zipfile.ZipFile(repository / "kits/calendar-input.zip") as z,
    zipfile.ZipFile(io.BytesIO(z.read("r2/public_manifest.zip"))) as zz,
):
    omni = json.loads(zz.read("c2_scalar_raw_file_manifest.json"))["OMNI2_and_Kyoto_Dst"]
    cards["omni"] = {
        f"omni2_{r['year']}.dat": r["sha256"] for r in omni if 2010 <= r["year"] <= 2025
    }
(dest / "pins.json").write_text(json.dumps(cards, indent=2) + "\n")
print(cards["D6"], len(cards["omni"]))
d = base / "api/data"


def rows(k):
    with (base / "inputs" / k).open(encoding="utf8") as stream:
        return list(csv.DictReader(stream))


events = {}
training = []
test = []
opts = []
truth = {}
for part in ("data", "data-2026"):
    for r in rows("data/experiments/kp/" + part + "/updates.csv"):
        if r["kp_thirds"]:
            events.setdefault(r["target_utc"], []).append(r)
    for r in rows("data/experiments/kp/" + part + "/observations.csv"):
        truth[r["target_utc"]] = int(int(r["kp_thirds"]) >= 15)
for h in [24, 48]:
    keys = ["issue_utc", "target_utc", "lead", "native", "slot_utc", "printed_utc", "kp_thirds"]
    for s in ["train", "test"]:
        for r in rows(f"views/header/{h}/{s}.csv"):
            item = {k: r[k] for k in keys}
            if s == "train":
                assert r["target_utc"] < "2025-01-01"
                training.append(dict(**item, event=r["kp_ge_5"]))
                continue
            test.append(item)
            allowed = sorted(
                [
                    a
                    for a in events.get(r["target_utc"], [])
                    if a["issued_utc"]
                    and max(a["issued_utc"], a["scheduled_utc"]) <= r["issue_utc"]
                ],
                key=lambda a: a["scheduled_utc"],
                reverse=True,
            )
            assert (allowed[0]["scheduled_utc"] if allowed else "") == item["slot_utc"]
            assert (allowed[0]["issued_utc"] if allowed else "") == item["printed_utc"]
            assert (allowed[0]["kp_thirds"] if allowed else "") == item["kp_thirds"]
            for a in allowed:
                opts.append(
                    dict(
                        issue_utc=r["issue_utc"],
                        target_utc=r["target_utc"],
                        report=a["file"],
                        slot_utc=a["scheduled_utc"],
                        printed_utc=a["issued_utc"],
                        kp_thirds=a["kp_thirds"],
                    )
                )
with zipfile.ZipFile(d / "KP.zip", "w") as z:
    for name, records in [
        ("train", training),
        ("test", test),
        ("options", opts),
        (
            "verify",
            [dict(target_utc=t, gfz=truth[t]) for t in sorted({r["target_utc"] for r in test})],
        ),
    ]:
        fp = io.StringIO()
        w = csv.DictWriter(fp, list(records[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(records)
        info = zipfile.ZipInfo(name + ".csv", (2026, 12, 13, 0, 0, 0))
        info.compress_type = 8
        z.writestr(info, fp.getvalue().encode())
pins = json.loads((d / "pins.json").read_bytes())
pins["KP"] = sha(d / "KP.zip")
(d / "pins.json").write_text(json.dumps(pins, indent=2) + "\n")
print(len(training), len(test), len(opts))

ref = repository / "spacewx/data"
public = json.loads((ref / "pins.json").read_bytes())
assert public.keys() == pins.keys()
for key, value in public.items():
    if key in ("KP", "D4", "D5", "D6"):
        name = key + ".zip"
        assert sha(ref / name) == value
        with zipfile.ZipFile(ref / name) as published, zipfile.ZipFile(d / name) as built:
            assert published.namelist() == built.namelist()
            for path in published.namelist():
                assert published.read(path) == built.read(path), (key, path)
    else:
        assert pins[key] == value, key
print("All offline CSV members, scalar protocol pins and model receipts verified.")
tmp.cleanup()
