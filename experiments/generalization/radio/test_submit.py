"""Round-trip all eight forecast columns. Attack the public CSV contract and time joins."""

from argparse import ArgumentParser
import csv
from dataclasses import replace
from datetime import datetime, timedelta, date
from io import StringIO
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from submit import (
    validate,
    template,
    SCHEMA,
    calendar,
    evaluate,
    verified_observations,
    build,
    LEARNED,
    matrix,
    KEY,
)
from grid import Cell, choose, read, save, require
from source import stamp, sha
from views import train_and_test


def encoded(entries):
    f = StringIO(newline="")
    w = csv.DictWriter(f, fieldnames=SCHEMA, lineterminator="\n")
    w.writeheader()
    w.writerows(entries)
    return f.getvalue().encode()


def negative(slots):
    test = dict(list(slots.items())[:3])
    blank = template(test)
    one = dict(blank[0], status="issued", sfu="123.75", posted_utc=blank[0]["decision_utc"])
    rows = [one, *blank[1:]]
    data = encoded(rows)
    expect = validate(data, test)
    require(
        list(expect.values()) == [123.75, None, None]
        and validate(encoded(rows[::-1]), test) == expect,
        "Key order",
    )
    cases = {
        "duplicate": encoded([*rows, rows[0]]),
        "missing": encoded(rows[1:]),
        "unknown": encoded([dict(one, target_utc=blank[2]["decision_utc"]), *rows[1:]]),
        "trailing_field": data.replace(b"123.75\n", b"123.75,\n"),
        "extra_line": data + b"\n",
        "non_ascii": data + b"\x80",
        "bad_header": data.replace(b"lead,", b"lead,lead,"),
        "empty": b"",
        "bad_text": data.replace(b"123.75\n", b'"123.75\n'),
    }

    def mutate(label, **change):
        cases[label] = encoded([dict(one, **change), *rows[1:]])

    for i, value in enumerate(
        [
            "NaN",
            "Infinity",
            "1.e3",
            "0x1p5",
            "",
            " 2",
            "1,1",
            "2e309",
            "5e-9999",
            "3e190",
            "=1+2",
            "123_456",
            "1\n2",
        ]
    ):
        mutate("float" + str(i), sfu=value)
    mutate(
        "future_post",
        posted_utc=stamp(datetime.fromisoformat(one["decision_utc"]) + timedelta(seconds=1)),
    )
    mutate(
        "before_release",
        posted_utc=stamp(datetime.fromisoformat(one["view_ready_utc"]) - timedelta(seconds=1)),
    )
    mutate("later_training", train_before_utc=one["target_utc"])
    mutate("false_clock", view_ready_utc=one["train_before_utc"])
    mutate("no_post", posted_utc="")
    mutate("date_only", posted_utc=one["decision_utc"][:10])
    mutate("withheld_value", status="withheld", posted_utc="")
    mutate("withheld_post", status="withheld", sfu="")
    mutate("wrong_issue", decision_utc=blank[1]["decision_utc"])
    mutate("noncanonical_lead", lead="072")
    mutate("alternate_slot", lead="69")
    mutate("bad_type", status="prediction")
    mutate("invalid_minute", posted_utc=one["decision_utc"][:14] + "69:00Z")
    for k, source in cases.items():
        try:
            validate(source, test)
        except (ValueError, csv.Error):
            continue
        raise ValueError("Accepted " + k)
    require(
        validate(encoded([dict(one, posted_utc=one["view_ready_utc"]), *rows[1:]]), test) == expect,
        "Availability boundary",
    )
    return sorted(cases)


def temporal():
    cut = "2024-01-02T20:00:00Z"
    v = Cell(
        "old",
        "DAYPRE",
        date(2024, 1, 1),
        date(2024, 1, 3),
        "2024-01-01T22:00:00Z",
        "2024-01-01T22:01:00Z",
        "2024-01-01T22:01:59Z",
        2,
        128,
        -1,
        -1,
        False,
        True,
    )
    update = replace(
        v,
        key="new",
        issue="2024-01-02T19:59:00Z",
        archive="2024-01-02T20:00:00Z",
        release="2024-01-02T20:00:59Z",
        value=300,
    )
    require(
        choose([v, update], cut) == v and choose([v, update], update.release) == update,
        "Late correction",
    )
    require(choose([update], cut) is None, "Missing forecast")
    require(choose([v, replace(v, key="copy", value=90)], cut) is None, "Ambiguous duplicate")
    require(choose([v, replace(v, key="copy")], cut).key == "copy", "Equivalent duplicate")
    at = "2023-12-05T00:00:00Z"
    sample = [
        dict(target_utc=f"2023-09-0{i}T20:00:00Z", decision_utc=f"2023-08-3{i - 1}T20:00:00Z")
        for i in (1, 2)
    ]
    labels = {
        o["target_utc"]: dict(eligible_utc=when, flux="100")
        for o, when in zip(sample, ["2023-12-04T23:59:59Z", at], strict=True)
    }
    train, test = train_and_test(sample, labels, 2024)
    require(
        len(train) == 1 and train[0]["target_utc"] == sample[0]["target_utc"] and not test,
        "Exclusive release",
    )


def run(a):
    slots = calendar(a.views)
    bad = negative(slots)
    temporal()
    expected = {
        (r["era"], r["lead"], r["method"], r["view"]): r for r in read(a.scores / "scores.csv")
    }
    p = build(a.grid, a.fit)
    truth = verified_observations()
    forecasts = list(read(a.fit / "predictions.csv"))
    empty = template(slots)
    require(len(forecasts) == len(empty), "Count")
    standalone = validate(encoded(empty), slots)
    reused = set()
    total = 0
    for tag in (*LEARNED, "withheld"):
        if tag in LEARNED:
            copy = []
            for b, f in zip(empty, forecasts, strict=True):
                require(all(f[k] == b[k] for k in KEY), "Original keys")
                copy.append(dict(b, posted_utc=b["decision_utc"], sfu=f[tag], status="issued"))
            estimates = validate(encoded(copy[::-1]), slots)
            total += len(estimates)
        else:
            estimates = standalone
        values = matrix(estimates, p)
        for h, arr in values.items():
            for j, r in enumerate(p[h].rows):
                if r["target_utc"] < "2019":
                    continue
                if tag in LEARNED:
                    require(arr[j] == p[h].values[tag][j], "Forecast round trip")
        rows, _ = evaluate(values, p, truth, intervals=False)
        for one in rows:
            abstain = tag == "withheld"
            if one["view"] == ("direct" if abstain else "fallback"):
                require(one["n"] == 0 and not one["mae"], "Empty score")
                continue
            key = (
                one["era"],
                str(one["lead"]),
                "persistence" if abstain else tag,
                "full" if abstain else one["view"],
            )
            ref = expected[key]
            for field in ("scheduled", "observed", "n", "mae", "bias", "rmse"):
                require(str(one[field]) == ref[field], (field, key))
            reused.add(key)
    info = dict(
        forecasts=total,
        rows=len(slots),
        metrics=len(reused),
        rejections=bad,
        template=sha(a.blank),
        withheld_all=True,
        exclusive_label_cutoff=True,
        case_order_invariant=True,
    )
    require(encoded(empty) == a.blank.read_bytes() and total == 67920, "Template")
    save(a.out, info)
    print("Round trip", total, "metrics", len(reused), "rejections", len(bad))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("views", "grid", "fit", "scores", "blank", "out"):
        p.add_argument("--" + k, required=True, type=Path)
    run(p.parse_args())
