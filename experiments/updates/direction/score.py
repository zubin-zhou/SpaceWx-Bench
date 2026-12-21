"""Validate the locked forecasts, then join the historical DSD verification values."""
import argparse
import csv
from datetime import date
import json
from pathlib import Path
import sys
from zipfile import ZipFile

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from issue import (digest, dump, save, need, stream, INPUT, LIMIT, LEADS, ONE, TEST)

FILES = {
    "joint/inputs.zip": INPUT,
    "study/expanded.csv": "1eec8dba1ff82281cb9741dd96bb3f6b720a83e0cc3f1d4fb3653530cb8bcea7",
    "study/expanded_gaps.csv": "3261fe7aa63321f3af2a1497d34b06850dba2066680596e98d7bdd46b06b6714",
    "study/calibration/decisions.csv": "1648456b665256fbdd7f1c0e4f54a0530310db552c41ae4c4d68315312fd39cc",
}
SEAL = "cfb7856c584eb174671748d1fec7d87c31625565ede0356c00746ce0662755e5"
SCALE = 10**10
N = len(TEST)
MODELS = ("x", "half", "C", "D", "fixed", "frozen")
METRICS = ("estimate", "sd", "critical", "low", "high")


def read(path):
    with path.open(encoding="utf8", newline="") as fp:
        reader = csv.DictReader(fp)
        need(len(reader.fieldnames) == len(set(reader.fieldnames)), "Duplicate column")
        data = list(reader)
        need(all(None not in r and None not in r.values() for r in data), "CSV width")
        return data


def index(rows, keys):
    result = {}
    for row in rows:
        k = tuple(row[name] for name in keys)
        need(k not in result, f"Duplicate key {k}")
        result[k] = row
    return result


def validate_files(root):
    for rel, signature in FILES.items():
        need(digest(root / rel) == signature, f"Wrong version of {rel}")


def validate_seal(folder):
    need(digest(folder / "seal.json") == SEAL, "Unknown decision lock")
    for name, signature in json.loads((folder / "seal.json").read_bytes()).items():
        need(digest(folder / name) == signature, "Changed " + name)


def validate_log(folder, root):
    validate_seal(folder)
    validate_files(root)
    key = ("target", "lead")
    old = index(read(root / "study/calibration/decisions.csv"), key)
    new = index(read(folder / "policy.csv"), key)
    first = index(read(folder / "initial.csv"), ["lead", "pool"])
    schedule = {(str(t), str(h)) for t in TEST for h in LEADS}
    need(set(new) == set(old) == schedule, "Calendar")
    need(set(first) == {(str(h), str(s)) for h in LEADS for s in (-1, 0, 1)}, "Frozen groups")
    same = ("target lead decision pair release current x f trend2 state conditional "
            "C_n C_at C_last C_quarters C_value4 D_n D_at D_last D_quarters D_value4").split()
    for (t, h), row in new.items():
        ref = old[t, h]
        for name in same:
            need(row[name] == ref[name], f"Old decision {t} {h} {name}")
        clock = str(date.fromisoformat(t) - (int(h)+3)//24 * ONE) + "T23:00:00Z"
        need(row["release"] <= row["decision"] == clock, "Origin clock")
        for model in ("C", "D"):
            need(row[model+"_at"] < clock and row[model+"_last"] < t, "Lagged feedback")
        s, f, x = (int(row[k]) for k in ("state", "f", "x"))
        need(int(row["fixed_value4"]) == (4*f if s == 1 else 4*x if s == -1 else 2*(x+f)),
             "Fixed rule")
        fit = first[h, str(s)]
        need(fit["at"] < fit["decision"] == new[str(TEST[0]), h]["decision"] <= clock and
             fit["q"] == row["frozen_quarters"], "Frozen date or weight")
        for model in MODELS[2:]:
            q = int(row[model+"_quarters"])
            need(0 <= q <= 4 and int(row[model+"_value4"]) == 4*x + q*(f-x), "Forecast")
        if row["pair"] == "0":
            need(x == f and s == 0 and row["current"] == "", "Fallback mismatch")
        else:
            need(row["pair"] == "1" and row["current"] == row["source"] != "", "Present pair")
    return new


def labels(rows):
    y = {}
    for row in rows:
        if row["primary"] != "1" or not str(TEST[0]) <= row["date"] <= str(TEST[-1]):
            continue
        t = date.fromisoformat(row["date"])
        stamp = max(row["issue_upper_utc"], row["modified_utc"])
        need(str(t)+"T20:00:00Z" < stamp == row["eligible_utc"] <= LIMIT, "Verifier time")
        need(t not in y and int(row["flux"]) > 0, "Duplicate or invalid label")
        y[t] = row
    need(set(y) == set(TEST), "Incomplete verification")
    return y


def f9(value):
    return f"{value:.9f}"


def summarize(decisions, y, base, out):
    need([row["target"] for row in base] == list(map(str, TEST)), "Gap calendar")
    cols = list(base[0])[1:]
    need(len(cols) == 81, "Original family")
    daily, aggregate, decomposition = [], [], []
    additional = [f"{h}_fixed-{k}" for h in LEADS for k in ("D", "C", "half")]
    additional += [f"{h}_frozen-D" for h in LEADS]
    for h in LEADS:
        records = []
        for t, gaps in zip(TEST, base):
            a = decisions[str(t), str(h)]
            x, f = int(a["x"]), int(a["f"])
            preds = dict(x=4*x, half=2*(f+x))
            preds.update({k: int(a[k+"_value4"]) for k in MODELS[2:]})
            losses = {k: abs(v - 4*int(y[t]["flux"])) for k,v in preds.items()}
            for b in ("x", "half", "C", "f"):
                base_loss = abs(4*f-4*int(y[t]["flux"])) if b == "f" else losses[b]
                need(int(gaps[f"{h}_D-{b}"]) == (losses["D"] - base_loss)*(SCALE//4),
                     "Old daily contrast")
            for left, right in (("fixed", "D"), ("fixed", "C"), ("fixed", "half"), ("frozen", "D")):
                gaps[f"{h}_{left}-{right}"] = (losses[left]-losses[right])*(SCALE//4)
            records.append(dict(target=str(t), lead=h, year=t.year, pair=int(a["pair"]),
                                state=int(a["state"]), matching=int(preds["fixed"] == preds["D"]),
                                verifier=y[t]["source"], flux=y[t]["flux"], **losses))
        daily.extend(records)
        need(sum(x["pair"] for x in records) == 983, "Coverage")
        for period in ("all", 2024, 2025, 2026):
            items = [x for x in records if period == "all" or x["year"] == period]
            means = {k: f9(sum(x[k] for x in items)/(4*len(items))) for k in MODELS}
            aggregate.append(dict(lead=h, period=period, n=len(items), pairs=sum(x["pair"] for x in items),
                                  fixed_matches_D=sum(x["matching"] for x in items), **means))
        for group in (1, -1, 0):
            items = [x for x in records if x["state"] == group]
            net = sum(x["fixed"]-x["D"] for x in items) / 4
            decomposition.append(dict(lead=h, state=group, n=len(items),
                                      different=sum(1-x["matching"] for x in items),
                                      total_error_gap=net, contribution=net/N))
    dump(out / "losses4.csv", daily)
    dump(out / "mae.csv", aggregate)
    dump(out / "decomposition.csv", decomposition)
    dump(out / "extra.csv", [{k: row[k] for k in ["target"] + additional} for row in base])
    return cols + additional

def bands(base, columns, old):
    """Resample whole calendar blocks. Multiple leads can put different days in one block."""
    import numpy as np
    data = np.array([[int(row[c]) for c in columns] for row in base], dtype=np.int64)
    need(data.shape == (1004, 93) and len(set(columns)) == 93, "Matrix")
    # Even a 56-day block repeated in every draw must fit int64.
    peak = max(abs(int(data.min())), abs(int(data.max())))
    need(peak * 56 * 40 < 2**63, "Accumulation overflow")
    means = data.sum(axis=0)/N/SCALE
    count = 10000
    rows = []
    for alignment in ("target", "decision"):
        for width in (28, 56):
            rng = np.random.Generator(np.random.PCG64(151201))
            labels = {}
            for h in LEADS:
                delta = 0 if alignment == "target" else (h+3)//24
                for pos,t in enumerate(TEST):
                    d = t - delta*ONE
                    code = (d.year, (d-date(d.year, 1, 1)).days//width)
                    labels.setdefault(code, {}).setdefault(h, []).append(pos)
            need(len(labels) == {("target", 28): 38, ("decision", 28): 40,
                                 ("target", 56): 19, ("decision", 56): 20}[alignment, width],
                 "Block inventory")
            live = {h: sum(h in values for values in labels.values()) for h in LEADS}
            if alignment == "decision" and width == 28:
                need(live == {21: 39, 45: 40, 69: 40}, "Nonempty blocks")
            den = np.zeros((count, len(columns)), np.int64)
            num = np.zeros_like(den)
            for year in sorted({a for a,b in labels}):
                blocks = sorted(k for k in labels if k[0] == year)
                b = len(blocks)
                if year == 2023:
                    need(b == (2 if width == 28 else 1) and alignment == "decision", "Boundary stub")
                freq = rng.multinomial(b, [1/b]*b, size=count)
                for h in LEADS:
                    js = [j for j,k in enumerate(columns) if k.startswith(str(h)+"_")]
                    pos = [labels[k].get(h, []) for k in blocks]
                    sizes = np.array(list(map(len, pos)), dtype=np.int64)
                    totals = np.stack([data[ix][:,js].sum(axis=0) for ix in pos])
                    num[:,js] += freq @ totals
                    den[:,js] += (freq @ sizes)[:,None]
            need(den.min() > 0, "Empty denominator")
            samples = num / den / SCALE
            sd = samples.std(axis=0, ddof=1)
            active = sd > 1e-12
            for size in (81, 90, 93):
                js = np.flatnonzero(active[:size])
                zs = (samples[:,js] - means[js])/sd[js]
                critical = np.quantile(np.max(np.abs(zs), axis=1), 0.95)
                for j,c in enumerate(columns[:size]):
                    delta = critical*sd[j]
                    metrics = dict(estimate=f9(means[j]), sd=f9(sd[j]), critical=f9(critical),
                                   low=f9(means[j]-delta) if active[j] else "",
                                   high=f9(means[j]+delta) if active[j] else "")
                    if size == 81:
                        prev = old[alignment, str(width), c]
                        need(int(prev["blocks"]) == live[int(c[:2])] and int(prev["varying"]) == len(js)
                             and int(prev["draws"]) == count and int(prev["n"]) == N, "Prior design")
                        for name,val in metrics.items():
                            before = prev[name]
                            need(before == val or (val and before and abs(float(val)-float(before)) < 1e-8),
                                 f"Locked band {name} {c}")
                    rows.append(dict(family=size, clock=alignment, width=width, contrast=c, **metrics))
    need(len(old) == 324 and len(rows) == 1056, "Band ledger")
    return rows


def score(root, folder, out, numerical=False):
    decisions = validate_log(folder, root)
    with ZipFile(root / "joint/inputs.zip") as z:
        truth = labels(stream(z, "daily.csv"))
    base = read(root / "study/expanded_gaps.csv")
    out.mkdir(parents=True, exist_ok=False)
    columns = summarize(decisions, truth, base, out)
    if numerical:
        old = index(read(root / "study/expanded.csv"), ("clock", "width", "contrast"))
        dump(out / "bands.csv", bands(base, columns, old))
    validate_seal(folder)
    validate_files(root)
    return {file.name: digest(file) for file in sorted(out.iterdir())}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("decisions", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--bands", action="store_true")
    args = ap.parse_args()
    print(score(args.root, args.decisions, args.out, args.bands))
