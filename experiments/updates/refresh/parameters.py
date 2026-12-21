"""Check the seven published archives, or fetch a specific year with --fetch --year."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener


SOURCE = (
    "https://raw.githubusercontent.com/ZubinZhou/SpaceWx-Bench/"
    "main/companions/refresh/models/"
)
MANIFEST = "30348f047a2faf5f628bdb96c41a9a5e40e0821dc9d3002e89d87873ad756417"


def require(test, message):
    if not test:
        raise ValueError(message)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected model redirect")


def digest(buf):
    return hashlib.sha256(buf).hexdigest()


def get(name, size):
    req = Request(
        SOURCE + name,
        headers={"User-Agent": "SpaceWx-Bench/frozen-models", "Accept-Encoding": "identity"},
    )
    with build_opener(NoRedirect()).open(req, timeout=120) as answer:
        require(answer.status == 200 and answer.geturl() == SOURCE + name, "Wrong host or response")
        return answer.read(size + 1)


def run(folder, year=None, fetch=False):
    raw = Path(__file__).with_name("weights.json").read_bytes()
    require(digest(raw) == MANIFEST, "Changed model manifest")
    items = json.loads(raw)["files"]
    chosen = [(k, v) for k, v in items.items() if year is None or v["start"] <= year <= v["stop"]]
    require(len(chosen) == (7 if year is None else 1), "Year outside the study")
    if fetch:
        folder.mkdir(parents=True, exist_ok=True)
    for name, entry in chosen:
        path = folder / name
        require(not path.is_symlink(), "Supply ordinary files")
        n = entry["bytes"]
        if path.exists():
            require(path.is_file() and path.stat().st_size == n, "Check file size " + name)
            require(digest(path.read_bytes()) == entry["sha256"], "Wrong file " + name)
        else:
            require(fetch, "Missing " + name + ". Supply it or use --fetch")
            data = get(name, n)
            require(len(data) == n and digest(data) == entry["sha256"], "Unexpected model " + name)
            with path.open("xb") as stream:
                stream.write(data)
        print(name, n, entry["sha256"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("models", type=Path)
    p.add_argument("--year", type=int)
    p.add_argument("--fetch", action="store_true", help="Download missing numeric archives")
    a = p.parse_args()
    run(a.models, a.year, a.fetch)
