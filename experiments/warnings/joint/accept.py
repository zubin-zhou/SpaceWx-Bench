"""Exercise the Joint ZIP from scratch. Invoke in a clean Python 3.11 environment."""

import json
import platform
import subprocess
import sys
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile


def require(ok, step):
    if not ok:
        raise ValueError(step)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def accept(archive, expected, root, search=False):
    require(digest(archive) == expected, "Archive hash")
    root.mkdir(parents=True)
    case = root / "bundle"
    with ZipFile(archive) as z:
        items = z.namelist()
        require(
            items == sorted(set(items))
            and z.testzip() is None
            and all(
                k and k not in (".", "..") and not set(k) & set("\\/:") and Path(k).name == k
                for k in items
            ),
            "ZIP paths",
        )
        files = json.loads(z.read("manifest.json"))
        require(sorted(files) == sorted(set(items) - {"manifest.json"}), "Manifest")
        for name, signature in files.items():
            require(sha256(z.read(name)).hexdigest() == signature, name)
        z.extractall(case)

    def run(*args):
        result = subprocess.run(
            [sys.executable, *args], cwd=case, stdout=subprocess.PIPE, encoding="utf8", check=True
        )
        return result.stdout.strip()

    results = {}
    for mode, expected_minimum in (("reverse", None), ("protect", 2)):
        x = json.loads(run("-IBS", "enter.py", "example.json", mode, "--verify", mode + ".json"))
        require(x["minimum"] == expected_minimum, mode)
        results[mode] = x
    for name, options in (
        ("timing", ["-IBS", "replay.py", "timing"]),
        ("full", ["-IB", "replay.py", "full", "--full"]),
    ):
        print(run(*options), flush=True)
        complete = case / name / "complete.json"
        values = json.loads(complete.read_bytes())
        require(values["checked"] and values["mode"] == name, "Replay status")
        results[name] = dict(sha256=digest(complete), files=len(values["files"]))
    if search:
        cases = json.loads(run("-IB", "challenge.py", "--search"))
        require(cases["exact"]["solver"] == 96, "Solver fixtures")
        results["search"] = cases["exact"]
    receipt = dict(
        sha256=expected,
        platform=platform.system(),
        python=platform.python_version(),
        numpy=run("-IB", "-c", "import numpy;print(numpy.__version__)"),
        sources=len(files),
        test=digest(Path(__file__)),
        checks=results,
    )
    with (root / "accepted.json").open("x", encoding="utf8", newline="\n") as f:
        json.dump(receipt, f, sort_keys=True, indent=2)
        f.write("\n")
    print(receipt["platform"], "verified", expected)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("zip", type=Path)
    p.add_argument("sha256")
    p.add_argument("out", type=Path)
    p.add_argument("--search", action="store_true")
    a = p.parse_args()
    accept(a.zip, a.sha256, a.out.resolve(), a.search)
