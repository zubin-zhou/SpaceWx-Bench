"""Run the same single-fold trainer with the separately locked 19:30 inputs."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fit_models import check, load, read, write, save, sha

EXPECTED = "9249ab39cc6171f06303c2922aea25721569ffc21188b538deff49b782f569b2"
TRAINER = "ddc99c046c187ffb9afddfe54a575b548ab03d47ab034fd61195c5f728d78d44"


def run(root, dest, jobs):
    train = HERE / "fit_models.py"
    check(sha(train) == TRAINER and sha(root / "views.json") == EXPECTED, "Shifted run identity")
    hashes = load(root / "views.json")["files"]
    dest.mkdir(parents=True, exist_ok=False)
    check(len(hashes) == 24, "Run inventory")

    def one(key):
        view = root / key
        check(sha(view / "fold.json") == hashes[key], "Different annual problem")
        subprocess.run(
            [sys.executable, "-B", str(train), "--fold", str(view), "--out", str(dest / key)],
            check=True,
        )
        return load(dest / key / "receipt.json")

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        receipts = dict(zip(hashes, pool.map(one, hashes), strict=True))
    models = {}
    combined = []
    for k, meta in receipts.items():
        p = dest / k
        check(
            meta["fold"] == hashes[k]
            and sha(p / "models.json.gz") == meta["model"]
            and sha(p / "prediction.csv") == meta["prediction"],
            "Changed result",
        )
        models[k] = json.loads(gzip.decompress((p / "models.json.gz").read_bytes()))
        combined.extend(read(p / "prediction.csv"))
    combined.sort(key=lambda v: (v["target_utc"], -int(v["lead"])))
    check(
        len(combined) == 8490 and all(r["target_utc"].endswith("T19:30:00Z") for r in combined),
        "Shifted keys",
    )
    write(dest / "predictions.csv", combined)
    save(dest / "models.json.gz", models)
    receipt = dict(
        views=EXPECTED,
        folds=receipts,
        rows=len(combined),
        models=sha(dest / "models.json.gz"),
        predictions=sha(dest / "predictions.csv"),
        script=TRAINER,
        driver=sha(Path(__file__)),
    )
    save(dest / "seal.json", receipt)
    print("Sealed opening run", sha(dest / "seal.json"), flush=True)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("views", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    p.add_argument("--jobs", type=int, choices=(1, 2), default=1)
    a = p.parse_args()
    run(a.views, a.out, a.jobs)
