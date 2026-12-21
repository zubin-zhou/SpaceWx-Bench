"""Replay one endpoint or an arbitrary common list without a neural training environment."""

from joint import *
from losses import stamp, runs

RESULT = HERE / "results"


def read_result(file):
    with (RESULT / (file + ".csv")).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def pick(k, t, policy, budget, mode="primary"):
    (r,) = [
        r
        for r in read_result("ranges")
        if (r["task"], r["period"], r["mode"], r["strategy"], r["budget"], r["percent"], r["runs"])
        == (k, t, mode, policy, str(budget), "5", "2")
    ]
    return r


def primary(k, t):
    return picked(pick(k, t, "full", 6))


def trace(d, pair, lost):
    from grid import data

    k = d.k
    p = data(k).test
    ix = d.indices(lost)
    c, n = pair
    ca = d.loss[c[0]]
    nn = [d.loss[m] for m in n]
    av = np.mean(nn, axis=0)
    eligible = np.flatnonzero(ix != d.start)
    dif = av - ca
    impact = (dif[ix] - dif[d.start]) * d.w
    before = d.w @ dif[d.start]
    after = d.w @ dif[ix]
    check(abs(impact.sum() - (after - before)) < 1.0e-9, "Attribution mismatch")
    row = dict(
        task=k,
        period=d.t,
        files=len(lost),
        ordered_runs=runs(lost),
        strict_runs=runs(lost, d.cuts),
        exposure=len(eligible),
        verified_exposure=int(sum(d.w[eligible] > 0)),
        changed_loss=int(sum(abs(impact) > 1.0e-12)),
        before=before,
        after=after,
        flip=int(before * after < 0),
    )
    for seed, v in zip(SEEDS, nn, strict=True):
        row["seed_" + str(seed) + "_before"] = d.w @ (v - ca)[d.start]
        row["seed_" + str(seed) + "_after"] = d.w @ (v - ca)[ix]
    detail = []
    for i in eligible:
        detail.append(
            dict(
                task=k,
                issue=p.issue[d.g.idx[i]],
                target=d.g.target[i],
                group=d.g.group[i],
                missing="|".join(str(j) for j in d.links[i] if j in lost),
                verified=int(d.w[i] > 0),
                change=impact[i],
            )
        )
    return row, detail


def main(t, out, strategy, budget, indices, endpoint):
    tasks = ORDER if t != "N24" else ["D6"]
    if endpoint:
        saved = json.loads((RESULT / "masks.json").read_bytes())
        found = [
            obj["masks"][endpoint]
            for k, obj in saved.items()
            if k in tasks and endpoint in obj["masks"]
        ]
        check(
            found and all(item == found[0] for item in found) and found[0][0] == t,
            "Unknown endpoint or period",
        )
        indices = found[0][1]
    if indices is None:
        if t == "2026":
            (q,) = [
                r for r in read_result("joint") if r["period"] == t and r["required"] == "KP+D4+D5"
            ]
        elif t == "2025":
            (q,) = [
                r for r in read_result("joint") if r["period"] == t and r["required"] == "KP+D5"
            ]
        else:
            q = pick("D6", t, strategy, budget)
            indices = json.loads((RESULT / "masks.json").read_bytes())["D6"]["masks"][q["high_id"]][
                1
            ]
        if indices is None:
            indices = list(map(int, q["indices"].split()))
    out.mkdir(parents=True)
    rows = []
    details = []
    for k in tasks:
        d = Panel(k, t, HERE / "bank")
        check(
            len(set(indices)) == len(indices) and all(0 <= i < d.n for i in indices),
            "Invalid or repeated file index",
        )
        row, detail = trace(d, picked(pick(k, t, strategy, budget)), sorted(indices))
        rows.append(row)
        details += detail
        print(
            k,
            "nominal",
            round(row["before"], 6),
            "with loss",
            round(row["after"], 6),
            "reversal",
            row["flip"],
        )
    write(out / "summary.csv", rows)
    write(
        out / "files.csv",
        [
            dict(index=i, file=f, utc=d.slots[f], lost=int(i in indices))
            for i, f in enumerate(d.names)
        ],
    )
    if details:
        write(out / "affected.csv", details)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--period", choices=["2025", "2026", "N24"], default="2026")
    p.add_argument("--strategy", choices=STRATEGIES, default="full")
    p.add_argument("--budget", type=int, choices=BUDGETS, default=6)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--lost", nargs="*", type=int)
    g.add_argument("--endpoint", help="Use a saved list and rescore the chosen primary models")
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    main(a.period, a.out, a.strategy, a.budget, a.lost, a.endpoint)
