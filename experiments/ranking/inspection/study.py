"""Mask either timestamp seconds or labels, then certify paired historical rankings.

Use --seal to create priority orders before revealing any answers to each
rule. Score in a separate process with --orders pointing to that directory.
No network, optimization package or raw provider files required.
"""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cases import MAIN, SPEC, answers, digest, endpoint_copy, names, view
from proof import RULES, certificates, complete, first_proof, need, priority, random_orders, signs


def save(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(obj, f, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        f.write("\n")


def csv_out(path, rows):
    keys = tuple(rows[0])
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
        w.writeheader()
        for r in rows:
            need(tuple(r) == keys, "Table schema")
            w.writerow(r)


def filehash(p):
    return sha256(p.read_bytes()).hexdigest()


def order_file(name):
    return name.replace("/", "-") + ".json"


def submission(panel):
    return {"view": digest(panel.public()), "orders": {k: priority(panel, k) for k in RULES}}


def seal(dest):
    dest.mkdir(parents=True, exist_ok=False)
    parts = {}
    for name in names():
        p = view(name)
        where = dest / order_file(name)
        save(where, submission(p))
        parts[where.name] = filehash(where)
    save(dest / "seal.json", {"protocol": SPEC, "files": parts})
    print("Sealed", len(parts), "panels", filehash(dest / "seal.json"))


def order_book(folder):
    obj = json.loads((folder / "seal.json").read_bytes())
    need(obj["protocol"] == SPEC and len(obj["files"]) == 60, "Order seal")
    result = []
    for name in names():
        path = folder / order_file(name)
        need(filehash(path) == obj["files"][path.name], "Modified order")
        book = json.loads(path.read_bytes())
        p = view(name)
        need(submission(p) == book, "Mask or ranking changed")
        for v in book["orders"].values():
            complete(p, v)
        result.append((p, book["orders"]))
    return result


def box_fields(box, prefix):
    return {
        prefix + k: v
        for k, v in zip(("low1", "low2", "high1", "high2"), box or ("",) * 4, strict=True)
    }


def witness_fields(full, records):
    a, b, c = [r["keys"] for r in records]
    return dict(
        sum1=full[0],
        sum2=full[1],
        min1=len(a),
        min2=len(b),
        joint_min=len(c),
        separate_union=len(set(a) | set(b)),
        extra_vs_max=len(c) - max(len(a), len(b)),
    )


def run(folder, dest):
    books = order_book(folder)
    dest.mkdir(exist_ok=False, parents=True)
    collections = {"panels": [], "orders": [], "witnesses": [], "timing": [], "permutations": []}
    saved = {}
    for panel, orders in books:
        name = panel.name
        base = {"name": name, "second": MAIN}
        outcome = answers(panel)
        full, proofs = certificates(panel, outcome)
        m = len(proofs[2]["keys"])
        saved[name] = proofs
        collections["panels"].append(
            dict(
                **base,
                first=panel.metrics[0],
                second_metric=panel.metrics[1],
                records=len(panel.records),
                active=len(panel.active()),
                scale1=panel.scale[0],
                scale2=panel.scale[1],
                **box_fields(panel.bounds({}), "start_"),
                **witness_fields(full, proofs),
            )
        )
        for term, certificate in zip(("first", "second", "both"), proofs, strict=True):
            collections["witnesses"].append(
                dict(
                    **base,
                    goal=term,
                    count=len(certificate["keys"]),
                    **box_fields(certificate["box"], "end_"),
                    sha256=digest(certificate),
                )
            )
        for k in RULES:
            result = first_proof(panel, orders[k], outcome.__getitem__)
            n = result["joint"]
            need(
                n >= m and signs(result["proof"]) == signs(full + full),
                "Certificate cost or direction",
            )
            collections["orders"].append(
                dict(
                    **base,
                    rule=k,
                    first=result["first"],
                    second_cost=result["second"],
                    joint=n,
                    excess=n - m,
                    **box_fields(result["prior"], "before_"),
                    **box_fields(result["proof"], "end_"),
                )
            )
        seed, samples = random_orders(panel, outcome)
        ordered = sorted(samples)
        need(len(ordered) == 1024 and min(ordered) >= m, "Invalid random baseline")
        collections["permutations"].append(
            dict(
                **base,
                draws=len(samples),
                sum=sum(samples),
                mean=f"{sum(samples) / len(samples):.10f}",
                low=ordered[25],
                high=ordered[998],
                minimum=ordered[0],
                maximum=ordered[-1],
                seed=seed,
                trace=digest(samples),
            )
        )
        if name.startswith("time_"):
            for s in range(60):
                study = endpoint_copy(panel, s)
                response = answers(study, s)
                actual, c = certificates(study, response)
                rank = orders["normalized"] if s < 59 else []
                route = first_proof(study, rank, response.__getitem__)
                need(
                    route["joint"] >= len(c[2]["keys"])
                    and signs(route["proof"]) == signs(actual + actual),
                    "Sweep",
                )
                collections["timing"].append(
                    dict(
                        name=name,
                        second=s,
                        active=len(rank),
                        **witness_fields(actual, c),
                        normalized=route["joint"],
                    )
                )
    for k, data in collections.items():
        csv_out(dest / (k + ".csv"), data)
    save(dest / "keys.json", saved)
    files = [k + ".csv" for k in collections] + ["keys.json"]
    summary = dict(
        seal=filehash(folder / "seal.json"),
        protocol=SPEC,
        counts={k: len(v) for k, v in collections.items()},
        sha256={k: filehash(dest / k) for k in files},
    )
    save(dest / "report.json", summary)
    print("Computed", summary["counts"], filehash(dest / "report.json"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    act = p.add_mutually_exclusive_group(required=True)
    act.add_argument("--seal", action="store_true")
    act.add_argument("--orders", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.seal:
        seal(a.out)
    else:
        run(a.orders, a.out)
