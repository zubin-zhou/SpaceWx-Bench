"""One entry point for the published SpaceWx-Bench arrays."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
ML = (ROOT if (ROOT / "ml").exists() else ROOT.parent) / "ml"
LOCAL = ROOT / ".packages"
if LOCAL.is_dir():
    sys.path.insert(0, str(LOCAL))
    os.environ["PYTHONPATH"] = str(LOCAL) + os.pathsep + os.environ.get("PYTHONPATH", "")
BASIC = ("D4", "D5", "D6", "D7")
ALL = ("D1", "D2", "D3") + BASIC


def call(*args, cwd=ROOT, compact=False):
    command = [sys.executable, "-B", *map(str, args)]
    if not compact:
        subprocess.run(command, cwd=cwd, check=True)
        return
    with subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace") as proc:
        for line in proc.stdout:
            if line.startswith("[") or "verified" in line.lower():
                print(line.rstrip(), flush=True)
            elif not line.startswith(("Ready in ", "With PyTorch", "Primary scores:",
                                      "D7 paired evaluation:", "D7 9664 calls scored")):
                print(line.rstrip(), flush=True)
        if proc.wait():
            raise subprocess.CalledProcessError(proc.returncode, command)


OFFLINE = "SpaceWx-Offline.zip"
OFFLINE_SHA = "a328ce39b3928f4c23c6e5c1b7be2dae23aa892f616286e2f09751f6e3340de3"


INPUTS = "SpaceWx-Inputs.zip"
INPUTS_SHA = "5b6e0388b48fb66f3e71d14e943642c3a07f19e094ed1470f354af6d18c03451"


def install_inputs(archive, cache):
    """Only import pinned observations. A different gzip header is harmless."""
    import gzip
    import zipfile
    if hashlib.sha256(archive.read_bytes()).hexdigest() != INPUTS_SHA:
        raise ValueError(f"Unrecognized {archive}. Move it aside and retry.")
    with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory(dir=cache.parent) as tmp:
        pending = []
        for entry in z.namelist():
            _, group, name = entry.split("/", 2) if entry.count("/") == 2 else ("", "", "")
            if group != "D3" or Path(name).name != name:
                continue
            path = cache / group / name
            data = z.read(entry)
            if path.exists():
                saved = path.read_bytes()
                if saved == data or (name.endswith(".gz") and
                                     gzip.decompress(saved) == gzip.decompress(data)):
                    continue
                raise ValueError(f"Cache conflict at {path}. Preserve it separately before retrying.")
            staged = Path(tmp) / name
            staged.write_bytes(data)
            pending.append((staged, path))
        for staged, path in pending:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as target:
                target.write(staged.read_bytes())
    print("D3 installed. Checking 92 SWPC and 17 OMNI2 files from NASA.", flush=True)


def check_inputs():
    """Run the bundled downloader and audit only, without fitting models."""
    sys.path.insert(0, str(ML))
    from train import unpack
    cache = ROOT / "observations"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        unpack(Path(tmp) / "starter")("offline", "--cache", cache)
    call(ML / "prepare.py", "--all", "--fetch", "--check-only", "--cache", cache, compact=True)


def reuse_offline(cache):
    """Import only the six pinned Solar Orbiter files and their receipts."""
    import zipfile
    folders = (ROOT, ROOT.parent, ROOT / "kits", ROOT.parent / "kits", ROOT.parent.parent / "kits")
    archive = next((d / OFFLINE for d in folders if (d / OFFLINE).is_file()), None)
    if archive is None:
        print("No Offline ZIP found. Up to 115 provider files including six for D3.", flush=True)
        return
    if hashlib.sha256(archive.read_bytes()).hexdigest() != OFFLINE_SHA:
        raise ValueError(f"Unrecognized {archive}. Move it aside or replace it with the pinned ZIP.")
    folder = cache / "D3"
    with zipfile.ZipFile(archive) as z:
        files = {folder / name: z.read("SpaceWx-Offline/D3/" + name)
                 for year in range(2020, 2026)
                 for name in (f"solo_merged_hr{year}.txt", f"solo_annual_{year}_receipt.json")}
    for path, data in files.items():
        if path.exists() and path.read_bytes() != data:
            raise ValueError(f"Conflicting cache file {path}. Preserve it separately before retrying.")
    folder.mkdir(parents=True, exist_ok=True)
    for path, data in files.items():
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)
    print("Verified Offline ZIP. D3 is local. Up to 109 provider files remain.", flush=True)


def prepare(full=False):
    """Use a persistent provider cache. Publish arrays only after successful checks."""
    dest = ROOT / ("full" if full else "data")
    if (dest / "READY").is_file():
        return dest
    if dest.exists():
        raise ValueError(f"Incomplete directory {dest}. Move it aside and retry.")
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "build"
        args = ["--all", "--fetch"] if full else []
        if full:
            sys.path.insert(0, str(ML))
            from train import unpack
            run = unpack(Path(tmp) / "starter")
            run("offline", "--cache", ROOT / "observations")
        print("Preparing D1-D7 and the proxy" if full else "Preparing D4-D7 from the included data", flush=True)
        call(ML / "prepare.py", "--cache", ROOT / "observations", "--out", stage, *args, compact=True)
        for t in ALL if full else BASIC:
            if not list((stage / "arrays" / t).glob("*/manifest.json")):
                raise ValueError("Incomplete export for " + t)
        (stage / "READY").write_text("V12 Frozen\n", encoding="utf8")
        stage.rename(dest)
    return dest


def load_dataset(task="D7", fold=None):
    """Return train, val and unlabelled test. Multiple folds return a keyed dictionary."""
    import numpy as np
    task = task.upper()
    if task not in ALL:
        raise ValueError("Choose D1 through D7")
    if (ROOT / "full/READY").exists():
        base = ROOT / "full"
    elif task in BASIC:
        base = prepare()
    else:
        raise ValueError("Read the provider terms in README.md and run python start.py --all first.")
    path = base / "arrays" / task
    datasets = {}
    for manifest in sorted(path.glob("*/manifest.json")):
        info = json.loads(manifest.read_bytes())
        if fold is not None and str(fold) != manifest.parent.name:
            continue
        parts = {}
        for split in ("train", "val", "test"):
            f = manifest.parent / (split + ".npz")
            if hashlib.sha256(f.read_bytes()).hexdigest() != info["files"][f.name]:
                raise ValueError(f"Modified array: {f}")
            with np.load(f, allow_pickle=False) as a:
                parts[split] = SimpleNamespace(**dict(a))
        if hasattr(parts["test"], "y"):
            raise ValueError("Unexpected test labels")
        parts["test"].y = None
        datasets[manifest.parent.name] = SimpleNamespace(task=task, metadata=info, **parts)
    if not datasets:
        raise ValueError(f"No matching fold for {task}. Check the data folder or fold name.")
    return next(iter(datasets.values())) if len(datasets) == 1 else datasets


def score_d7(probabilities):
    """Score the full ordered test vector using the official CLI in a temporary directory."""
    import numpy as np
    sys.path.insert(0, str(ML))
    from train import unpack
    p = np.asarray(probabilities, dtype=float)
    base = ROOT / ("full" if (ROOT / "full/READY").exists() else "data")
    folder = base / "arrays/D7"
    with (folder / "template.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    if p.shape != (len(rows),) or not np.all((p >= 0) & (p <= 1)):
        raise ValueError(f"Supply {len(rows)} finite probabilities in test order.")
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        entry = home / "entry.csv"
        with entry.open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, list(rows[0]))
            writer.writeheader()
            for r, value in zip(rows, p):
                writer.writerow(dict(r, prediction=float(value)))
        unpack(home / "scorer")
        call("wxbench.py", "score", "D7", "--csv", entry, "--out", home / "result",
             cwd=home / "scorer", compact=True)
        with (home / "result/primary.csv").open(encoding="utf8") as f:
            return next(csv.DictReader(f))
