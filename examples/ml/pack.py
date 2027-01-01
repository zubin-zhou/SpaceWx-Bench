"""Rebuild the D7-only teaching archive from a verified starter."""
import csv
import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from train import HERE, NAME, unpack


def build(root):
    with tempfile.TemporaryDirectory() as folder:
        run = unpack(folder)
        run("export", "--tasks", "D7", "--out", root/"arrays")
        subprocess.run([sys.executable, "-B", __file__, folder, str(root)], check=True)
        shutil.copy(Path(folder)/"LICENSE", root)
        shutil.copy(Path(folder)/"requirements-scalar.txt", root)
    for name in ("README.md", "RIGHTS.md", "inputs.csv", "mlp.py", "train.py",
                 "prepare.py", "compare.py", "pack.py", "requirements.txt"):
        shutil.copy(HERE/name, root)
    archive = next(p for p in (HERE / NAME, HERE.parent.parent / "kits" / NAME) if p.is_file())
    shutil.copyfile(archive, root / NAME)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    with zipfile.ZipFile("SpaceWx-Bench-ML.zip", "x", zipfile.ZIP_DEFLATED) as z:
        sums = []
        for path in files:
            data = path.read_bytes()
            key = path.relative_to(root).as_posix()
            sums.append(hashlib.sha256(data).hexdigest() + "  " + key)
            z.writestr(zipfile.ZipInfo(key), data, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr(zipfile.ZipInfo("SHA256SUMS"), "\n".join(sums) + "\n")


def versions(folder, root):
    import numpy as np
    sys.path.insert(0, str(Path(folder)/"analysis"/"warnings"))
    sys.modules.pop("train", None)  # scorer has its own train module
    import matched
    _, _, batch, options, _, _ = matched.load(omni=True)
    fields = ["id", "split", "issue_utc", "target_utc", "lead_h", "rank", "file"]
    assert len(options) == len(batch.x) == 29868
    assert np.allclose(batch.x, [[float(r[k]) for k in ("omni_p","kp_thirds","lead_h")]
                                 for r in options])
    with (root/"versions.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(options)
    np.savez_compressed(root/"versions.npz", x=batch.x, mask=np.isfinite(batch.x),
                        id=np.array([r["id"] for r in options]))


if __name__ == "__main__":
    if len(sys.argv) == 3:
        versions(sys.argv[1], Path(sys.argv[2]))
        sys.exit(0)
    with tempfile.TemporaryDirectory() as directory:
        build(Path(directory))
