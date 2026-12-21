"""Read the named pre-cutoff copies. Re-download only if explicitly requested."""

from functools import lru_cache
import json
from pathlib import Path
from zipfile import ZipFile

from source import (
    HERE,
    PLAN,
    require,
    sha,
    details,
    storage_name,
    iem_names,
    rsga_names,
    dsd_names,
    long_names,
    download,
)

LOCK = {
    "rsga.md": "2fec1bd74657a14c6cd0db39b18e506ddf86d9f224b6709b881e97008bb23dcb",
    "protocol.md": PLAN,
    "identity.md": "0b741e531310441e7feab89fe19b6029846047ddc2c73d34ab524aa498a40559",
    "curation.md": "49b3d27522af7880fb4df85a18d61ddf1c189689c7e3187bececb6ae5dd72d81",
    "archive.json": "93eebdd431e274ad2b6f9076dfae02cf93cb8f4565ab16a3775c75e858aa4106",
}


@lru_cache(1)
def records():
    for filename, expected in LOCK.items():
        require(sha(HERE / filename) == expected, filename)
    all_files = json.loads((HERE / "archive.json").read_bytes())
    group = iem_names("DAYIND") + iem_names("WEKOUT") + iem_names("DAYPRE")
    group += rsga_names() + long_names() + dsd_names()
    require(set(group) == set(all_files) and len(group) == len(all_files), "Acquisition inventory")
    return all_files


def paths(p):
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument(
        "--download", action="store_true", help="Get only the archived files missing from cache"
    )
    p.add_argument("--evening", type=Path, help="Existing DAYPRE ZIP directory")
    p.add_argument("--outlook", type=Path, help="Existing recent WEKOUT ZIP directory")
    p.add_argument("--dispatch", type=Path, help="Existing later.zip for RSGA, if available")
    return p


def raw(a, keys):
    if a.download:
        import requests

        session = requests.Session()
        a.cache.mkdir(parents=True, exist_ok=True)
    inventory = records()
    reports = None
    for name in keys:
        info = inventory[name]
        if info["status"] != 200:
            require(info == dict(status=404), name)
            continue
        month = info.get("folder")
        expected = {k: v for k, v in info.items() if k not in ("folder", "nominal_status")}
        path = a.cache / storage_name(name, month)
        before = None
        if a.evening and name.startswith("DAYPRE"):
            before = a.evening / name
        elif a.outlook and name.startswith("WEKOUT"):
            before = a.outlook / name[7:].replace("_", "-")
        if path.is_file():
            data = path.read_bytes()
        elif before and before.is_file():
            data = before.read_bytes()
        elif name.endswith("RSGA.txt") and a.dispatch:
            if reports is None:
                with ZipFile(a.dispatch) as z:
                    selected = [item for item in z.namelist() if item.endswith("RSGA.txt")]
                    require(len(selected) == len(set(selected)), "Duplicate RSGA name")
                    reports = {k: z.read(k) for k in selected if k in inventory}
            data = reports[name]
        elif a.download:
            meta, data = download(session, name, month)
            require(meta == expected, "Changed release " + name)
            with path.open("xb") as f:
                f.write(data)
        else:
            raise FileNotFoundError(path)
        # A local replay checks bytes against the captured modification
        # evidence. Only the download path also checks a live HTTP header.
        require(details(name, data, expected.get("modified")) == expected, "Source " + name)
        yield name, info, data
