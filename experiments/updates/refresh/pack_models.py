"""Collect numeric parameters and fit receipts from a full run. No histories or outcomes."""

import argparse
import io
import json
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import numpy as np
from windows import check, read, save, sha, SEEDS, HERE
from train_paired import YEARS, SCHEMES


def folders(a, y):
    yield "tabular", a.tabular / "fitted" / str(y), "weights.npz"
    for s in SEEDS:
        yield "network" + str(s), a.network / ("trained" + str(s)) / str(y), "weights.npz"
    if y >= 1997:
        yield "stress", a.fitted / str(y), "models.npz"
    if y in YEARS:
        for learner in ("linear", "attention"):
            for scheme in SCHEMES:
                for seed in SEEDS:
                    tag = scheme + str(seed)
                    yield learner + "-" + tag, a.paired / learner / tag / str(y), "weights.npz"


def run(a):
    a.out.mkdir(parents=True, exist_ok=False)
    allfiles = {}
    total_arrays = 0
    for first in range(1975, 2027, 8):
        last = min(2026, first + 7)
        name = f"models-{first}-{last}.zip"
        file = a.out / name
        with ZipFile(file, "x", compression=ZIP_STORED) as z:
            for year in range(first, last + 1):
                for group, d, leaf in folders(a, year):
                    f = d / leaf
                    receipt = d / "sealed.json"
                    ref = read(receipt)
                    check(ref["artifacts"][leaf] == sha(f), "Changed parameters")
                    who = ref["identity"]
                    check(
                        who.get("year", who.get("calendar", {}).get("year")) == year,
                        "Year identity",
                    )
                    payload = f.read_bytes()
                    with np.load(io.BytesIO(payload), allow_pickle=False) as archive:
                        check(len(set(archive.files)) == len(archive.files) > 0, "Weight keys")
                        for k in archive.files:
                            x = archive[k]
                            check(
                                x.dtype.kind in "biuf" and not np.isnan(x).any(),
                                "Numeric checkpoint",
                            )
                            total_arrays += 1
                    # Store exact receipts for verification. They also refer to the
                    # original training job's non-distributed forecast files.
                    data = receipt.read_bytes()
                    check(
                        json.loads(data) == ref and b"\\\\" not in data and b"/home/" not in data,
                        "Receipt text",
                    )
                    for item, blob in (("parameters.npz", payload), ("sealed.json", data)):
                        info = ZipInfo(f"{year}/{group}/{item}")
                        info.create_system = 3
                        info.external_attr = 0o100644 << 16
                        z.writestr(info, blob)
        allfiles[name] = dict(start=first, stop=last, sha256=sha(file), bytes=file.stat().st_size)
        print(name, file.stat().st_size, flush=True)
    save(
        a.out / "weights.json",
        dict(files=allfiles, arrays=total_arrays, years=sha(HERE / "years.json")),
    )
    print(total_arrays, "numeric arrays", sha(a.out / "weights.json"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("tabular", "network", "fitted", "paired", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    run(p.parse_args())
