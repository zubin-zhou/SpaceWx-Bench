"""Run the complete closed-calendar analysis, with optional CPU refitting.

Use a new output directory. No external downloads. Needs a C++17 compiler,
NumPy and the repository or complete choice kit. Training also needs torch.
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

from common import HERE, load, need, np, read, save, sha


def compile_code(folder, compiler):
    folder = folder.resolve()
    if not compiler:
        compiler = next(
            (shutil.which(c) for c in ["g++", "clang++", "cl"] if shutil.which(c)), None
        )
    need(compiler is not None, "Set --cxx to g++, clang++ or cl in a developer shell.")
    for k in ["exact", "trade", "pareto", "switches"]:
        source = HERE / "src" / (k + ".cpp")
        out = folder / (k + (".exe" if os.name == "nt" else ""))
        if Path(compiler).stem.lower() == "cl":
            params = ["/nologo", "/O2", "/std:c++17", "/EHsc", "/Fe:" + str(out), str(source)]
        else:
            params = ["-O3", "-std=c++17", "-o", out, source]
        subprocess.run([compiler, *params], cwd=folder, check=True)
        yield out


def compare(f1, f2):
    if sha(f1) == sha(f2):
        return "bytes"
    if f1.suffix != ".csv":
        need(load(f1) == load(f2), f1.name + " differs")
        return "content"
    a, b = read(f1), read(f2)
    need(len(a) == len(b), f1.name + " rows")
    for i, (u, v) in enumerate(zip(a, b, strict=True)):
        need(u.keys() == v.keys(), f1.name + " columns")
        for k in u:
            if u[k] == v[k]:
                continue
            # Integers, identities and witnesses never receive a tolerance.
            ok = False
            if any(c in u[k] for c in (".", "e", "E")):
                try:
                    ok = abs(float(u[k]) - float(v[k])) < 1e-10
                except ValueError:
                    pass
            need(ok, f"{f1.name} diff at row {i + 2} field {k} ({u[k]} vs {v[k]})")
    return "within 1e-10"


def outputs(o):
    for k, file in [
        ("validation.csv", "valid/front.csv"),
        ("front.csv", "test/front.csv"),
        ("seal.json", "valid/seal.json"),
    ]:
        yield k, o / file
    for d in [
        "trade",
        "controls",
        "pareto",
        "dp",
        "summary",
        "extra",
        "events",
        "trace",
        "recovery",
        "branches",
        "roster",
        "budgets",
        "concentration",
        "protection",
        "sensitivity",
        "operating",
        "challenge",
    ]:
        for f in sorted((o / d).iterdir()):
            if f.is_file() and not f.name.endswith("_cost.csv"):
                yield f.name, f


def main(args):
    start = time.perf_counter()
    o = args.out.resolve()
    need(
        sys.byteorder == "little" and sys.version_info >= (3, 10),
        "Use 64-bit, little-endian Python 3.10 or newer",
    )
    need(args.jobs >= 1, "jobs must be positive")
    need(not o.exists(), "Use a fresh output directory.")
    o.mkdir(parents=True)
    log = []

    def run(module, *params):
        t = time.perf_counter()
        subprocess.run(
            [sys.executable, "-B", HERE / "src" / (module + ".py"), *map(str, params)], check=True
        )
        log.append([module, round(time.perf_counter() - t, 3)])
        print("Completed", *log[-1], "seconds", flush=True)

    bank = HERE / "bank"
    if not args.refit:
        run("check")
    (o / "bin").mkdir()
    exact, trade, pareto, switches = compile_code(o / "bin", args.cxx)
    run("small", exact, trade, pareto, "--count", 96)
    run("test_events")
    run("test_reference")
    run("test_entrant")
    if args.small:
        return
    run("audit_sources")
    if args.refit:
        bank = o / "bank"
        run("train", bank)
    jobs = ["--jobs", args.jobs]
    valid = o / "valid"
    test = o / "test"
    seal = valid / "seal.json"
    extra = ["--seal", seal, *jobs]
    run("scan", "validation", bank, exact, valid, *jobs)
    if not args.refit:
        need(sha(seal) == sha(HERE / "results/seal.json"), "Validation seal differs")
    run("scan", "test", bank, exact, test, *extra)
    if args.ranks:
        if not args.refit:
            for label, f in [
                ("validation.csv", valid / "front.csv"),
                ("front.csv", test / "front.csv"),
            ]:
                print(label, compare(f, HERE / "results" / label))
        return
    run("bounds", bank, valid, test, o / "dp", *jobs)
    run("trade", bank, trade, o / "trade", *extra)
    run("controls", bank, trade, o / "controls", *extra)
    run("pareto", bank, pareto, o / "pareto", "--controls", o / "controls/controls.json", *extra)
    run(
        "sensitivity",
        bank,
        pareto,
        o / "sensitivity",
        "--controls",
        o / "controls/controls.json",
        *extra,
    )
    run("branches", bank, trade, pareto, o / "branches", *extra)
    for module in ("trace", "recovery", "events", "budgets"):
        run(module, bank, o / module, "--seal", seal)
    run("operating", bank, o / "operating", "--policy", o / "budgets/alarm_selection.json")
    run("challenge", bank, o / "challenge", "--policy", o / "operating/operating.json")
    run("roster", bank, exact, trade, pareto, o / "roster", "--seal", seal)
    run(
        "concentration",
        bank,
        switches,
        o / "concentration",
        "--front",
        test,
        "--roster",
        o / "roster",
    )
    run(
        "protection",
        bank,
        o / "concentration",
        o / "protection",
        "--seal",
        seal,
        "--roster",
        o / "roster",
    )
    run(
        "report",
        bank,
        valid,
        test,
        o / "trade",
        o / "dp",
        o / "summary",
        "--events",
        o / "events",
        "--trace",
        o / "trace",
        "--pareto",
        o / "pareto",
    )
    (o / "extra").mkdir()
    for k in ["intervals", "contexts"]:
        run(k, bank, seal, o / "extra" / (k + ".csv"))
    status = {}
    if not args.refit:
        for name, f in outputs(o):
            status[name] = compare(f, HERE / "results" / name)
        expected = {
            p.name
            for p in (HERE / "results").iterdir()
            if p.is_file() and not p.name.endswith("_cost.csv") and p.name != "platform.csv"
        }
        need(
            set(status) == expected,
            "Result inventory mismatch: " + str(expected.symmetric_difference(status)),
        )
        print(len(status), "reference files checked")
    else:
        print("CPU refit. Near ties can differ from released forecasts. No identity claimed.")
    save(
        o / "run.json",
        dict(
            seconds=time.perf_counter() - start,
            steps=log,
            jobs=args.jobs,
            system=platform.system(),
            python=platform.python_version(),
            numpy=np.__version__,
            seal=sha(seal),
            checked=status,
        ),
    )
    print("Completed in", round(time.perf_counter() - start, 1), "seconds")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--cxx", help="C++17 compiler executable")
    p.add_argument("--jobs", type=int, default=1, help="Independent solver threads or processes")
    g = p.add_mutually_exclusive_group()
    g.add_argument(
        "--small", action="store_true", help="Only the direct checks and 96 exhaustive tiny cases"
    )
    g.add_argument(
        "--ranks", action="store_true", help="Stop after validation and all ranking tables"
    )
    p.add_argument(
        "--refit",
        action="store_true",
        help="Regenerate forecasts on CPU instead of comparing fixed predictions",
    )
    main(p.parse_args())
