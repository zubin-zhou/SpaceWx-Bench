"""Stage the declared runtime inputs for setuptools without modifying a checkout."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from setuptools import build_meta

ROOT = Path(__file__).resolve().parents[2]
SUPPORT = Path(__file__).resolve().parent


@contextmanager
def staged():
    before = Path.cwd()
    with TemporaryDirectory() as temp:
        stage = Path(temp)
        files = ["START.md", "LICENSE", "setup.py", "MANIFEST.in", "reproduce/RUNTIME.sha256"]
        files += [line.split("  ", 1)[1] for line in
                  (SUPPORT / "reproduce/RUNTIME.sha256").read_text(encoding="utf8").splitlines()]
        for name in files:
            src = SUPPORT / name
            if not src.exists():
                src = ROOT / ("docs/START.md" if name == "START.md" else name)
            if not src.resolve().is_relative_to(ROOT) or ".." in Path(name).parts:
                raise ValueError(name)
            target = stage / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src, target)
        import json
        for key, change in json.loads((SUPPORT / "layout.json").read_bytes()).items():
            file = stage / key
            if key in files and file.is_file():
                data = file.read_bytes()
                for start, stop, text in change["edits"]:
                    data = data[:start] + text.encode() + data[stop:]
                file.write_bytes(data)
        shutil.copytree(ROOT / "spacewx", stage / "spacewx",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        text = (ROOT / "pyproject.toml").read_text(encoding="utf8")
        (stage / "pyproject.toml").write_text(
            text.replace('readme = "README.md"', 'readme = "START.md"').replace('build-backend = "backend"', 'build-backend = "setuptools.build_meta"')
            .replace('backend-path = ["experiments/support"]', ""), encoding="utf8")
        try:
            os.chdir(stage)
            yield
        finally:
            os.chdir(before)


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    folder = str(Path(wheel_directory).resolve())
    with staged():
        return build_meta.build_wheel(folder, config_settings, metadata_directory)


def build_sdist(sdist_directory, config_settings=None):
    folder = str(Path(sdist_directory).resolve())
    with staged():
        return build_meta.build_sdist(folder, config_settings)


def prepare_metadata_for_build_wheel(metadata_directory, config_settings=None):
    folder = str(Path(metadata_directory).resolve())
    with staged():
        return build_meta.prepare_metadata_for_build_wheel(folder, config_settings)
