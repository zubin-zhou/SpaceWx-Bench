"""Freeze the seven D5 choices, direct status and exact midnight end leads before scoring."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calendar_x import (
    DATES,
    EVEN,
    TWICE,
    INDEX,
    ALL,
    MINUTES,
    LEADS,
    PRODUCTS,
    FORECASTS,
    available,
    sources,
    need,
    digest,
    ROOT,
)

CHOICES = ("first", "filtered", "latest")
NEVER = 10**9
ROWS = np.arange(len(DATES))
CUT = np.array([m * 60 + (1800 if k in EVEN else 300) for k, m in enumerate(MINUTES)])
STAMP_ONLY = np.array(MINUTES) * 60
MID = {h: (24 - h) * 3600 for h in LEADS}


def inputs(provider, pil, filtered):
    arrivals = np.full((len(DATES), 7), NEVER, dtype=np.int32)
    percent = np.full_like(arrivals, -1)
    trace = sha256()
    for n, d in enumerate(DATES):
        for k in ALL:
            raw = available(provider, d, k, pil, filtered)
            if raw:
                value, x, tag, printed, wire = raw
                arrivals[n, k] = int((value - d).total_seconds())
                percent[n, k] = x
                trace.update(
                    f"{n}/{k}/{tag}/{printed.isoformat()}/{wire.isoformat()}/{x}\n".encode()
                )
    return arrivals, percent, trace.hexdigest()


def routing(when, x):
    direct = when <= CUT
    need(
        (CUT < 0).all() and (CUT > STAMP_ONLY).all() and ((when == NEVER) == (x < 0)).all(), "Clock"
    )

    def route(k, cap, accept):
        src = np.full(len(DATES), -1, dtype=np.int32)
        for j in accept:
            if j <= k and STAMP_ONLY[j] <= cap:
                src[when[:, j] <= cap] = j
        return src

    service = np.stack([route(k, CUT[k], ALL) for k in ALL], axis=1)
    withheld = np.stack([route(k - 1, CUT[k], ALL) for k in ALL], axis=1)
    need(np.array_equal(service, np.where(direct, ALL, withheld)), "Marginal comparison")
    midnight = {}
    for name, include in (("all", ALL), ("twice", TWICE), ("evening", EVEN)):
        midnight[name] = np.stack([route(INDEX[h], MID[h] - 1, include) for h in LEADS], axis=1)
    need((midnight["twice"][:, 0] == -1).all(), "72 h negative control")
    return dict(direct=direct, service=service, withheld=withheld, **midnight)


def archive():
    history = {}
    receipt = {}
    first = sources()
    latest = sources(latest=True)
    for pil in PRODUCTS:
        for choice in CHOICES:
            provider = latest if choice == "latest" else first
            a, z, h = inputs(provider, pil, choice == "filtered")
            arrays = dict(arrival=a, percent=z, **routing(a, z))
            history[pil, choice] = arrays
            audit = sha256()
            for k, v in arrays.items():
                audit.update(k.encode() + v.astype("<i4").tobytes())
            receipt[pil + "/" + choice] = dict(
                records=int((z >= 0).sum()),
                on_time=int(arrays["direct"].sum()),
                sources=h,
                assignments=audit.hexdigest(),
            )
    return history, dict(dates=len(DATES), sources=FORECASTS, plans=receipt)


def check():
    history, spec = archive()
    need(json.loads((ROOT / "seal.json").read_bytes()) == spec, "Decision plan changed")
    print("Decision receipt", digest(ROOT / "seal.json"))
    return history


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--record", type=Path, help="Record a new plan without opening outcomes")
    a = p.parse_args()
    if a.record:
        _, spec = archive()
        with a.record.open("x", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(spec, indent=2, sort_keys=True) + "\n")
        print(digest(a.record))
    else:
        check()
