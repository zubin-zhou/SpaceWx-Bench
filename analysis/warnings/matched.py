"""Score a predictor with equal validation use on Table 5 OMNI or proxy inputs."""

import argparse
import hashlib
import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as Obj

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "analysis/primary"), str(ROOT / "analysis/decisions"), str(ROOT)]
import bridge
import numpy as np
import recount
from paired import outcome, verify_pair
from spacewx.core import read
from wx_metrics import read_csv, require, save

MODELS = ("Bulletin", "Probability", "History", "Both")
DEC = ROOT / "analysis/decisions"
DIGEST = "077c0ec50d8e29eaa4b775db36ad32a5d3a53927cf5a69a1f414c711c8d38846"


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def load(path=None, study=None, add_history=False, omni=False):
    split = bridge.Controlled("KP").split
    names = ("Bulletin", "Probability") if omni else MODELS
    probability = "omni_p" if omni else "proxy_p"
    if omni:
        from build import packaged

        z = packaged(split)
    elif study:
        from build import rebuild

        z, history = rebuild(study)
    else:
        require(path and sha(path) == DIGEST, "Check the sealed local reference archive")
        with np.load(path, allow_pickle=False) as f:
            z = dict(f)
    for key in ("proxy", "fallback", *names):
        require(np.all((z[key] >= 0) & (z[key] <= 1)), "Invalid reference probability")
    parts = [split.train, split.val, split.test]
    require(list(map(len, parts)) == [5816, 5312, 9664], "Unexpected split")
    u, t = [np.concatenate([getattr(p, k) for p in parts]) for k in ("issue", "target")]
    h, b = [np.concatenate([p.x[:, k] for p in parts]) for k in (2, 1)]
    keys = {(x, y): i for i, (x, y) in enumerate(zip(u, t))}
    require(len(keys) == len(u) == len(z["proxy"]), "Unexpected call index")
    tokens = z["ids"].astype(str)
    lookup = {key: i for i, key in enumerate(tokens)}
    require(len(lookup) == 29868, "Invalid edition keys")
    panels, rows = [], [None] * len(lookup)
    for tag, d in bridge.bank():
        ix = np.array([keys[k] for k in zip(d["issue"], d["target"])])
        n = len(ix) // 2
        targets = t[ix[:n]]
        require(
            np.array_equal(targets, t[ix[n:]]) and np.array_equal(h[ix], np.repeat([24, 48], n)),
            "Unpaired targets",
        )
        ids = d["ids"]
        require(np.all(np.diff((ids >= 0).astype(int), axis=1) <= 0), "Invalid rank")
        require(np.array_equal(ids[:, 0] < 0, ~np.isfinite(b[ix])), "Empty list mismatch")
        slots = d["slots"].astype("U13").astype("datetime64[h]")
        gaps = set(np.flatnonzero(np.diff(slots).astype(int) != 12) + 1)
        loc = np.full_like(ids, -1, dtype=int)
        for i, j in zip(*np.nonzero(ids >= 0)):
            file = str(d["files"][ids[i, j]])
            k = ix[i]
            token = hashlib.sha256(f"{tag}|{u[k]}|{int(h[k])}|{file}".encode()).hexdigest()[:24]
            if omni:
                token = "omni-" + token
            a = lookup.pop(token)
            require(k == z["index"][a] and (j or b[k] == z["thirds"][a]), "Misaligned edition")
            loc[i, j] = a
            rows[a] = {
                "id": token,
                "split": "test" if len(panels) else "validation",
                "issue_utc": u[k],
                "target_utc": t[k],
                "lead_h": int(h[k]),
                "rank": int(j),
                "file": file,
                "kp_thirds": int(z["thirds"][a]),
                probability: z["proxy"][k],
            }
        panels.append(
            Obj(
                year=str(targets[0])[:4],
                ix=ix,
                t=targets,
                ids=ids,
                loc=loc,
                files=d["files"],
                gaps=gaps,
                ties=recount.keys(targets),
            )
        )
    require(not lookup and [len(p.t) for p in panels] == [2656, 2656, 2168], "Calendar mismatch")
    valid = panels[0]
    val_y = split.val.y[valid.ix - len(split.train)].reshape(2, -1)
    require(np.array_equal(*val_y) and (val_y[0] == 0).sum() == 2559, "Validation labels")
    valid.y = val_y[0]
    train = replace(
        split.train,
        x=np.c_[z["proxy"][: len(split.train)], split.train.x[:, 1:]],
        columns=(probability, "kp_thirds", "lead"),
    )
    k = z["index"]
    batch = replace(
        train,
        x=np.c_[z["proxy"][k], z["thirds"], h[k]],
        issue=u[k],
        target=t[k],
        group=h[k].astype(int).astype(str),
        y=None,
        weight=None,
    )
    valid_batch = replace(
        split.val,
        x=np.c_[z["proxy"][len(train) : len(train) + len(split.val)], split.val.x[:, 1:]],
        columns=train.columns,
    )
    if add_history:
        names = tuple(
            f"{agg}_{field}"
            for agg in ("latest", "mean6", "mean24", "min24", "max24", "missing")
            for field in ("dst", "v", "density", "bz", "bt", "bs", "vbs", "pressure")
        )
        cols = train.columns + names
        batch = replace(batch, x=np.c_[batch.x, history[k]], columns=cols)
        valid_batch = replace(
            valid_batch,
            x=np.c_[valid_batch.x, history[len(train) : len(train) + len(split.val)]],
            columns=cols,
        )
        train = replace(train, x=np.c_[train.x, history[: len(train)]], columns=cols)
    return z, train, batch, rows, panels, valid_batch


def score_options(p, option, fallback):
    base = fallback[p.ix, None]
    return np.column_stack([np.where(p.loc >= 0, option[p.loc], base), base])


def fit_model(path, train, batch, valid_batch):
    if path:
        spec = importlib.util.spec_from_file_location("new_predictor", path.resolve())
        model = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(model)
        grid = model.candidates("D7")
    else:
        grid = bridge.candidates(list(range(train.x.shape[1])))
    require(isinstance(grid, dict) and grid, "Return a nonempty candidate dictionary")
    valid_y = valid_batch.y
    best = None
    for name, factory in grid.items():
        fn = factory(train)
        val = bridge.predict(fn, valid_batch)
        loss = float(np.mean((val - valid_y) ** 2))
        require(np.isfinite(loss), "Nonfinite validation loss")
        if best is None or loss < best[0]:
            best = (loss, str(name), fn)
    loss, name, fn = best
    option = bridge.predict(fn, batch)
    return option, {
        "selected": name,
        "validation_brier": loss,
        "adapter_sha256": sha(path) if path else None,
    }


def decisions(p, scores, q):
    pred = scores.reshape(2, len(p.t), -1)
    bits = np.stack([recount.alert(x, p.ties, q) for x in np.moveaxis(pred, 2, 0)], axis=-1)
    return bits.reshape(scores.shape)


def evaluate(z, panels, options, budgets, against, fb):
    v = panels[0]
    neg = np.flatnonzero(v.y == 0)
    cuts, scores, events, limits = {}, [], [], []
    for name, opt in options.items():
        val = score_options(v, opt, fb)[:, 0].reshape(2, -1)
        q = recount.calibrate(val, v.ties, neg)
        flagged = recount.alert(val, v.ties, q)[:, neg]
        used = int(flagged.any(0).sum())
        require(used == 127, "Validation union must contain exactly 127 negatives")
        cuts[name] = q
        limits.append(
            {
                "model": name,
                "negative": len(neg),
                "used": used,
                "n24": flagged[0].sum(),
                "n48": flagged[1].sum(),
                "q24": q[0][0],
                "q48": q[1][0],
                "cut24": q[0][1],
                "cut48": q[1][1],
            }
        )
    truth = {r["target_utc"]: int(r["gfz"]) for r in read("KP", "verify")}
    endpoints = []
    for p in panels[1:]:
        p.y = np.array([truth[t] for t in p.t])
        flags = {}
        for name, opt in options.items():
            prob = score_options(p, opt, fb)
            flags[name] = decisions(p, prob, cuts[name])
            e = outcome(p, flags[name])
            loss = ((prob[:, 0].reshape(2, -1) - p.y) ** 2).mean()
            H, F = int(e.hit.sum()), int(e.false.sum())
            scores.append(
                {
                    "year": p.year,
                    "model": name,
                    "targets": len(p.t),
                    "events": len(e.onset),
                    "H": H,
                    "F": F,
                    "H48": int((e.hours == 48).sum()),
                    "U48": 48 * H - F,
                    "brier": loss,
                }
            )
            for k in e.onset:
                events.append(
                    {"year": p.year, "model": name, "onset": p.t[k], "notice_h": e.hours[k]}
                )
        for name in ["History", "User"]:
            if name not in flags:
                continue
            ref = "Bulletin" if name == "History" else against
            for row in verify_pair(p, flags[ref], flags[name], budgets):
                endpoints.append(dict(left=ref, right=name, **row))
    for name in options:
        a, b = [r for r in scores if r["model"] == name]
        total = {k: a[k] + b[k] for k in ("targets", "events", "H", "F", "H48", "U48")}
        loss = (a["brier"] * a["targets"] + b["brier"] * b["targets"]) / total["targets"]
        scores.append(dict(year="all", model=name, **total, brier=loss))
    return scores, limits, events, endpoints


def write_changes(dest, panels, events, endpoints, z, options, limits):
    """Return per-event comparisons on intact files and replay each attainable low endpoint."""
    notices = {(r["model"], r["onset"]): r["notice_h"] for r in events}
    cut = {r["model"]: [(r["q24"], r["cut24"]), (r["q48"], r["cut48"])] for r in limits}
    changes = []
    for p in panels[1:]:
        mapping = {name: i for i, name in enumerate(p.files)}
        alert = {
            model: decisions(p, score_options(p, option, z["fallback"]), cut[model])
            for model, option in options.items()
        }
        for row in endpoints:
            if row["year"] != p.year or row["side"] != "min" or row["metric"] != "H":
                continue
            left, right = row["left"], row["right"]
            missing = [mapping[f] for f in row["files"].split()]
            a, b = [outcome(p, alert[k], missing) for k in (left, right)]
            require(int(b.hit.sum() - a.hit.sum()) == row["endpoint"], "Event ledger mismatch")
            for j in a.onset:
                t = p.t[j]
                x, y = notices[left, t], notices[right, t]
                changes.append(dict(
                    year=p.year, left=left, right=right, runs=row["runs"], onset=t,
                    left_h=x, right_h=y, left_outage_h=a.hours[j], right_outage_h=b.hours[j],
                    intact=int(y > 0) - int(x > 0),
                    outage=int(b.hours[j] > 0) - int(a.hours[j] > 0),
                ))
    save(dest / "changes.csv", changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New result directory")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--omni", action="store_true",
                      help="Use packaged retrospective D7 probabilities and Kp forecasts offline")
    src.add_argument(
        "--study", type=Path, help="Private study from analysis/history/rebuild.py prepare"
    )
    src.add_argument(
        "--archive", type=Path, help="Local sealed reference pack, if already available"
    )
    parser.add_argument(
        "--history", action="store_true", help="Append 48 history features for a Python predictor"
    )
    g = parser.add_mutually_exclusive_group()
    g.add_argument("--model", type=Path, help="Trusted Python file with candidates('D7')")
    g.add_argument("--csv", type=Path, help="ID-keyed predictions with header id,p")
    g.add_argument("--template", action="store_true", help="Export inputs and blank predictions")
    parser.add_argument("--against", choices=MODELS, default="Bulletin")
    parser.add_argument("--stress", action="store_true", help="Also allow four or unlimited runs")
    a = parser.parse_args()
    require(__debug__, "Run the scorer without -O")
    require(not a.out.exists(), "Choose a new --out directory")
    require(
        not a.history or (a.study and not a.csv and not a.template),
        "Use --history with --study and a Python model",
    )
    names = {"Bulletin": "A_B", "Probability": "A_S"} if a.omni else {
        "Bulletin": "Q_B", "Probability": "Q_S", "History": "Q_R", "Both": "Q_SR"
    }
    require(a.against in names, "OMNI offline references are Bulletin and Probability")
    z, train, batch, rows, panels, valid_batch = load(a.archive, a.study, a.history, a.omni)
    feed = "retrospective OMNI" if a.omni else "proxy"
    if a.omni:
        digest = hashlib.sha256()
        for key, dtype in (("ids", "S29"), ("index", "<i4"), ("thirds", "i1"), ("proxy", "<f8")):
            digest.update(z[key].astype(dtype).tobytes())
        source_hash = digest.hexdigest()
    else:
        source_hash = sha(a.archive or a.study / "hourly.npz")
    meta = {
        "protocol": "Table 5 " + feed,
        "source_sha256": source_hash,
        "features": train.columns,
        "numpy": np.__version__,
        "training": len(train),
        "editions": len(rows),
        "validation_negatives": 2559,
        "matched": 127,
        "fallback": "shared " + feed,
        "notice_h": 12,
        "against": a.against,
    }
    if a.template:
        a.out.mkdir(parents=True)
        save(
            a.out / "train.csv",
            [
                {
                    "issue_utc": u,
                    "target_utc": t,
                    train.columns[0]: x[0],
                    "kp_thirds": int(x[1]) if np.isfinite(x[1]) else "",
                    "lead_h": int(x[2]),
                    "y": int(y),
                }
                for u, t, x, y in zip(train.issue, train.target, train.x, train.y)
            ],
        )
        (a.out / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")
        save(a.out / "queries.csv", rows)
        bridge.save_options(a.out / "options.csv", rows, [""] * len(rows))
        print("Fill options.csv with 29,868 probabilities. Return it with --csv.")
        return
    if a.csv:
        values = bridge.read_options(a.csv, rows)
        opt = np.array([values[r["id"]] for r in rows])
        meta.update(submission_sha256=sha(a.csv))
    else:
        opt, selection = fit_model(a.model, train, batch, valid_batch)
        meta.update(selection)
    options = {name: z[name] for name in names}
    options["User"] = opt
    budgets = [2, 4, 0] if a.stress else [2]
    scores, limits, events, endpoints = evaluate(
        z, panels, options, budgets, a.against, z["fallback"]
    )
    if not a.omni:
        stored = {(r["model"], r["onset"]): int(r["notice_h"]) for r in read_csv(DEC / "storms.csv")}
        require(
            stored
            == {
                (r["model"].lower(), r["onset"]): int(r["notice_h"])
                for r in events
                if r["model"] != "User"
            },
            "Archived event notices changed",
        )
    # The reference arms and their joint false-target usage must match the released evidence.
    expected = {
        (r["model"], r["year"]): r
        for r in read_csv(DEC / "policies.csv")
        if r["policy"] == "equal" and r["cap"] == "5"
    }
    for r in scores:
        if r["model"] in names:
            ref = expected[names[r["model"]], r["year"]]
            require(
                all(
                    r[col] == int(ref[k])
                    for col, k in [
                        ("H", "hits"),
                        ("F", "false_h"),
                        ("H48", "actual48"),
                        ("U48", "U48"),
                    ]
                )
                and abs(r["brier"] - float(ref["brier"])) < 1e-10,
                "Reference scores changed",
            )
    a.out.mkdir(parents=True)
    bridge.save_options(a.out / "options.csv", rows, opt)
    meta.update(predictions_sha256=sha(a.out / "options.csv"), stress=a.stress)
    (a.out / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")
    for name, data in zip(
        ("scores", "thresholds", "events", "endpoints"), (scores, limits, events, endpoints)
    ):
        save(a.out / (name + ".csv"), data)
    write_changes(a.out, panels, events, endpoints, z, options, limits)
    print(feed.capitalize() if not a.omni else "Retrospective OMNI", "| 127 validation negatives each | 4,824 test targets")
    for r in scores:
        if r["year"] == "all":
            print("{model:12s} H={H}/104  F={F} h  H48={H48}  Brier={brier:.6f}".format(**r))
    for right in (("User",) if a.omni else ("History", "User")):
        ref = "Bulletin" if right == "History" else a.against
        for runs in budgets:
            lines = [r for r in endpoints if r["right"] == right and r["runs"] == (runs or "free")]

            def interval(metric, lines=lines):
                return [
                    sum(r["endpoint"] for r in lines if r["metric"] == metric and r["side"] == side)
                    for side in ("min", "max")
                ]

            print(
                f"{right} minus {ref}, runs={runs or 'free'}: H {interval('H')}, U48 {interval('U48')}"
            )
    print("Verified every file list in", a.out / "endpoints.csv")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(str(exc))
