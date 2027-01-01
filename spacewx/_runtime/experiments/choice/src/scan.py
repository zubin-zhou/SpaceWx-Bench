"""Choose on past validation only, then run exact finite-roster comparisons."""

import argparse
import subprocess
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import comb
from pathlib import Path

from common import HERE, VALID, load, need, np, read, save, sha, write
from compile_scores import compiled, store
from metrics import components, cutoff, outcomes, panel, runs, services


def expand(code):
    i, a, j, b = map(int, code.split())
    return list(range(i, i + a)) + list(range(j, j + b))


def uniform_count(n, k):
    return 1 if k == 0 else sum(comb(k - 1, i - 1) * comb(n - k + 1, i) for i in (1, 2))


def count_by_runs(n, cap, cuts):
    # Independent count over binary strings. Current symbol, losses and strict runs.
    v = np.zeros((2, cap + 1, 3), np.int64)
    v[0, 0, 0] = 1
    for i in range(n):
        w = np.zeros_like(v)
        w[0] = v.sum(0)
        w[1, 1:, 1:] = v[0, :-1, :2]
        if cuts[i]:
            w[1, 1:, 1:] += v[1, :-1, :2]
        else:
            w[1, 1:] += v[1, :-1]
        v = w
    return v.sum(0)


def execute(c, d, exe, folder, tag, cols=None):
    folder.mkdir(parents=True, exist_ok=True)
    binary = folder / (tag + ".bin")
    dest = folder / (tag + ".csv")
    store(c, d, binary, cols)
    start = time.perf_counter()
    with dest.open("xb") as f:
        subprocess.run([str(exe.resolve()), str(binary)], stdout=f, check=True)
    secs = time.perf_counter() - start
    return read(dest), secs


def summarize(rows, d, c, models=None):
    if models is None:
        models = d.models
    counts = count_by_runs(d.n, d.cap, d.cuts)
    bymask = defaultdict(list)
    for r in rows:
        bymask[r["scope"], r["score"], int(r["model"])].append(r)
    good = []
    for metric in ("brier", "cost3") if len(c.base) > 1 else ("brier",):
        den = c.den if metric == "brier" else 1
        base = services(c.base)[metric]
        for j, m in enumerate(models):
            orig = d.models.index(m)
            strict = bymask["strict", metric, j]
            more = bymask["extra", metric, j]
            one = bymask["single", metric, j]
            need(all(int(r["total"]) == counts[int(r["k"])].sum() for r in strict), "count per k")
            need(sum(int(r["total"]) for r in strict) == counts.sum(), "count strict")
            settings = {
                "strict": strict,
                "one_pct": [r for r in strict if int(r["k"]) <= d.n // 100],
            }
            if metric == "brier":
                need(sum(int(r["total"]) for r in one) == counts[:, :2].sum(), "one run count")
                need(
                    sum(int(r["total"]) for r in strict + more)
                    == sum(uniform_count(d.n, k) for k in range(d.cap + 1)),
                    "eligible count",
                )
                settings.update(single=one, eligible=strict + more)
            for kind, group in settings.items():
                # The 'extra' and 'single' bins pool lengths. Only strict scopes have exact first counts.
                entry = dict(
                    panel=d.name,
                    roster=len(models),
                    contest="|".join(models),
                    clock_rule=kind,
                    score=metric,
                    model=m,
                    files=d.n,
                    cap=d.n // 100 if kind == "one_pct" else d.cap,
                    nominal=int(base[orig]) / den,
                )
                for field in ("total", "wins", "tied", "gt01", "gt10", "gt25", "cheaper", "dearer"):
                    available = metric == "brier" or field in ("wins", "tied", "total")
                    if field in ("cheaper", "dearer"):
                        available = (
                            len(c.base) > 1 and metric == "brier" and kind in ("strict", "one_pct")
                        )
                    entry[field] = sum(int(r[field]) for r in group) if available else ""
                entry["first_win"] = (
                    min((int(r["k"]) for r in group if int(r["wins"])), default="")
                    if kind in ("strict", "one_pct")
                    else ""
                )
                entry["first_behind"] = (
                    min((int(r["k"]) for r in group if int(r["regret"]) > 0), default="")
                    if kind in ("strict", "one_pct")
                    else ""
                )
                for f in (
                    "margin",
                    "regret",
                    "worst",
                    "minus_low",
                    "high",
                    "minus_low10",
                    "high10",
                ):
                    best = max(
                        (
                            r
                            for r in group
                            if r[f]
                            and (
                                f in ("margin", "regret", "worst") or kind in ("strict", "one_pct")
                            )
                        ),
                        key=lambda r: int(r[f]),
                        default=None,
                    )
                    label = f.removeprefix("minus_")
                    z = den if f in ("margin", "regret", "worst") else 1
                    entry[label] = (
                        (int(best[f]) * (-1 if f.startswith("minus") else 1)) / z if best else ""
                    )
                    entry[label + "_id"] = best[f + "_id"] if best else ""
                good.append(entry)
    return good


def verify(d, q, summary):
    cache = {}
    for r in summary:
        m = d.models.index(r["model"])
        ix = [d.models.index(s) for s in r["contest"].split("|")]
        met = r["score"]
        unit = d.den if met == "brier" else 1
        for col in ("margin", "regret", "worst", "low", "high", "low10", "high10"):
            code = r[col + "_id"]
            if not code:
                continue
            mask = expand(code)
            need(
                len(mask) <= r["cap"]
                and (
                    r["clock_rule"] == "eligible"
                    or runs(d, set(mask)) <= (1 if r["clock_rule"] == "single" else 2)
                ),
                "invalid witness",
            )
            if code not in cache:
                cache[code] = services(components(d, mask, q))
            z = cache[code]
            v = z[met]
            other = min(v[j] for j in ix if j != m)
            if col in ("margin", "regret", "worst"):
                val = dict(margin=other - v[m], regret=v[m] - min(v[ix]), worst=v[m])[col] / unit
            else:
                need(
                    met == "brier" and other - v[m] > (unit // 10 if col.endswith("10") else 0),
                    "unique switch",
                )
                if "0 0 0 0" not in cache:
                    cache["0 0 0 0"] = services(components(d, [], q))
                nom = int(np.argmin(cache["0 0 0 0"]["brier"][ix]))
                val = z["cost3"][m] - z["cost3"][nom]
            need(abs(val - r[col]) < 1.0e-11, f"witness {d.name} {col} {m} {code} {val}")
    return len(cache)


def select(summary, width=6):
    policies = {}
    for metric, prefix in [("brier", ""), ("cost3", "alert_")]:
        options = [
            r
            for r in summary
            if r["clock_rule"] == "strict" and r["score"] == metric and r["roster"] == width
        ]
        for field, title in [("nominal", "nominal"), ("worst", "worst"), ("regret", "regret")]:
            best = min(options, key=lambda r: r[field])
            policies[prefix + title] = best["model"]
    return policies


def run_one(args, name, thresholds=None):
    d = outcomes(panel(args.bank, name))
    before = time.perf_counter()
    val = name in VALID.values()
    if val:
        family = name.split("-")[0]
        data = {str(r): cutoff(d, r).tolist() for r in [1, 5, 10]}
        q = np.array(data["5"])
    elif d.legacy:
        q = None
    else:
        q = np.array(thresholds[name.split("-")[0]]["thresholds"]["5"])
    c = compiled(d, q)
    prep = time.perf_counter() - before
    result = []
    cost = []
    rosters = [6, 5, 4, "5dep"] if d.legacy else [6, "5dep"]
    for width in rosters:
        cols = [0, 1, 2, 3, 5] if width == 5 else list(range(5 if width == "5dep" else width))
        models = [d.models[j] for j in cols]
        tag = name + "-" + str(width)
        raw, duration = execute(c, d, args.exe, args.out / "raw", tag, cols)
        summary = summarize(raw, d, c, models)
        checks = verify(d, q, summary)
        result.extend(summary)
        cost.append(
            dict(
                panel=name,
                roster=width,
                files=d.n,
                cap=d.cap,
                strict=int(summary[0]["total"]),
                ordered=int(summary[3]["total"]),
                checked=checks,
                seconds=round(duration, 6),
                prepare=round(prep, 6),
                table_bytes=c.inc.nbytes,
                suffix=c.inc.shape[1],
                terms=len(c.terms),
            )
        )
    print(name, "scored", sum(x["seconds"] for x in cost), "s", flush=True)
    if val:
        policies = select(result)
        seal = dict(validation=name, thresholds=data, choice=policies)
    else:
        seal = None
    return result, cost, seal


def main(args):
    args.out.mkdir(exist_ok=False, parents=True)
    frozen = {}
    if args.stage == "validation":
        names = list(VALID.values())
    else:
        frozen = load(args.seal)
        need(frozen["pins"] == sha(args.bank / "pins.json"), "forecast seal")
        names = [k[:-4] for k in load(args.bank / "pins.json") if k[:-4] not in VALID.values()]
    scores = []
    cost = []
    with ThreadPoolExecutor(args.jobs) as p:
        for n, (r, c, s) in zip(names, p.map(lambda n: run_one(args, n, frozen), names)):
            scores.extend(r)
            cost.extend(c)
            if s:
                frozen[n.split("-")[0]] = s
    write(args.out / "front.csv", scores)
    write(args.out / "scan_cost.csv", cost)
    if args.stage == "validation":
        frozen["pins"] = sha(args.bank / "pins.json")
        frozen["design"] = sha(HERE / "DESIGN.md")
        save(args.out / "seal.json", frozen)
        print("frozen", sha(args.out / "seal.json"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["validation", "test"])
    p.add_argument("bank", type=Path)
    p.add_argument("exe", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--seal", type=Path, default=HERE / "results/seal.json")
    p.add_argument("--jobs", type=int, default=1)
    main(p.parse_args())
