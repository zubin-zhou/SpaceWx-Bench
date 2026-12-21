"""One command for the released comparison study. No network, no GPU."""

from pathlib import Path
import sys, csv, json, zipfile, itertools
from tempfile import TemporaryDirectory
from run import HERE, ROOT, np, Problem, runs, calculate
from ranking import extra
from benchmarks import exact, benchmark, solve_panel
from alerts import main
from subsets import compute


def small():
    rng = np.random.default_rng(121713)
    tested = 0
    for n in range(2, 10):
        for _ in range(12):
            names = tuple(map(str, range(n)))
            p = Problem(
                names,
                17,
                {
                    tuple(range(l, r)): int(rng.integers(-12, 13))
                    for l in range(n)
                    for r in range(l + 1, min(n, l + 4) + 1)
                },
            )
            candidates = [
                (sum(bits), runs(s), p.value(s))
                for bits in itertools.product(range(2), repeat=n)
                for s in [tuple(i for i, j in enumerate(bits) if j)]
            ]
            grid = exact(p, list(range(n + 1)))
            ref = solve_panel(p, list(range(n + 1)), "generic")
            for (k, b), (val, w) in grid.items():
                limit = n if b == "free" else b
                truth = min(v for size, l, v in candidates if l <= limit and size <= k)
                assert (
                    len(w) <= k and runs(w) <= limit and p.value(w) == val == truth == ref[k, b][0]
                )
                tested += 1
    print("Enumerated cells", tested, flush=True)


def compare(f):
    ref = HERE / "results" / f.name
    if f.suffix == ".zip":
        with zipfile.ZipFile(f) as a, zipfile.ZipFile(ref) as b:
            assert a.read("masks.json") == b.read("masks.json")
    elif f.name == "profile.csv":
        rows = list(csv.DictReader(f.open()))
        assert len(rows) == 126
        print("Timed panels within 2 s", sum(int(r["in_2s"]) for r in rows), "of", len(rows))
    elif f.read_bytes() != ref.read_bytes():
        a, b = [csv.DictReader(v.read_text().splitlines()) for v in (f, ref)]
        for row, other in zip(a, b, strict=True):
            for k, v in row.items():
                if v != other[k]:
                    if k == "pin" and f.name == "fits.csv":
                        print(
                            "Platform forecast digest",
                            row["period"],
                            row["clock"],
                            v,
                            "(checked numerically)",
                        )
                        continue
                    assert (
                        k
                        in (
                            "lower",
                            "upper",
                            "pp",
                            "delta",
                            "lo28",
                            "hi28",
                            "lo56",
                            "hi56",
                            "fpr",
                            "critical28",
                            "critical56",
                            "nominal",
                            "loss",
                            "weight",
                            "median",
                            "lowest",
                            "p025",
                            "p975",
                        )
                        and abs(float(v) - float(other[k])) < 1.1e-8
                    ), (f.name, k, v, other[k])
    print("OK", f.name, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Enable assertions")
    small()
    from numeric import evaluate

    evaluate()
    with TemporaryDirectory() as t:
        dest = Path(t)
        main(dest / "alerts")
        compute(dest / "alerts")
        calculate(dest / "pairs")
        extra(dest / "pairs", dest / "ranking")
        if "--time" in sys.argv:
            benchmark(dest / "speed")
        for f in sorted(dest.glob("*/*")):
            compare(f)
