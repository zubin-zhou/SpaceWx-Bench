"""Submit matched predictions on the MagNet and OMNI2 schedules.

Template, standalone validation and baseline extraction require only Python.
Scoring needs the provider caches and the Linux or Windows study environment.
"""

import argparse
import csv
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "reproduce"))
from value_rules import decimal_value

SIDES = ("M45", "O")
HEAD = ["segment", "lead", "issue_utc", "target_utc", *SIDES]
DAYS = {"test_a": ("20010601", 1065), "test_b": ("20110101", 882), "test_c": ("20190601", 519)}
H = timedelta(hours=1)
N = 58959


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def schedule():
    for lead in (24, 48, 72):
        for part, (first, span) in DAYS.items():
            day = datetime.strptime(first, "%Y%m%d")
            for k in range(27, 24 * span - lead - 1, 3):
                t = day + k * H
                yield [part, str(lead), t.isoformat() + "Z", (t + lead * H).isoformat() + "Z"]


def reference(folder):
    index = HERE.parents[1] / "benchmark/update-results.json"
    key = "forecasts/streams/forecast.csv.gz"
    cfg = json.loads(index.read_bytes())["files"][key]
    f = folder / key
    need(
        f.stat().st_size == cfg["bytes"] and sha256(f.read_bytes()).hexdigest() == cfg["sha256"],
        "Forecast bytes do not match the publication",
    )
    with gzip.open(f, "rt", newline="", encoding="ascii") as src:
        for row in csv.DictReader(src, strict=True):
            yield [row[k] for k in HEAD[:4]] + [row[s + "_native"] for s in SIDES]


def export(path, folder=None):
    rows = reference(folder) if folder else (k + ["", ""] for k in schedule())
    with path.open("x", encoding="ascii", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEAD)
        w.writerows(rows)


def validate(reader):
    need(next(reader, None) == HEAD, "Header")
    data = {}
    count = 0
    for i, k in enumerate(schedule(), 2):
        row = next(reader, None)
        need(row and len(row) == 6 and row[:4] == k, f"Key or width at row {i}")
        data.setdefault((k[0], int(k[1])), []).append([decimal_value(v) for v in row[4:]])
        count += 1
    need(count == N and next(reader, None) is None, "Trailing rows or missing issue")
    return data


def load(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return validate(csv.reader(f, strict=True))


def decide(data, raw, out):
    import numpy as np
    from hours import indices, TEST, LAGS, digest, stamp, identity
    from forecast import SOURCE
    from routes import strict

    out.mkdir(exist_ok=False, parents=True)
    results = {}
    with (out / "decisions.csv").open("x", newline="", encoding="ascii") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "segment",
                "lead",
                "target_utc",
                "M45_source_h",
                "O_source_h",
                "M45_now",
                "M45_reuse",
                "O_now",
                "O_reuse",
            ]
        )

        for p in TEST:
            target = indices(p, 72) + 72
            with np.load(raw / (p + ".npz"), allow_pickle=False) as a:
                need(set(a.files) == {"O", "M1", "M45", "M60"}, "Wrong test inputs")
                meta = json.loads((raw / "hours.json").read_bytes())

                need(digest(raw / "hours.json") == SOURCE, "Wrong hour receipt")
                feature = {s: a[s] for s in SIDES}
                for s, v in feature.items():
                    need(
                        identity(v) == meta["segments"][p]["inputs"][s]["sha256"], "Source mismatch"
                    )
            for h in LAGS:
                now = np.asarray(data[p, h], dtype=float)[-len(target) :]
                choose = np.zeros(now.shape, dtype=int)
                retained = now.copy()
                for lead in reversed(LAGS):
                    if lead < h:
                        continue
                    values = np.asarray(data[p, lead])[-len(target) :]
                    need(
                        np.array_equal(indices(p, lead)[-len(target) :] + lead, target),
                        "Key alignment",
                    )
                    for j, s in enumerate(SIDES):
                        issuable = strict(feature[s], target - lead)
                        choose[issuable, j] = lead
                        retained[issuable, j] = values[issuable, j]
                results[p, h] = (now, retained, choose, feature)
                for i, k in enumerate(target):
                    w.writerow(
                        [
                            p,
                            h,
                            stamp(p, k),
                            *choose[i],
                            now[i, 0],
                            retained[i, 0],
                            now[i, 1],
                            retained[i, 1],
                        ]
                    )
    return results


def score(a, submitted):
    import numpy as np
    from threadpoolctl import threadpool_limits
    from hours import indices, write, digest
    from routes import strict
    from score import observations, metrics, samples, interval, save, HOURS, rmse

    out = a.out
    panels = decide(submitted, a.hours, out)
    write(
        out / "sealed.json",
        dict(input=digest(a.submission), decisions=digest(out / "decisions.csv"), keys=N),
    )
    ys = observations(a.magnet, a.omni)
    complete = []
    single = []
    with threadpool_limits(limits=1):
        for (p, h), (now, after, source, x) in panels.items():
            key = indices(p, 72) + 72
            block = (key - h) // HOURS
            W = samples(p)
            for label, obs in ys[p].items():
                meta = dict(segment=p, lead=h, labels=label)
                y = obs[key]
                good = np.isfinite(y)
                size = W @ np.bincount(block[good], minlength=W.shape[1])
                scores = []
                for j, s in enumerate(SIDES):
                    idx = indices(p, h)
                    mask = strict(x[s], idx)
                    v = np.array(submitted[p, h])[:, j]
                    w = obs[idx + h]
                    single.append(
                        dict(
                            **meta,
                            feed=s,
                            n=len(v),
                            strict=int(mask.sum()),
                            native=rmse(v, w),
                            strict_rmse=rmse(v[mask], w[mask]),
                        )
                    )
                    initial, kept, gap, _, aff = metrics(
                        source[:, j], y, now[:, j], after[:, j], block, W, good, size
                    )
                    scores.append((gap, aff))
                    complete.append(
                        dict(
                            **meta,
                            feed=s,
                            n=len(y),
                            measured=int(good.sum()),
                            older=int((source[:, j] > h).sum()),
                            direct_fallback=initial,
                            reuse=kept,
                            **interval(gap, aff),
                        )
                    )
                complete.append(
                    dict(
                        **meta,
                        feed="M45-O",
                        n=len(y),
                        measured=int(good.sum()),
                        older=None,
                        direct_fallback=None,
                        reuse=None,
                        **interval(scores[0][0] - scores[1][0], scores[0][1] - scores[1][1]),
                    )
                )
    save(out / "leads.csv", single)
    save(out / "comparisons.csv", complete)
    print("Scored", len(single), "horizon and", len(complete), "aligned rows")


def main(a):
    if a.template or a.baseline:
        need(a.out and not any((a.hours, a.magnet, a.omni)), "Provide only --out")
        export(a.out, a.baseline)
        print(N, "rows", sha256(a.out.read_bytes()).hexdigest())
        return
    values = load(a.submission)
    if a.out:
        need(a.hours and a.magnet and a.omni, "Scoring needs --hours, --magnet and --omni")
        need(
            (HERE / "hours.py").is_file(),
            "Use the full repository and provider caches for scoring. This ZIP can validate and route with recover.py.",
        )
        score(a, values)
    else:
        need(not any((a.hours, a.magnet, a.omni)), "Use --out for scoring")
        print(N, "keys, two predictions per key. Structural validation only.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--template", action="store_true")
    choice.add_argument(
        "--baseline", type=Path, help="Reference folder, to export registered forecasts"
    )
    choice.add_argument("--submission", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--hours", type=Path)
    p.add_argument("--magnet", type=Path)
    p.add_argument("--omni", type=Path, action="append")
    try:
        main(p.parse_args())
    except (ValueError, OSError, csv.Error) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
