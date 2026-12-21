"""Rebuild the offline comparison kit from the matching main and data directories."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_STORED

HERE = Path(__file__).resolve().parent
SOURCES = """DESIGN.md FOLLOWUP.md SENSITIVITY.md OMISSIONS.md LICENSE README.md
EVIDENCE.md PARTICIPANT.md SOURCES.md REPLAY.md assets.json expected.json
lock.json why.py check_intervals.py check_size.py check_stability.py example.py
exercise.py export.py intervals.py matched.py package.py parent.py participant.py
replica.py requirements.txt run.py size.py stability.py""".split()
EXTRA = ("enter.py", "verifiers.py")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def contents(data):
    spec = json.loads((HERE / "lock.json").read_bytes())
    assets = json.loads((HERE / "assets.json").read_bytes())
    selected = {}
    for name in SOURCES:
        selected["audit/" + name] = HERE / name
    for key in list(spec["joint"]) + list(EXTRA):
        f = HERE.parent / "joint" / key
        if key in spec["joint"] and digest(f) != spec["joint"][key]:
            raise ValueError("Parent code drift " + key)
        selected["joint/" + key] = f
    for name, expected in assets.items():
        f = data / name
        if digest(f) != expected:
            raise ValueError("Wrong edition " + name)
        selected["data/" + name] = f
    return selected


def build(data, output):
    items = contents(data)
    with ZipFile(output, "x", ZIP_STORED) as z:
        for name, f in sorted(items.items()):
            info = ZipInfo(name, (2026, 12, 15, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, f.read_bytes())
    return digest(output)


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("data", type=Path)
    ap.add_argument("zip", type=Path)
    args = ap.parse_args()
    print(build(args.data, args.zip))
