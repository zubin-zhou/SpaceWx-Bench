"""Refit only the years absent from the rolling experiment. No test-score output."""

from concurrent.futures import ProcessPoolExecutor
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import gzip
import json
from pathlib import Path
import warnings
import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits

from panel import (
    PLAN,
    FIRST,
    BANDS,
    K,
    TASKS,
    support,
    arguments,
    schedule,
    key,
    require,
    hour,
    stamp,
)
from fit import infer, label, features, hash_array, EXTRA


def one(year, task, lead, raw, kp):
    test = schedule(year, task, lead)
    cutoff = hour(year - 1, 12, 5)
    end = cutoff - FIRST
    fit = np.arange(
        hour(year - 11), cutoff - lead - EXTRA[task], 1 if task == "Dst" else 3, dtype="int64"
    )
    released = fit[-1] + lead + EXTRA[task]
    require(released < cutoff < test[0] and fit[0] - FIRST >= 25, "Training period")
    x = features(FIRST, raw[:end], fit)
    y = label(task, fit - FIRST, lead, raw[:end, 0], kp[:end])
    z = features(FIRST, raw[: test[-1] - FIRST - 1], test)
    pred, ok = infer(task, x, y, z)
    meta = dict(
        year=year,
        task=task,
        lead=lead,
        n=len(fit),
        complete=int(ok.sum()),
        cutoff=stamp(cutoff),
        last_available=stamp(released),
        valid=len(test),
        first_issue=stamp(test[0]),
        last_issue=stamp(test[-1]),
        times=hash_array(fit, "<i8"),
        complete_times=hash_array(fit[ok], "<i8"),
        x=hash_array(x),
        y=hash_array(y),
        z=hash_array(z),
    )
    return pd.DataFrame(dict(**key(year, task, lead), **pred)), meta


def generate(params):
    a, band = params
    warnings.filterwarnings("error", category=ConvergenceWarning)
    begin, end = BANDS[band]
    chunks = []
    headers = []
    with threadpool_limits(limits=1):
        data, kp = support(a, end)
        for year in range(begin, end + 1):
            for task in TASKS:
                for lead in K:
                    df, meta = one(year, task, lead, data, kp)
                    chunks.append(df)
                    headers.append(meta)
            print(band, year, len(headers), flush=True)
    buf = BytesIO()
    pd.concat(chunks, ignore_index=True).to_csv(buf, index=False, lineterminator="\n")
    body = buf.getvalue()
    receipt = dict(band=band, protocol=PLAN, sha256=sha256(body).hexdigest(), folds=headers)
    with (a.out / (band + ".csv.gz")).open("xb") as file:
        with gzip.GzipFile(filename="", mode="wb", fileobj=file, compresslevel=6, mtime=0) as z:
            z.write(body)
    with (a.out / (band + ".json")).open("x", encoding="utf8", newline="\n") as file:
        json.dump(receipt, file, allow_nan=False, indent=2)
        file.write("\n")
    return band, len(headers), receipt["sha256"]


if __name__ == "__main__":
    p = arguments(ArgumentParser(description=__doc__))
    from cache import PREFIX

    ready = [k for k in BANDS if k != "extension" or PREFIX is not None]
    p.add_argument("--bands", nargs="+", choices=ready, default=ready)
    p.add_argument("--jobs", type=int, choices=range(1, 4), default=1)
    a = p.parse_args()
    require(len(a.bands) == len(set(a.bands)), "Duplicate band")
    Path(a.out).mkdir(parents=True, exist_ok=True)
    for name in a.bands:
        for ext in (".csv.gz", ".json"):
            require(not (a.out / (name + ext)).exists(), "Destination exists")
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        for row in pool.map(generate, [(a, n) for n in a.bands]):
            print(*row, flush=True)
