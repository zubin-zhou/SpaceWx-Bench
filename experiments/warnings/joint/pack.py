"""Build the portable Joint ZIP from the source directory and matching materials."""

import json
import sys
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from archive import HERE, pack

FILES = [
    "METHOD.md",
    "README.md",
    "accept.py",
    "archive.py",
    "audit_extra.py",
    "audit_fields.py",
    "audit_timing.py",
    "certificates.json",
    "challenge.py",
    "compare.py",
    "controls.py",
    "decisions.py",
    "design.md",
    "enter.py",
    "example.json",
    "expected.json",
    "frontier.py",
    "independent.py",
    "inputs.json",
    "menus.py",
    "pack.py",
    "panels.py",
    "protect.json",
    "refit.txt",
    "replay.py",
    "requirements.txt",
    "reverse.json",
    "search.py",
    "secondary.json",
    "sensitivity.md",
    "sensitivity.py",
    "verifiers.py",
]


def make(main, materials, archive):
    members = {f: (HERE / f).read_bytes() for f in FILES}
    members["LICENSE"] = (main / "LICENSE").read_bytes()
    with BytesIO() as table:
        pack(main, materials, table)
        members["inputs.zip"] = table.getvalue()
    manifest = {k: sha256(v).hexdigest() for k, v in sorted(members.items())}
    members["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    with ZipFile(archive, "x") as z:
        for key, data in sorted(members.items()):
            info = ZipInfo(key, (2026, 12, 15, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, ZIP_STORED if key.endswith(".zip") else ZIP_DEFLATED, 9)
    print(sha256(archive.read_bytes()).hexdigest(), len(members))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("main", "materials", "output"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    make(args.main, args.materials, args.output)
