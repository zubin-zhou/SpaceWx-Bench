"""A full 24/48/72 hours before the nominal start of radio flux collection."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from grid import (
    HORIZONS,
    KEY,
    DATES,
    START_LONG,
    messages,
    choose,
    history,
    inputs,
    export,
    save,
    sha,
    require,
    read,
    stamp,
    code,
    value,
    recent,
)
from views import TABLES, archived_labels, boundary, fold_id, YEARS, train_and_test

PLAN = "fd22895efd45fda0fd9832625e6cc61d2b140944ec611855623031bdfb18801a"


def feature(d, h, db):
    t = datetime(d.year, d.month, d.day, 19, 30)
    end = stamp(t - timedelta(hours=h))
    key = dict(target_utc=stamp(t), lead=h, decision_utc=end)
    obs = history(db, d, end)
    fc = {}
    for kind in ("DAYPRE", "WEKOUT", "RSGA", "LONG"):
        valid = kind not in ("RSGA", "LONG") or (
            d >= START_LONG if kind == "LONG" else d.year >= 2023
        )
        fc[kind] = choose(db.get((kind, d), ()), end) if valid else None
    vec = inputs(key, obs, fc["DAYPRE"], fc["WEKOUT"])
    primary = recent(obs)
    route = dict(
        **key,
        obs_doc=code(primary),
        obs_date=primary.reference.isoformat() if primary else "",
        persistence=vec["persistence"],
        rotation_doc=code(obs[27]),
        rotation=value(obs[27]) or vec["persistence"],
    )
    for i, item in obs.items():
        route[f"history{i}"] = code(item)
    for k, item in zip(("daily", "weekly", "report", "long"), fc.values(), strict=True):
        route[k + "_doc"] = code(item)
        route[k] = value(item)
    return route, vec


def splits(features, views):
    views.mkdir()
    outcomes = {dt[:10] + "T19:30:00Z": row for dt, row in archived_labels().items()}
    files = {}
    for y in YEARS:
        for h in HORIZONS:
            key = fold_id(y, h)
            directory = views / key
            directory.mkdir()
            train, test = train_and_test(features[h], outcomes, y)
            require(len(test) == sum(d.year == y for d in DATES), "Window coverage")
            export(directory / "train.csv", train)
            export(directory / "test.csv", test)
            doc = dict(
                year=y,
                lead=h,
                cutoff=boundary(y),
                first_train=train[0]["target_utc"],
                last_train=train[-1]["target_utc"],
                last_label=max(q["label_release"] for q in train),
                train_count=len(train),
                test_count=len(test),
                train=sha(directory / "train.csv"),
                test=sha(directory / "test.csv"),
            )
            save(directory / "fold.json", doc)
            files[key] = sha(directory / "fold.json")
    save(views / "views.json", dict(files=files, plan=PLAN, window="19:30:00Z"))


def create(out, grid):
    require(
        sha(HERE / "window.md") == PLAN
        and sha(grid / "features.csv") == TABLES["features.csv"]
        and sha(grid / "routes.csv") == TABLES["routes.csv"],
        "Source identities",
    )
    db = messages()
    features = defaultdict(list)
    routes = []
    vectors = []
    changed = []
    old = read(grid / "features.csv")
    before = (row for row in read(grid / "routes.csv") if int(row["lead"]) in HORIZONS)
    for d in DATES:
        for h in HORIZONS:
            r, x = feature(d, h, db)
            route = next(before)
            orig = next(old)
            require(
                orig["target_utc"][:10] == d.isoformat()
                and int(orig["lead"]) == h
                and all(route[k] == orig[k] for k in KEY),
                "Order",
            )
            diff = [key for key in r if key not in KEY and str(r[key]) != route[key]]
            different = [
                key for key in x if key not in (*KEY, "latest_release") and str(x[key]) != orig[key]
            ]
            if diff or different or x["latest_release"] != orig["latest_release"]:
                changed.append(
                    dict(
                        date=d.isoformat(),
                        lead=h,
                        era="train" if d.year < 2019 else "test",
                        routes=" ".join(diff),
                        features=" ".join(different),
                        latest=x["latest_release"],
                        midpoint=orig["latest_release"],
                    )
                )
            record = {k: str(v) for k, v in x.items()}
            require(
                record["latest_release"] <= record["decision_utc"]
                and datetime.fromisoformat(orig["decision_utc"])
                - datetime.fromisoformat(record["decision_utc"])
                == timedelta(minutes=30),
                "Early input",
            )
            features[h].append(record)
            routes.append(r)
            vectors.append(record)
    out.mkdir(parents=True, exist_ok=False)
    export(out / "routes.csv", routes)
    export(out / "features.csv", vectors)
    export(out / "changed.csv", changed)
    splits(features, out / "views")
    details = dict(
        plan=PLAN,
        examples=len(vectors),
        changed=dict(Counter(q["era"] for q in changed)),
        numeric=dict(Counter(q["era"] for q in changed if q["features"])),
        files={
            name: sha(out / name)
            for name in ("routes.csv", "features.csv", "changed.csv", "views/views.json")
        },
    )
    save(out / "opening.json", details)
    print(details)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--grid", type=Path, required=True)
    a = p.parse_args()
    create(a.out, a.grid)
