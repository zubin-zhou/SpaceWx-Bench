"""Offline, standard-library check of the central comparison at every budget."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from association import complete, grid, margins, triple, truth
from forecast import by_origin, inputs, pool, schedule
from table_versions import counterexample
from wxio import CREDIT, HERE, PAIRS, PANELS, check, dump, put, ratio, sha

RATES = (0, 1, 5, 10, 25, 100)


def diagnostic(table, x, tag, method):
    s, paths = margins(table, x)
    out = []
    for pct in RATES:
        n = len(table)
        k = pct * n // 100
        entry = {nm: s["total2"] - v[k] for nm, v in paths.items()}
        out.append(
            dict(
                panel=tag,
                pair=method,
                percent=pct,
                files=n,
                k=k,
                linked=ratio(entry["file"], 6 * n),
                unlinked=ratio(entry["month"], 6 * n),
                refined=ratio(entry["month_x"], 6 * n),
                conflict=int(entry["file"] > 0 >= entry["month"]),
            )
        )
    return s, out


def compact(docs, tag):
    x = {d: t[0]["x"] for d, t in docs.items()}
    sizes = Counter((d[:7], v) for d, v in x.items())
    single = sum(c == 1 for c in sizes.values())
    table = triple(docs, "direction")
    s, _ = diagnostic(table, x, tag, "direction")
    return dict(
        panel=tag,
        files=len(x),
        linked=s["file"],
        monthly=s["month"],
        with_reading=s["month_x"],
        difference=s["gap"],
        fraction=s["width"],
        month_reading_groups=len(sizes),
        singletons=single,
    )


def make():
    items = by_origin(inputs())
    records = []
    sealed_rows = {p: list(schedule(p, "base", pool(items, p, "base")[0])) for p in PANELS}
    known = truth()
    rates = []
    for p in PANELS:
        rows = grid(sealed_rows[p], p, known)
        docs = complete(rows)
        records.append(compact(docs, p))
        x = {d: v[0]["x"] for d, v in docs.items()}
        for key in PAIRS:
            rates.extend(diagnostic(triple(docs, key), x, p, key)[1])
    return records, rates


def check_grid(root, summary, tests):
    import zipfile

    from wxio import data_rows

    links = {(r["panel"], r["pair"]): r for r in summary["linked"] if r["screen"] == "base"}
    for row in tests[0]:
        ref = links[row["panel"], "direction"]
        check(
            row["files"] == ref["files"]
            and row["monthly"] == ref["month"]
            and row["linked"] == ref["file"]
            and row["with_reading"] == ref["month_x"],
            "summary identity",
        )
    with zipfile.ZipFile(root / "curves.zip") as z:
        cases = {(p, k): data_rows(z.read(p + "/" + k + "/complete.csv")) for p, k in links}
        for row in tests[1]:
            point = cases[row["panel"], row["pair"]][row["k"]]
            for exported, name in [
                ("linked", "file"),
                ("unlinked", "month"),
                ("refined", "month_x"),
            ]:
                check(
                    ratio(int(point[name + "_gain2"]), 2 * int(point["uses"])) == row[exported],
                    "grid conflict",
                )
    check(len(tests[1]) == 210, "budget grid")


def write(dest):
    records, rates = make()
    put(dest / "metadata.csv", records)
    put(dest / "grid.csv", rates)
    dump(dest / "witness.json", counterexample())
    return records, rates


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    meta, rows = write(args.out)
    (args.out / "CREDIT.txt").write_bytes((CREDIT + "\n").encode())
    known = json.loads((HERE / "expected.json").read_bytes())
    for fn in args.out.iterdir():
        check(sha(fn.read_bytes()) == known["tables/" + fn.name], "unexpected result " + fn.name)
    print("Direction vs reading. First number of reports eliminating a strict gain")
    print("Panel   Files   Linked   Month   Month+reading")
    for r in meta:
        print("{panel:6} {files:6} {linked:7} {monthly:7} {with_reading:11}".format(**r))
    print("Query witness", json.dumps(counterexample()))
