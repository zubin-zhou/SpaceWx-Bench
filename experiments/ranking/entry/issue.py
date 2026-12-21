"""Fix signal thresholds on the earliest year and seal all subsequent decisions.

No test label file is opened. A stored calibration table may be supplied
to replay the exact public thresholds, even without validation inputs.
"""

import argparse
import csv
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from streams import (
    ERAS,
    LEADS,
    SHARED,
    DESIGN,
    ROLL,
    NETWORK,
    decode,
    entries,
    scheme,
    stamp,
    policies,
    need,
    save,
    digest,
    table,
    HERE,
)


def throttle(raw):
    # One independent stream per lead and model. Eight three-hour steps
    # keep the corresponding 24 h target intervals disjoint.
    last = -8
    sent = np.zeros(len(raw), dtype=bool)
    for i in np.flatnonzero(raw):
        if i - last >= 8:
            sent[i] = True
            last = i
    return sent


def cutoff(v):
    need(len(v) > 0, "No validation negatives")
    j = len(v) - 1 - len(v) // 20
    return float(np.partition(v, j)[j])


def unique_key(row):
    return row["era"], int(row["end_h"]), row["service"]


def schedule(start, events):
    return np.searchsorted(events, start) != np.searchsorted(events, start + 24)


def dispatch(era, k, probs, negative, previous, validation, testing):
    own = {}
    for service, v in probs.items():
        item = (era, k, service)
        if previous:
            own[service] = float(previous[item]["threshold"])
        else:
            own[service] = cutoff(v[validation][negative])
    methods = [(name, name, name) for name in probs]
    methods.extend(("fixed_" + u, u, v) for u, v in SHARED.items() if u in probs)
    for name, model, base in methods:
        values = probs[model]
        level = own[base]
        need(np.isfinite(level) and 0 <= level <= 1, "Bad threshold")
        v = values[testing]
        raw = v > level
        sent = throttle(raw)
        if previous:
            rec = previous[era, k, name]
            need(
                rec["cutoff_from"] == base and float(rec["threshold"]) == level,
                "Different calibration source",
            )
        else:
            hit = values[validation] > level
            fp = int(np.sum(negative & hit))
            n = int(negative.sum())
            ties = int((negative & (values[validation] == level)).sum())
            if name == base:
                need(fp <= n // 20 < fp + ties, "Cutoff test")
            rec = dict(
                era=era,
                end_h=k,
                service=name,
                cutoff_from=base,
                threshold=level,
                validation=len(hit),
                negatives=n,
                tied_negative=ties,
                validation_fp=fp,
                validation_fpr=fp / n,
            )
        yield rec, (v, raw, sent)


def signature(start, p, raw, sent):
    need(np.all(~sent | raw) and np.all(np.diff(start[sent]) >= 24), "Warning release")
    return [
        sha256(np.ascontiguousarray(x, dtype=t).tobytes()).hexdigest()
        for x, t in zip((start, p, raw, sent), ("<i8", "<f8", "u1", "u1"))
    ]


def prep(rolling, network, cache, out, existing=None):
    need(digest(HERE / "protocol.md") == DESIGN, "Design")
    out.mkdir(exist_ok=False, parents=True)
    prior = {}
    if existing:
        with existing.open(encoding="utf8", newline="") as f:
            for r in csv.DictReader(f, strict=True):
                need(unique_key(r) not in prior, "Repeated threshold")
                prior[unique_key(r)] = r
        need(len(prior) == 189, "Incomplete thresholds")
    decisions = {}
    receipt = dict(design=DESIGN, rolling=ROLL, neural=NETWORK, periods={}, records=[])
    calibration = []
    for era, (yr, last) in ERAS.items():
        origin, start, valid, test = scheme(era)
        if existing:
            neg = None
        else:
            neg = ~schedule(start[valid], entries(cache, era, calibration=True))
        data = decode(rolling, network, era)
        utc = lambda i: stamp(origin + timedelta(hours=int(i)))
        receipt["periods"][era] = dict(
            origin=utc(0),
            threshold_cutoff=f"{yr}-12-05T00:00:00Z",
            validation_available_through=utc(start[valid][-1] + 25),
            first_test_issue=utc(start[test][0] - 48),
            first_window=utc(start[test][0]),
            last_window=utc(start[-1]),
            test=int(test.sum()),
            validation=int(valid.sum()),
        )
        for k in LEADS:
            p = policies(data, k)
            for rec, payload in dispatch(era, k, p, neg, prior, valid, test):
                v, raw, sent = payload
                decisions[unique_key(rec)] = payload
                calibration.append(rec)
                receipt["records"].append(
                    dict(
                        era=era,
                        end_h=k,
                        service=rec["service"],
                        threshold=float(rec["threshold"]),
                        n=len(raw),
                        raw=int(raw.sum()),
                        suppressed=int(raw.sum() - sent.sum()),
                        hashes=signature(start[test], v, raw, sent),
                    )
                )
    need(len(decisions) == len(calibration) == 189, "Incomplete decision roster")
    table(out / "thresholds.csv", calibration)
    receipt["thresholds"] = digest(out / "thresholds.csv")
    if existing:
        need(receipt["thresholds"] == digest(existing), "Threshold replay")
    save(out / "issued.json", receipt)
    print(
        "Sealed before scoring",
        len(decisions),
        sum(len(v[0]) for v in decisions.values()),
        receipt["thresholds"],
        digest(out / "issued.json"),
        flush=True,
    )
    return decisions


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rolling", type=Path, required=True)
    p.add_argument("--network", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--cache", type=Path)
    g.add_argument("--thresholds", type=Path)
    a = p.parse_args()
    prep(a.rolling, a.network, a.cache, a.out, a.thresholds)
