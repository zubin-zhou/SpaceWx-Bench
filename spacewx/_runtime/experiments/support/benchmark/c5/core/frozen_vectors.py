"""Retrieve a historical JPL vector table without relying on a live query.

The archive wraps only the exact bytes between the original Horizons markers.
See companions/horizons-vectors on main for provenance and terms.
"""
from hashlib import sha256
import json
from urllib.request import Request, urlopen

BASE = ("https://raw.githubusercontent.com/ZubinZhou/SpaceWx-Bench/"
        "9d23040e5dcdf5ac69ba4f3302d17a598f3c166c/companions/horizons-vectors/")
NAMES = {"psp_orbits.json", "solo_orbits.json", "solo_later_orbits.json"}


def extract(name, expected):
    if name not in NAMES:
        raise ValueError("Unknown table")
    url = BASE + name
    with urlopen(Request(url, headers={"User-Agent": "SpaceWx-Bench/vectors-v1"}), timeout=50) as f:
        if f.status != 200:
            raise ValueError(f"Unable to fetch historical table {name}")
        data = f.read(4_000_000)
    table = json.loads(data)["result"].split("$$SOE")[1].split("$$EOE")[0]
    if sha256(table.encode("ascii")).hexdigest() != expected:
        raise ValueError(f"Historical table digest changed for {name}")
    return data
