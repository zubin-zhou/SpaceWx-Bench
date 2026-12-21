"""SpaceWx-Bench archive transfer study. Run in a clean directory, with no network."""

import json
import os
import platform
import sys
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wxio import CREDIT, HERE, LOCK, check, dump, index, sha

for k in (
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OMP_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "BLIS_NUM_THREADS",
):
    os.environ[k] = "1"


def logical(root):
    files = index(root)
    result = {}
    for k, h in files.items():
        if not k.endswith(".zip"):
            result[k] = h
            continue
        with ZipFile(root / k) as z:
            for f in z.infolist():
                name = k + "!" + f.filename
                check(name not in result, "duplicate file")
                result[name] = sha(z.read(f))
    return result


def run(root):
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    from unittest.mock import patch

    import audit_resolution
    import audit_stats
    import exercise
    import numpy as np
    import resolution
    import stress
    import verify
    from association import analyze, sealed, truth
    from blocks import run_bands
    from forecast import forecasts
    from quick import check_grid, write
    from threadpoolctl import threadpool_limits
    from versions import versions
    from viewer import render
    from wxio import data_rows, load_bundle

    check(
        sys.version_info[:2] == (3, 11) and np.__version__ == "2.2.6",
        "need Python 3.11 and pinned NumPy",
    )
    root.mkdir(parents=True, exist_ok=False)
    folder = root / "tables"
    folder.mkdir()
    (folder / "CREDIT.txt").write_bytes((CREDIT + "\n").encode())
    with threadpool_limits(limits=1):
        print("1/5 Recreate every issued row before scoring", flush=True)
        pred = root / "predictions"
        opener = ZipFile.open

        def guard(z, name, *args, **kwargs):
            check(getattr(name, "filename", name) != "target.csv", "target access before scoring")
            return opener(z, name, *args, **kwargs)

        with patch.object(ZipFile, "open", guard):
            forecasts(pred)
            tokens = resolution.alternatives(pred)
        expected_editions = (HERE / "editions.json").read_bytes()
        check(
            sha(expected_editions)
            == "1871dc1e3182a5ec55e8bd4b6b27e96d76ed1be323ab0df8e60f3cc65299cd7b"
            and tokens == json.loads(expected_editions),
            "product alternatives",
        )
        candidates = data_rows(load_bundle(pred / "editions.zip", tokens)["choices.csv"])
        payload = sealed(root / "predictions")
        y = truth()
        print("2/5 Check association and split products", flush=True)
        summaries = analyze(payload, folder, y)
        versions(payload, folder, y)
        check(payload["N24-base.csv"] == payload["N24-floor40.csv"], "identical RSGA control")
        resolution.bounds(folder, candidates, payload, y)
        resolution.resolution(folder)
        quick = write(folder)
        check_grid(folder, summaries, quick)
        render(folder, root / "Explore.html")
        print("3/5 Synchronized block resampling", flush=True)
        run_bands(payload, y, folder)
        stress.run(payload, y, folder)
        print("4/5 Independent predictions, dynamic programs and intervals", flush=True)
        issued = root / "predictions/issued.zip"
        audit = verify.verify(issued, folder)
        audit.update(audit_stats.recheck(issued, folder))
        print("5/5 Independent CSV submissions and guard tests", flush=True)
        audit.update(audit_resolution.check_products(pred, folder))
        audit.update(audit_resolution.check_margins(folder))
        audit.update(exercise.run(folder))
        dump(root / "checks.json", audit)
    actual = logical(root)
    expected = HERE / "expected.json"
    reference = json.loads(expected.read_bytes())
    diff = [k for k in set(reference) | set(actual) if reference.get(k) != actual.get(k)]
    check(not diff, "Unexpected output contents " + str(sorted(diff)[:6]))
    dump(root / "complete.json", actual)
    dump(
        root / "machine.json",
        dict(
            python=platform.python_version(),
            system=platform.system(),
            numpy=np.__version__,
            cutoff=LOCK["cutoff"],
            compared=True,
            files=len(actual),
        ),
    )
    print("Complete", len(actual), "identities, reference checked:", True)
    return actual


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="A new directory")
    run(parser.parse_args().out)
