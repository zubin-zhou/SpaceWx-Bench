"""Retrieve only archived NASA versions allowed by the Helios study."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
CUTOFF = datetime(2026, 12, 12, 15, 28, 13, tzinfo=timezone.utc)


def verify(content, item):
    if "sha1" in item and sha1(content).hexdigest() != item["sha1"]:
        raise ValueError("Version differs from NASA 2015 inventory")
    if "sha256" in item and sha256(content).hexdigest() != item["sha256"]:
        raise ValueError("Version differs from SHA-256 lock")


def fetch(args):
    sources = json.loads((HERE / "archive-lock.json").read_bytes())
    args.cache.mkdir(parents=True, exist_ok=True)

    def one(name):
        spec = sources[name]
        target = args.cache / name
        if target.is_file():
            data = target.read_bytes()
            stamp = spec["last_modified"]
        elif args.existing and (args.existing / name).is_file() and "sha256" in spec:
            data = (args.existing / name).read_bytes()
            stamp = spec["last_modified"]
        else:
            url = spec["url"]
            if not url.startswith("https://spdf.gsfc.nasa.gov/pub/data/helios/"):
                raise ValueError("Unexpected source")
            with urlopen(url, timeout=50) as res:
                if res.url != url or res.status != 200:
                    raise ValueError("Unexpected redirect or response status")
                data = res.read()
                stamp = parsedate_to_datetime(res.headers["Last-Modified"]).isoformat()
        verify(data, spec)
        if datetime.fromisoformat(stamp) > CUTOFF:
            raise ValueError(f"{name} was modified after cutoff")
        if not target.exists():
            with target.open("xb") as f:
                f.write(data)
        return dict(spec, last_modified=stamp, sha256=sha256(data).hexdigest())

    with ThreadPoolExecutor(max_workers=4) as pool:
        records = dict(zip(sources, pool.map(one, sources)))
    for name, item in records.items():
        if name.endswith(".asc"):
            doc = (args.cache / f"h{name[2]}_SHA1SUM").read_text(encoding="ascii")
            if not re.search(r"^" + item["sha1"] + r" +" + re.escape(name) + "$", doc, re.M):
                raise ValueError(f"{name} does not match earlier SHA1SUM")
    receipt = args.cache / "retrieved.json"
    receipt.write_bytes((json.dumps(records, indent=2) + "\n").encode("utf-8"))
    print(f"{len(records)} files verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--existing", type=Path, help="Optional pinned Helios archive cache")
    fetch(parser.parse_args())
