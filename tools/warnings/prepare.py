"""Optional. Rebuild the storm and flare prediction banks from two pinned public kits."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import zipfile

import numpy as np

DIGESTS = {
    "Frozen": "9cdbc89004e9c0cd592c721a4f6ac1316fea9c461babdaadcd60716981a609c9",
    "Images": "f9b109ca1b8cec2c0d37f39b22c2f3b4dfcf48b9651a42bb59278a731b53d573",
}
MODELS = ["Bulletin", "Probability", "History", "Both"]


def archive(root, name):
    path = root / ("SpaceWx-Bench-" + name + ".zip")
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGESTS[name]:
        raise ValueError("Expected the pinned " + name + " kit. Check README.md.")
    return zipfile.ZipFile(path)


def storms(z, out):
    prefix = "SpaceWx-Bench-Frozen/"

    def arrays(name):
        return dict(np.load(io.BytesIO(z.read(prefix + name + ".npz")), allow_pickle=False))

    def inner(name):
        return zipfile.ZipFile(io.BytesIO(z.read(prefix + name)))

    kp = inner("runtime/spacewx/data/KP.zip")
    train = {
        row["target_utc"]: int(row["event"])
        for row in csv.DictReader(io.StringIO(kp.read("train.csv").decode("utf-8-sig")))
    }
    test = inner("runtime/spacewx/paired/data/kp.zip")
    level = json.loads(test.read("verify.json"))
    slots = {file[0] for case in json.loads(test.read("wmo.json"))["cases"] for file in case[4]}
    calls = arrays("calls")
    lookup = {pair: j for j, pair in enumerate(zip(calls["issue"], calls["target"]))}
    bank = arrays("r1_no_dst/fit")
    row = {name.decode(): j for j, name in enumerate(bank["ids"])}
    for year, tag in [(2024, "fixed-valid24"), (2025, "fixed-year25"), (2026, "fixed-year26")]:
        a = arrays("runtime/experiments/choice/bank/" + tag)
        t, issue, files, ids = (a[k] for k in ("target", "issue", "files", "ids"))
        n = len(t) // 2
        np.testing.assert_array_equal(t[:n], t[n:])
        np.testing.assert_array_equal(a["lead"], np.repeat([24, 48], n))
        ix = np.array([lookup[pair] for pair in zip(issue, t)])
        mapped = np.full_like(ids, -1)
        for i, j in zip(*np.where(ids >= 0)):
            key = f"{tag}|{issue[i]}|{a['lead'][i]}|{files[ids[i, j]]}"
            k = row.pop(hashlib.sha256(key.encode()).hexdigest()[:24])
            if bank["index"][k] != ix[i]:
                raise ValueError(f"Forecast mismatch at {issue[i]}")
            mapped[i, j] = k
        fb = bank["fallback"][ix, None]
        prob = np.stack(
            [np.c_[np.where(mapped >= 0, bank[m][mapped], fb), fb] for m in MODELS], axis=-1
        )
        labels = [train[x] if year == 2024 else int(level[x] >= 15) for x in t[:n]]
        strong = [False if year == 2024 else level[x] >= 21 for x in t[:n]]
        np.savez_compressed(
            out / f"storm{year}",
            t=t[:n],
            label=labels,
            strong=strong,
            slots=np.array([x[:12] for x in files]),
            ids=ids,
            prob=prob,
            missing=[x not in slots for x in a["slots"]],
        )
    if row:
        raise ValueError("Unmatched frozen options")


def flares(z, out):
    # Run only the module in the byte-verified public Images kit.
    with TemporaryDirectory() as tmp:
        payload = z.read("SpaceWx-Bench-Images/SpaceWx-Images.zip")
        with zipfile.ZipFile(io.BytesIO(payload)) as inner:
            inner.extractall(tmp)
        root = Path(tmp) / "SpaceWx-Images"
        sys.path.insert(0, str(root))
        from calendar3 import build

        periods, cut, _, data = build(root / "fixed")
        models = [0, 1, 2, 3, 6]
        quiet = []
        from constants import Solar
        from calendar3 import shift

        solar = Solar()
        x = dict(np.load(root / "fixed/image3.npz"))
        frame = {idx: j for j, idx in enumerate(x["index"])}
        for row in data["val"].values():
            if row["y"] != 0:
                continue
            values = []
            for _, issue, _, opts in row["rows"]:
                i = solar.lookup("D5", "val", issue)
                p = opts[0][1]
                fusion = shift(p[1], x["cnn"][:, frame[i]]) if i >= 0 else p[1]
                values.append(p[:4] + [fusion])
            quiet.append(np.max(values, axis=0))
        np.testing.assert_array_equal(np.sort(quiet, axis=0)[-14], cut[models])
        np.save(out / "quiet.npy", np.array(quiet))
        for year, days in periods.items():
            slots = sorted(
                {name for _, _, calls in days for files, _, _ in calls for name in files}
            )
            ix = {name: i for i, name in enumerate(slots)}
            scored = [(t, y, calls) for t, y, calls in days if y is not None]
            ids = np.full((len(scored), 3, 3), -1, dtype=np.int32)
            prob = np.full((len(scored), 3, 8, 5), np.nan)
            for j, (_, _, calls) in enumerate(scored):
                for k, (files, _, opts) in enumerate(calls):
                    ids[j, k, : len(files)] = [ix[f] for f in files]
                    prob[j, k, : len(opts)] = opts[:, 0, models]
            np.savez_compressed(
                out / f"flare{year}",
                t=[s[0] for s in scored],
                label=[s[1] for s in scored],
                slots=[k[:12] for k in slots],
                ids=ids,
                prob=prob,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kits", type=Path, help="Folder containing Frozen and Images ZIPs")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    with archive(args.kits, "Frozen") as z:
        storms(z, args.out)
    with archive(args.kits, "Images") as z:
        flares(z, args.out)
    print("Rebuilt two storm windows, two flare windows and validation inputs in", args.out)
