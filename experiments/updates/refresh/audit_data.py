"""Independent audit of every training and inference key, label, release time and information set.
No imports from the model, score or input-generation programs. Raw records stay local.
"""

import argparse
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
REFERENCE = "b0058133b43d2f49324a45a9b89ea6480a9b8f48760379addd2f70354fc6fdb7"
IDS = "249172671cb598b6c96defc61a403c46bcfe85e421dd37ff040aafd522a5bf63"
FEEDS = ("early", "middle", "late", "extra")
ANCHOR = datetime(1963, 1, 1)
HOUR = timedelta(hours=1)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def load(p):
    return json.loads(p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def put(p, obj):
    with p.open("x", encoding="ascii", newline="\n") as f:
        f.write(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n")


def hash_values(x, dt="<f8"):
    val = x.astype(dt, order="C", copy=True)
    if val.dtype.kind == "f":
        val[np.isnan(val)] = float("nan")
    return hashlib.sha256(val.tobytes()).hexdigest()


def hour(y, m=1, d=1):
    return int((datetime(y, m, d) - ANCHOR) / HOUR)


def utc(h):
    return (ANCHOR + int(h) * HOUR).isoformat() + "Z"


def read_originals(a):
    require(
        sha(HERE / "years.json") == IDS and sha(HERE / "protocol.md") == REFERENCE, "Study identity"
    )
    source = load(HERE / "years.json")
    require(set(source) == {str(y) for y in range(1963, 2027)}, "Year inventory")
    values = np.empty((hour(a.last + 1) if a.last < 2026 else hour(2026, 10), 6))
    offset = 0
    for y in range(1963, a.last + 1):
        root = a.middle
        if y <= 1984:
            root = a.early
        if y >= 2011:
            root = a.late
        if y == 2010 or y == 2026:
            root = a.extra
        path = root / ("omni2_2026_Jan-Sep.dat" if y == 2026 else "omni2_%d.dat" % y)
        require(sha(path) == source[str(y)], str(y) + " digest")
        with path.open("rb") as f:
            for n, line in enumerate(f):
                fields = line.split()
                require(
                    len(fields) == 55 and tuple(map(int, fields[:3])) == (y, n // 24 + 1, n % 24),
                    "Key",
                )
                # OMNI2 one-based fields. Decode the fill codes without numeric tolerance.
                z = [float(fields[c - 1]) for c in (41, 25, 24, 17, 9)]
                require(z[0] != 99999 and z[0].is_integer(), "Dst")
                for k, code in enumerate([9999, 999.9, 999.9, 999.9], start=1):
                    if z[k] == code:
                        z[k] = float("nan")
                code = int(fields[38])
                idx = 3 * (code // 10) + {0: 0, 3: 1, 7: 2}[code % 10]
                require(0 <= idx <= 27, "Kp thirds")
                values[offset] = z + [idx / 3]
                offset += 1
        require(offset == min(len(values), hour(y + 1)), "Length")
    require((values[:, 5].reshape(-1, 3) == values[::3, 5, None]).all(), "Three-hour repetition")
    return values


def views():
    masks = {}
    # The ages are relative to v. Index 0 is its earliest available bin, v-97.
    for h in [72, 48, 24]:
        ages = np.arange(97, 25, -1)
        mask = (ages >= h + 2) & (ages <= h + 25)
        require(mask.sum() == 24, "Lead")
        masks["h" + str(h)] = np.tile(mask, (5, 1))
    for a, b in ((72, 48), (48, 24), (72, 24)):
        old = masks[f"h{a}"]
        new = masks[f"h{b}"]
        for tag, cols in (("D", slice(None, 1)), ("W", slice(1, None)), ("B", slice(None))):
            add = old.copy()
            add[cols] |= new[cols]
            masks[f"h{a}_{b}{tag}"] = add
    masks["all"] = np.ones((5, 72), dtype=bool)
    return masks


def lattice(year):
    start = hour(year - 11)
    end = hour(year - 1, 12, 5)
    # Build the grid of 72 h issues and independently impose label availability.
    issue = np.arange(start, end, 3)
    fits = issue[issue + 76 < end] + 72
    stop = hour(year + 1) if year < 2026 else hour(2026, 10)
    evals = np.arange(hour(year), stop - 72, 3) + 72
    require(fits[0] - 72 == start and fits[-1] + 4 < end <= fits[-1] + 7, "Strict release")
    return fits, evals, end


def construct(values, v):
    blocks = []
    for lag in (72, 48, 24):
        issue = v - lag
        idx = issue[:, None] + np.arange(-25, -1)
        require(
            np.array_equal(idx[:, -1] + 2, issue) and idx.min() >= 0 and idx.max() < len(values),
            "Input time",
        )
        blocks.append(values[idx, :5].transpose(0, 2, 1))
    return np.concatenate(blocks, axis=2)


def outcomes(raw, v):
    points = raw[v][:, [0, 5]]
    # For each window, test its *first* disturbed hour against the last previous event.
    recent = raw[v[:, None] + np.arange(-48, 0), 0] <= -50
    active = recent[:, 24:]
    occupancy = active.any(1)
    last = np.where(recent[:, :24], np.arange(24), -1).max(axis=1)
    earliest = np.argmax(active, axis=1) + 24
    # A later active hour cannot be an entry when an earlier active hour is in this window.
    entry = occupancy & (earliest - last > 24)
    return np.column_stack((points, entry, occupancy))


def reconstruct(raw, y):
    fit, test, cut = lattice(y)
    pre = construct(raw[:cut], fit)
    val = construct(raw, test)
    target = outcomes(raw[:cut], fit)
    mask = views()
    complete = [int(np.isfinite(val[:, mask[f"h{h}"]]).all(axis=1).sum()) for h in (72, 48, 24)]
    data = dict(
        procedure=REFERENCE,
        archives=IDS,
        year=y,
        cut=utc(cut),
        train_start=utc(fit[0] - 72),
        train_release=utc(fit[-1] + 4),
        first_issue=utc(test[0] - 72),
        last_issue=utc(test[-1] - 24),
        first_v=utc(test[0]),
        last_v=utc(test[-1]),
        n_fit=len(fit),
        n_test=len(test),
        fit_keys=hash_values(fit, "<i8"),
        test_keys=hash_values(test, "<i8"),
        fit_inputs=hash_values(pre),
        train_labels=hash_values(target),
        test_inputs=hash_values(val),
        complete_windows=complete,
        test_views={k: hash_values(val[:, v]) for k, v in mask.items()},
        columns={k: int(v.sum()) for k, v in mask.items()},
    )
    return data, pre, target, val


def args(msg):
    p = argparse.ArgumentParser(description=msg)
    for key in FEEDS + ("clocks", "out"):
        p.add_argument("--" + key, required=True, type=Path)
    p.add_argument("--first", type=int, default=1975)
    p.add_argument("--last", type=int, default=2026)
    return p


def public_locks():
    paths = [HERE.parent / "dst-history" / s for s in ("lock.json", "decision/lock.json")]
    full = {y: v["sha256"] for p in paths for y, v in load(p)["years"].items()}
    full["2026"] = load(HERE.parent / "continuity" / "version.json")["prefix_sha256"]
    require(full == load(HERE / "years.json"), "Changed annual lock")


def run(a):
    require(1975 <= a.first <= a.last <= 2026, "Annual range")
    if a.check_reference:
        public_locks()
    raw = read_originals(a)
    clocks = load(a.clocks)
    n = fit = 0
    for y in range(a.first, a.last + 1):
        record = reconstruct(raw, y)[0]
        expected = clocks[str(y)]
        require(
            record == expected,
            str(y) + " " + str([k for k in record if expected.get(k) != record[k]]),
        )
        n += record["n_test"]
        fit += record["n_fit"]
    ans = dict(
        procedure=REFERENCE,
        clocks=sha(a.clocks),
        first=a.first,
        last=a.last,
        hours=len(raw),
        comparison=a.check_reference,
        training_keys=fit,
        training_labels=fit * 4,
        test_keys=n,
        issued_views=n * 13,
    )
    put(a.out, ans)
    print(ans)


if __name__ == "__main__":
    p = args(__doc__)
    p.add_argument(
        "--check-reference",
        action="store_true",
        help="Compare the three prior public locks from the source checkout",
    )
    run(p.parse_args())
