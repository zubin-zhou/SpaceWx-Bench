"""Rebuild the standalone package from its two published folders."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo

root = Path(__file__).resolve().parent


def build(data, dest):
    sources = json.loads((root / "code.json").read_bytes())
    layout = {"action/code.json": (root / "code.json").read_bytes()}
    files = json.loads((root / "data.json").read_bytes())
    for label, directory, checks in (("action", root, sources), ("data", data, files)):
        for name, digest in checks.items():
            if not name or name.startswith(".") or Path(name).name != name:
                raise ValueError("Path")
            content = (directory / name).read_bytes()
            if sha256(content).hexdigest() != digest:
                raise ValueError("Edition " + name)
            layout[label + "/" + name] = content
    with ZipFile(dest, "x") as z:
        for k, payload in sorted(layout.items()):
            info = ZipInfo(k, (2026, 12, 15, 13, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, payload)
    print(len(layout), sha256(dest.read_bytes()).hexdigest(), dest.stat().st_size)


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
