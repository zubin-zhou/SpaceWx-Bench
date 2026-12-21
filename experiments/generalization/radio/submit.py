"""D6 submission template and strict scorer. Use --help for the supported modes.

A declaration cannot establish when a model really ran. Provide the forecast
keys and features to the forecaster, keep all verification files separate.
"""

from argparse import ArgumentParser
import csv
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from panel import (
    np,
    KEY,
    HORIZONS,
    YEARS,
    CALENDARS,
    DATES,
    LEARNED,
    TIME,
    FREEZE,
    count,
    available,
    build,
    require,
    archived_labels,
)
from source import stamp, sha
from grid import read, export, save
from views import boundary
from fit_models import VIEWS
from score import errors
from intervals import Contrasts

SCHEMA = (*KEY, "train_before_utc", "view_ready_utc", "status", "posted_utc", "sfu")
DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
REFERENCES = ("persistence", "rotation", "combined", "blend", "weekly", "daily", *LEARNED)


def calendar(root):
    require(sha(root / "views.json") == VIEWS, "View identity")
    files = json.loads((root / "views.json").read_bytes())["files"]
    slots = {}
    for y in YEARS:
        for lead in HORIZONS:
            code = f"{y}-{lead}"
            folder = root / code
            require(sha(folder / "fold.json") == files[code], "Fold identity")
            fold = json.loads((folder / "fold.json").read_bytes())
            file = folder / "test.csv"
            require(sha(file) == fold["test"], "Test feature identity")
            for r in read(file):
                fields = tuple(r[k] for k in KEY)
                target, reported, origin = fields
                start = boundary(y)
                ready = max(start, r["latest_release"])
                require(
                    target.startswith(str(y) + "-")
                    and reported == str(lead)
                    and target > origin >= ready
                    and fields not in slots
                    and "observed" not in r
                    and "label_release" not in r,
                    "Test forecast",
                )
                slots[fields] = (start, ready)
    require(len(slots) == 8490, "Keys")
    return dict(sorted(slots.items(), key=lambda pair: (pair[0][0], -int(pair[0][1]))))


def template(slots):
    return [
        dict(zip(SCHEMA, (*key, *value, "withheld", "", ""), strict=True))
        for key, value in slots.items()
    ]


def number(s):
    require(len(s) <= 64 and DECIMAL.fullmatch(s), "Expected a finite decimal in sfu")
    x = float(s)
    require(
        math.isfinite(x) and (x != 0 or Decimal(s).is_zero()), "Outside the floating-point range"
    )
    require(math.isfinite(x * x * len(DATES)), "Cannot accumulate squared errors")
    return x


def validate(data, slots):
    stream = csv.reader(StringIO(data.decode("ascii"), newline=""), strict=True)
    header = next(stream, None)
    require(header == list(SCHEMA), "Unexpected header or column order")
    estimates = {}
    for i, fields in enumerate(stream, 2):
        require(len(fields) == len(SCHEMA), ("Unexpected column count", i))
        key = tuple(fields[:3])
        require(key in slots and key not in estimates, ("Missing, duplicate or invalid key", i))
        cutoff, ready, status, posted, sfu = fields[3:]
        require((cutoff, ready) == slots[key], ("Changed fold boundary or availability", i))
        if status == "withheld":
            require(not posted and not sfu, ("Abstention needs two empty fields", i))
            estimates[key] = None
        else:
            require(
                status == "issued" and TIMESTAMP.fullmatch(posted),
                ("Expected issued with UTC seconds", i),
            )
            parsed = datetime.fromisoformat(posted)
            require(
                stamp(parsed) == posted and ready <= posted <= key[-1],
                ("Posted before input availability or after the decision", i),
            )
            estimates[key] = number(sfu)
    require(estimates.keys() == slots.keys(), "Omitted forecast key, use explicit withheld rows")
    return estimates


def read_submission(file, slots):
    require(file.stat().st_size <= 8 * 1024 * 1024, "File exceeds the D6 submission limit")
    raw = file.read_bytes()
    return validate(raw, slots), sha256(raw).hexdigest()


def verified_observations():
    labels = archived_labels()
    return np.array([float(labels[t + "T20:00:00Z"]["flux"] or "nan") for t in TIME])


def matrix(estimates, frames):
    output = {}
    remaining = dict(estimates)
    for lead in HORIZONS:
        arr = np.full(len(DATES), np.nan)
        frame = frames[lead]
        for j, slot in enumerate(frame.rows):
            if int(slot["target_utc"][:4]) not in YEARS:
                continue
            key = tuple(slot[k] for k in KEY)
            value = remaining.pop(key)
            if value is not None:
                arr[j] = value
        output[lead] = arr
    require(not remaining, "Unscheduled forecast")
    return output


def evaluate(forecasts, frames, truth, intervals=True):
    rows = []
    comparisons = []
    for era, m in CALENDARS.items():
        if not np.any(m & (TIME >= "2019")):
            continue
        c = Contrasts(era, truth)
        for lead in HORIZONS:
            raw = forecasts[lead]
            presence = available(raw)
            p = frames[lead].values
            combined = np.where(presence, raw, p["persistence"])
            for name, mask in (("full", m), ("direct", m & presence), ("fallback", m & ~presence)):
                rows.append(
                    dict(
                        era=era,
                        lead=lead,
                        view=name,
                        scheduled=count(m),
                        observed=count(m & available(truth)),
                        issued=count(m & presence),
                        withheld=count(m & ~presence),
                        **errors(truth, combined, mask),
                    )
                )
                if intervals:
                    for other in REFERENCES:
                        c.add("entrant", lead, name, "entrant", other, combined, p[other], mask)
        if intervals:
            comparisons.extend(c.finish())
    return rows, comparisons


def score(views, grid, fit, file, out):
    estimates, h = read_submission(file, calendar(views))
    # No access to verification observations until all forecast rows have passed.
    frames = build(grid, fit)
    results, contrasts = evaluate(matrix(estimates, frames), frames, verified_observations())
    out.mkdir(parents=True, exist_ok=False)
    export(out / "scores.csv", results)
    export(out / "contrasts.csv", contrasts)
    proof = dict(
        views=VIEWS,
        reference=FREEZE,
        keys=len(estimates),
        issued=sum(v is not None for v in estimates.values()),
        file=h,
        scores=sha(out / "scores.csv"),
        comparisons=sha(out / "contrasts.csv"),
    )
    save(out / "submission.json", proof)
    print("Validated", proof["keys"], "Issued", proof["issued"], "SHA256", proof["file"])
    for r in results:
        if r["era"] == "2023-25" and r["view"] == "full":
            print(
                r["lead"],
                "h, focal MAE",
                r["mae"],
                "sfu, issued",
                r["issued"],
                "of",
                r["scheduled"],
            )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--template", type=Path, help="Create a CSV with all rows withheld")
    group.add_argument("--score", type=Path, help="Validate and evaluate a submission CSV")
    p.add_argument("--views", type=Path, required=True)
    p.add_argument("--grid", type=Path)
    p.add_argument("--fit", type=Path, default=HERE / "sealed")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.template:
        export(a.template, template(calendar(a.views)))
    else:
        if not a.grid or not a.out:
            p.error("--score needs --grid and --out")
        score(a.views, a.grid, a.fit, a.score, a.out)
