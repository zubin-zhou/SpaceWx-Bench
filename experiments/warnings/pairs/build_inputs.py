"""Reassemble the small paired inputs from the public decision study."""

import csv, sys, json, hashlib, zipfile
from pathlib import Path
from tempfile import TemporaryDirectory


def build(root, out):
    sys.path.insert(0, str(root / "experiments/linked"))
    from feeds import install, issue, inventory, eligible, load, rows, ZIP

    out.mkdir(exist_ok=False, parents=True)
    with TemporaryDirectory() as t:
        src = Path(t)
        data = src / "data"
        install(root / "kits/SpaceWx-Bench-Decisions.zip", data)
        issue(data, src)
        archive = inventory(data / "experiments/kp")
        spec = load(data / "reference/forecasts/exceedance/seal.json")
        truth = {
            r["target_utc"]: int(r["kp_thirds"])
            for name in ("data", "data-2026")
            for r in rows(data / "experiments/kp" / name / "observations.csv")
        }
        fields = [
            "issue_utc",
            "target_utc",
            "lead",
            "native",
            "slot_utc",
            "printed_utc",
            "evidence_utc",
            "kp_thirds",
            "kp_ge_5",
        ]
        packs = {}
        for c in ("header", "modified", "wmo"):
            train = []
            cases = []
            targets = set()
            for lead in (24, 48):
                view = src / "views" / c / str(lead)
                for r in rows(view / "train.csv"):
                    assert r["target_utc"] < "2025-01-01"
                    train.append({k: r[k] for k in fields})
                for r in rows(view / "test.csv"):
                    opts = eligible(archive, r)
                    targets.add(r["target_utc"])
                    cases.append([r["issue_utc"], r["target_utc"], lead, float(r["native"]), opts])
            packs[c] = dict(
                archive=ZIP,
                cut=spec["cutoff"],
                models={
                    str(w["lead"]): {k: w["models"][k] for k in ("cal_native", "matched", "joint")}
                    for w in spec["parameters"]
                    if w["clock"] == c and w["lead"] in (24, 48)
                },
                train=train,
                cases=cases,
            )
        packs["verify"] = {k: truth[k] for k in sorted(targets)}
        pins = {}
        with zipfile.ZipFile(out / "kp.zip", "w") as z:
            for k, pack in packs.items():
                b = json.dumps(
                    pack, separators=(",", ":"), sort_keys=True, allow_nan=False
                ).encode()
                pins[k] = hashlib.sha256(b).hexdigest()
                z.writestr(
                    zipfile.ZipInfo(k + ".json", (2026, 12, 13, 0, 0, 0)),
                    b,
                    compress_type=8,
                    compresslevel=9,
                )
        (out / "pins.json").write_bytes(
            (json.dumps(pins, sort_keys=True, indent=2) + "\n").encode()
        )
        print("Inputs", len(train), len(cases), spec["cutoff"], len(targets))


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    build(root, Path(sys.argv[1]))
    assert (Path(sys.argv[1]) / "pins.json").read_bytes() == (
        root / "spacewx/paired/data/pins.json"
    ).read_bytes()
