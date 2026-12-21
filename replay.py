"""Check the file manifest, run a no-install Kp audit or issue the reference participant."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parent


import json
import shutil

SUPPORT = ROOT / "experiments/support"


def prepare(destination):
    """Restore the exact study checkout, including its signed-off file list."""
    meta = json.loads((SUPPORT / "studies.json").read_bytes())
    dest = Path(destination).resolve()
    dest.mkdir(parents=True, exist_ok=False)
    rows = {}
    for line in (SUPPORT / "SHA256SUMS").read_text(encoding="utf8").splitlines():
        digest, key = line.split("  ", 1)
        if key in meta["skip"]:
            continue
        name = meta["renames"].get(key, key)
        parts = name.split("/")
        if len(parts) > 2 and parts[0] == "experiments" and parts[1] in meta["groups"]:
            name = "/".join([parts[0], *parts[2:]])
        target = (dest / name).resolve()
        if not target.is_relative_to(dest) or target.exists():
            raise ValueError(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        if name in meta["edits"]:
            data = (ROOT / key).read_bytes()
            for start, end, text in meta["edits"][name]:
                data = data[:start] + text.encode() + data[end:]
            target.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
        else:
            shutil.copyfile(ROOT / key, target)
        rows[name] = digest
    listing = "".join(f"{rows[k]}  {k}\n" for k in sorted(rows)).encode()
    if hashlib.sha256(listing).hexdigest() != meta["manifest"]:
        raise ValueError("Study manifest mismatch")
    (dest / "experiments/support/SHA256SUMS").write_bytes(listing)
    execute(dest, "replay.py")





def export(destination):
    dest = Path(destination).resolve()
    dest.mkdir(parents=True, exist_ok=False)
    manifest = {}
    for row in (SUPPORT / "SHA256SUMS").read_text(encoding="utf8").splitlines():
        digest, key = row.split("  ", 1)
        source = (ROOT / key).resolve()
        if not source.is_relative_to(ROOT) or not source.is_file():
            raise ValueError(key)
        target = key.removeprefix("experiments/support/")
        if target.startswith("kits/studies/"):
            target = "kits/" + Path(target).name
        elif target.startswith("paper/illustrations/"):
            target = "paper/" + Path(target).name
        if target in ("docs/START.md", "docs/REPRODUCE.md"):
            target = Path(target).name
        if target in ("layout.json", "backend.py", "README.support.md"):
            continue
        path = (dest / target).resolve()
        if not path.is_relative_to(dest) or target in manifest:
            raise ValueError(target)
        path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, path)
        manifest[target] = digest

    # Keep published protocol hashes valid, including those of linked Markdown.
    edits = json.loads((SUPPORT / "layout.json").read_bytes())
    for name, change in edits.items():
        if name not in manifest:
            raise ValueError(name)
        path = dest / name
        data = path.read_bytes()
        for start, stop, text in change["edits"]:
            data = data[:start] + text.encode() + data[stop:]
        if hashlib.sha256(data).hexdigest() != change["sha256"]:
            raise ValueError(name)
        path.write_bytes(data)
        manifest[name] = change["sha256"]
    (dest / "SHA256SUMS").write_text(
        "".join(h + "  " + k + "\n" for k, h in sorted(manifest.items())),
        encoding="utf8", newline="\n",
    )


def verify():
    seen = set()
    for line in (ROOT / "experiments/support/SHA256SUMS").read_text(encoding="utf8").splitlines():
        expected, name = line.split("  ", 1)
        target = (ROOT / name).resolve(strict=True)
        if not target.is_relative_to(ROOT) or target in seen:
            raise ValueError("unsafe or repeated manifest entry")
        seen.add(target)
        with target.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                raise ValueError(name)
    if not seen:
        raise ValueError("empty manifest")
    print(f"File verification passed for {len(seen)} files.", flush=True)


def execute(folder, file, *args):
    subprocess.run([sys.executable, "-IBS", file, *args], cwd=folder, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?", choices=("demo", "linked", "prepare", "export"))
    parser.add_argument("destination", nargs="?")
    args = parser.parse_args()
    if (args.task in ("export", "prepare")) != bool(args.destination):
        parser.error("Both export and prepare require a new destination")
    verify()
    if args.task == "prepare":
        prepare(args.destination)
        print("Prepared", args.destination)
    elif args.task == "export":
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "studies"
            prepare(folder)
            execute(folder, "replay.py", "export", Path(args.destination).resolve())
        print("Exported", args.destination)
    elif args.task == "demo":
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(ROOT / "kits/SpaceWx-Bench-Decisions.zip") as z:
                z.extractall(tmp)
            execute(tmp, "experiments/decisions/participant.py", "reference", Path("demo").resolve())
    elif args.task == "linked":
        study = ROOT / "experiments/linked"
        thresholds = ROOT / "experiments/thresholds"
        execute(study, "quick.py")
        execute(study, "claims.py")
        execute(thresholds, "check.py")
        for sample in ("Kp.2025.wmo.chain.matched.31.json", "D6.N24.triples.never.persistence.111.json"):
            execute(thresholds, "receipt.py", sample)


if __name__ == "__main__":
    main()
