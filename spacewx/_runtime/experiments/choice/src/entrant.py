"""Add one local, pointwise probability model to the six frozen services.

Use only the current row's two numeric predictors. Timestamps identify the
decision, never inputs to the reference example. No custom code is imported.
"""

import argparse
import csv
import hashlib
import math
from collections import Counter
from pathlib import Path

from common import HERE, need, np, read, save, sha, write
from inputs import historical_labels, view
from metrics import cutoff, outcomes, panel
from replay import table
from reproduce import compile_code
from scan import compiled, execute, select, summarize, verify

BANK = HERE / "bank"
PANELS = ["fixed-valid24", "fixed-year25", "fixed-year26"]


def schedule(policy):
    return PANELS if policy == "fixed" else ["rolling-year25", "rolling-later"]


def trainrows(policy="fixed"):
    tr = view(policy, "train")
    y = historical_labels(tr) >= 15
    for i, origin in enumerate(tr.issue):
        if tr.ids[i, 0] < 0:
            continue
        lead = 24 if i < len(y) else 48
        j = i % len(y)
        yield dict(
            issue_utc=origin,
            target_utc=tr.target[j],
            lead_h=lead,
            native=tr.native[i],
            bulletin_kp=tr.x[i, 0, 1],
            y=int(y[j]),
        )


def query_id(name, d, i, j):
    raw = "|".join([name, str(d.issue[i]), str(int(d.lead[i])), str(d.files[d.ids[i, j]])])
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def queries(policy="fixed"):
    for name in schedule(policy):
        d = panel(BANK, name)
        data = view(policy, name.split("-")[1])
        need(np.array_equal(data.ids, d.ids) and np.array_equal(data.files, d.files), "calendar")
        for i, j in zip(*np.nonzero(d.ids >= 0)):
            yield dict(
                id=query_id(name, d, i, j),
                split="validation" if name == schedule(policy)[0] else "test",
                issue_utc=d.issue[i],
                target_utc=d.target[i],
                lead_h=d.lead[i],
                native=data.native[i],
                bulletin_kp=data.x[i, j, 1],
            )


def prepare(a):
    a.out.mkdir(parents=True, exist_ok=False)
    policy = getattr(a, "policy", "fixed")
    write(a.out / "train.csv", trainrows(policy))
    rows = list(queries(policy))
    need(len(rows) == len({r["id"] for r in rows}), "ID collision")
    write(a.out / "queries.csv", rows)
    print("Validation and test rows, including older reports:", len(rows))


def example(a):
    def key(r):
        # Empirical event frequencies by lead and bulletin Kp in thirds.
        return r["lead_h"], round(float(r["bulletin_kp"]) * 3)

    train = read(a.data / "train.csv")
    c = Counter(key(r) for r in train)
    n = Counter(key(r) for r in train if r["y"] == "1")
    count = Counter(r["lead_h"] for r in train)
    positive = Counter(r["lead_h"] for r in train if r["y"] == "1")

    def estimate(r):
        h = r["lead_h"]
        return (n[key(r)] + 10 * positive[h] / count[h]) / (c[key(r)] + 10)

    write(a.out, (dict(id=r["id"], p=estimate(r)) for r in read(a.data / "queries.csv")))


def issue(path, policy="fixed"):
    # Read once. Construct and validate every forecast before opening any target.
    payload = path.read_bytes()
    values = {}
    import io

    rows = csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
    need(next(rows, None) == ["id", "p"], "Expected header id,p")
    for row in rows:
        need(len(row) == 2, "Expected exactly two columns")
        key, v = row
        need(key not in values, "Duplicate ID: " + key)
        p = float(v)
        need(math.isfinite(p) and 0 <= p <= 1, "Invalid probability: " + key)
        values[key] = p
    output = []
    for name in schedule(policy):
        d = panel(BANK, name)
        extra = d.p[:, :, -1].copy()
        for i, j in zip(*np.nonzero(d.ids >= 0)):
            k = query_id(name, d, i, j)
            need(k in values, "Missing forecast: " + k)
            extra[i, j] = values.pop(k)
        d.p = np.concatenate([d.p, extra[:, :, None]], axis=2)
        d.models.append("entry")
        d.m += 1
        output.append(d)
    need(not values, "Unknown IDs")
    return output, hashlib.sha256(payload).hexdigest()


def score(a):
    need(not a.out.exists(), "Use a fresh output folder")
    policy = getattr(a, "policy", "fixed")
    panels, digest = issue(a.predictions, policy)
    a.out.mkdir(parents=True)
    save(
        a.out / "input.json",
        dict(sha256=digest, bank=sha(BANK / "pins.json"), panels=schedule(policy)),
    )
    exact = None
    if not a.nominal:
        (a.out / "bin").mkdir()
        exact = next(compile_code(a.out / "bin", a.cxx))
    choices = []
    nominal = []
    for n, d in enumerate(panels):
        d = outcomes(d)
        if n == 0:
            q = cutoff(d)
        base, _ = table(d, q, [])
        nominal.extend(dict(panel=d.name, **r) for r in base)
        if exact:
            c = compiled(d, q)
            raw, _ = execute(c, d, exact, a.out / "raw", d.name)
            front = summarize(raw, d, c)
            verify(d, q, front)
            choices.extend(front)
            row = next(
                r
                for r in front
                if r["model"] == "entry" and r["score"] == "brier" and r["clock_rule"] == "strict"
            )
            print(
                d.name,
                "strict wins",
                row["wins"],
                "of",
                row["total"],
                "max regret",
                round(row["regret"], 6),
            )
        if n == 0:
            policies = (
                select(front, d.m)
                if exact
                else {"nominal": min(base, key=lambda r: r["brier_x1000"])["model"]}
            )
            save(
                a.out / "validation.json",
                dict(
                    predictions=digest, models=d.models, thresholds=q.tolist(), selection=policies
                ),
            )
    write(a.out / "nominal.csv", nominal)
    if exact:
        write(a.out / "front.csv", choices)
    if getattr(a, "joint", False):
        import joint

        joint.run(a, panels, digest, a.out / "joint")


def audit(a):
    import joint

    joint.command(a, issue, prepare, example, schedule)


def fair(a):
    import sys

    sys.path.insert(0, str(HERE.parent / "fair"))
    from comparison import public

    public(a, issue, schedule)


def options(parser):
    parser.add_argument(
        "--service",
        choices=["entry", "linear", "hinge", "tree", "mlp", "residual", "fallback", "selected"],
        help="Whose warning losses to test",
    )
    parser.add_argument(
        "--compare",
        choices=["entry", "linear", "hinge", "tree", "mlp", "residual", "fallback"],
        help="Also optimize one common list with this second service",
    )
    parser.add_argument(
        "--roster",
        choices=["auto", "core", "paper"],
        default="auto",
        help="auto: five rosters on fixed dates, original six on rolling dates. "
        "Your entry joins every requested roster.",
    )
    parser.add_argument("--runs", type=int, choices=[1, 2], default=2)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for fn in [prepare, example, score]:
        q = sub.add_parser(fn.__name__)
        q.add_argument("--out", type=Path, required=True)
        q.set_defaults(fn=fn)
    sub.choices["example"].add_argument("--data", type=Path, required=True)
    q.add_argument("--predictions", type=Path, required=True)
    q.add_argument("--nominal", action="store_true", help="Skip enumeration and compilation")
    q.add_argument("--cxx")
    q.add_argument("--joint", action="store_true", help="Also compute joint warning bounds")
    options(q)
    j = sub.add_parser("joint", help="Exact warning bounds or direct replay on one shared list")
    j.set_defaults(fn=audit)
    options(j)
    data = j.add_mutually_exclusive_group()
    data.add_argument("--predictions", type=Path, help="Your id,p CSV")
    data.add_argument("--demo", action="store_true", help="Generate and test a frequency model")
    j.add_argument("--out", type=Path, required=True)
    j.add_argument("--panel", help="Test panel for replay, e.g. fixed-year25")
    j.add_argument(
        "--lost", type=int, nargs="*", help="Replay these file indices without compiling"
    )
    j.add_argument("--cxx")
    t = sub.add_parser(
        "fair", help="Compare on fixed lists without any ranking or false-alert filter"
    )
    t.set_defaults(fn=fair)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument(
        "--rate",
        choices=[1, 5, 10],
        default=5,
        type=int,
        help="Validation false-positive percentage per lead",
    )
    choices = ["linear", "hinge", "tree", "mlp", "residual", "fallback"]
    left = t.add_mutually_exclusive_group()
    left.add_argument("--predictions", type=Path, help="First CSV instead of --service")
    left.add_argument("--service", choices=choices, default="residual")
    right = t.add_mutually_exclusive_group()
    right.add_argument("--against", type=Path, help="Second CSV instead of --compare")
    right.add_argument("--compare", choices=choices, default="linear")
    for verb in ["prepare", "score", "joint", "fair"]:
        sub.choices[verb].add_argument(
            "--policy",
            choices=["fixed", "rolling"],
            default="fixed",
            help="Use a separate prepare/fit/submit cycle per policy",
        )
    args = p.parse_args()
    if args.command == "score" and args.joint and args.nominal:
        p.error("Choose --joint or --nominal")
    if getattr(args, "policy", None) == "rolling" and getattr(args, "roster", None) == "paper":
        p.error("The rolling panel has the core roster only")
    if (
        args.command == "score"
        and not args.joint
        and (args.service or args.compare or args.roster != "auto" or args.runs != 2)
    ):
        p.error("Use --joint with --service, --roster or --runs")
    try:
        args.fn(args)
    except (ValueError, OSError, csv.Error) as e:
        p.error(str(e))
