"""Run SpaceWx-Bench from a checkout or the extracted starter. Use doctor to check a workflow offline."""
import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PRIMARY = ROOT / "analysis/primary"
ALL = tuple("D" + str(i) for i in range(1, 8))
EXTERNAL = ALL[:3]
sys.path.insert(0, str(ROOT / "experiments/development"))



def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def need(condition, message):
    if not condition:
        raise ValueError(message)


def call(script, *args):
    # Keep the caller's working directory so their file arguments retain their meaning.
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    subprocess.run([sys.executable, "-B", str(script), *map(str, args)], env=env, check=True)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, indent=2, allow_nan=False)
        out.write("\n")


def inventory(tasks, cache):
    from check_inputs import report
    items = [report(t, cache / t if cache else None) for t in tasks]
    for t in items:
        for r in t["items"]:
            if t["task"] == "D2":
                r["url"] = "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/" + r["file"]
            elif r["part"] == "JPL table":
                r["bundled"] = "experiments/support/companions/horizons-vectors/" + r["file"]
            else:
                r["url"] = r["provider"]
    return items


def show(items):
    for task in items:
        failures = [r for r in task["items"] if r.get("status", "ok") != "ok"]
        print(task["task"], f"{len(task['items'])} files", task["counts"], flush=True)
        for r in failures[:3]:
            print("  ", r["status"], r["file"])
        if len(failures) > 3:
            print("   ...", len(failures) - 3, "more. Use --audit PATH for every file.")


def check():
    # Verify the kit before importing its evaluation modules. A checkout has a separate full manifest.
    manifest = ROOT / "SHA256SUMS"
    if not manifest.exists() and not (ROOT / "experiments/support/SHA256SUMS").exists():
        raise ValueError("Missing SHA256SUMS. Extract the complete kit.")
    if manifest.exists():
        seen = set()
        for line in manifest.read_text(encoding="utf-8").splitlines():
            expected, name = line.split("  ", 1)
            p = (ROOT / name).resolve()
            need(ROOT in p.parents and name not in seen, "Invalid kit manifest path")
            need(p.is_file() and digest(p) == expected, f"Kit mismatch: {name}. Extract a clean copy.")
            seen.add(name)
        need({"wxbench.py", "analysis/audit.py", "analysis/frozen/panels.csv"} <= seen,
             "Incomplete kit manifest")
        print("Verified", len(seen), "starter files.", flush=True)
    else:
        print("No starter manifest. Checking the research tables only.", flush=True)
    paper([])
    from importlib.util import find_spec
    if find_spec("numpy") is not None:
        call(ROOT / "analysis/roster/compare.py")
    else:
        print("Install NumPy 2.2.6 to recompute paired tests.")
    from collections import defaultdict
    groups = defaultdict(list)
    with (ROOT / "analysis/frozen/panels.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            groups[r["task"]].append(r)
    need(sorted(groups) == list(ALL), "Missing task reference")
    print("\nReleased ridge losses from stored panels (no fitting)")
    for t, rows in sorted(groups.items()):
        w = [1 if t in ("D3", "D6") else int(r["verified"]) for r in rows]
        loss = sum(float(r["ridge"]) * m for r, m in zip(rows, w)) / sum(w)
        print(t, rows[0]["metric"], f"{loss:.6f}", sum(int(r["verified"]) for r in rows))
    print("Use python wxbench.py run --tasks D7 --out trial to fit a model.")


def obtain(cache, records, *, local_only=False):
    # Never overwrite a user's data or treat a changed edition as a benchmark input.
    from fetch import acquire
    jobs, skipped = [], []
    with ZipFile(ROOT / "kits/calendar-input.zip") as z:
        meta = json.loads(z.read("c5/core/results/receipts.json"))["files"]
    for t in records:
        task = t["task"]
        folder = cache / task
        if task == "D1":
            folder /= "wind"
        need(cache in folder.resolve().parents, "Cache path escapes its root")
        folder.mkdir(parents=True, exist_ok=True)
        for r in t["items"]:
            if r["status"] == "ok":
                continue
            details = meta[r["receipt"][:-13]] if task == "D3" else None
            # An existing data file without its D3 receipt can be verified locally.
            if r["status"] not in ("missing", "missing receipt"):
                skipped.append(r["file"])
                continue
            names = [r["file"]] + ([r["receipt"]] if details else [])
            need(all(Path(n).name == n and not (folder/n).is_symlink() for n in names),
                 "Unexpected path in cache")
            if r["status"] == "missing" and details and (folder/r["receipt"]).exists():
                skipped.append(r["file"])
                continue
            jobs.append((task, folder, r, details))
    print("Items to recover:", len(jobs), "Existing conflicts left untouched:", len(skipped), flush=True)

    def one(job):
        task, folder, spec, details = job
        name = spec["file"]
        reuse = folder if spec["status"] == "missing receipt" else None
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            stage = Path(tmp)
            row = acquire((task, stage, spec, details, reuse, False), local_only=local_only)
            if not (stage/name).exists():
                return row
            if reuse:
                if digest(folder/name) != digest(stage/name):
                    return dict(row, status="existing bytes differ, use a fresh cache")
            else:
                install(stage/name, folder/name)
            if details:
                install(stage/spec["receipt"], folder/spec["receipt"])
        return row

    results = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, row in enumerate(pool.map(one, jobs), 1):
            results.append(row)
            if i % 10 == 0 or i == len(jobs):
                print(f"Checked {i}/{len(jobs)}", flush=True)
            if row["status"] not in ("exact", "verified prefix", "verified table"):
                print(row["file"], row["status"], flush=True)
    return results


def install(src, dest):
    # Atomic create, with an exclusive-copy fallback for filesystems without hard links.
    try:
        os.link(src, dest)
    except FileExistsError:
        raise ValueError(f"Cache changed during acquisition: {dest.name}")
    except OSError:
        with dest.open("xb") as f:
            f.write(src.read_bytes())


def bundled(tasks, cache):
    """Restore only requested, already distributed assets. Never call a provider."""
    import snapshot
    cache = cache.resolve()
    need(cache != ROOT and ROOT not in cache.parents, "Keep the cache outside the package.")
    need(not cache.exists() or cache.is_dir(), "--cache must be a directory")
    subset = set(tasks) & {"D1", "D3"}
    if subset:
        archive = ROOT / "kits" / snapshot.NAME
        need(archive.is_file(), "Missing Wind/PSP archive. Extract the complete Starter.")
        snapshot.restore(archive.read_bytes(), cache, subset)
    if "D3" in subset:
        record, = inventory(["D3"], cache)
        vectors = [r for r in record["items"] if r["part"] == "JPL table"]
        need(len(vectors) == 2, "Unexpected JPL inventory")
        if any(r["status"] != "ok" for r in vectors):
            obtain(cache, [dict(record, items=vectors)], local_only=True)


def offline(cache, audit):
    """Separate local assets, remaining upstream editions and shared D2/proxy files."""
    need(not audit or not audit.exists(), "Choose a fresh --audit path.")
    cache = cache.resolve()
    bundled(EXTERNAL, cache)
    records = inventory(EXTERNAL, cache)
    need(records[0]["matched"], "D1 verification failed")
    for task in records:
        print(task["task"], task["counts"])
    remaining = {}
    conflicts = []
    for task in records:
        for r in task["items"]:
            if r["status"] == "ok":
                continue
            key = (r["file"], r["sha256"])
            if r["status"] != "missing":
                conflicts.append(dict(task=task["task"], file=r["file"], status=r["status"]))
                continue
            remaining[key] = [task["task"]]
    proxy = proxy_inventory(ROOT / "analysis/history/data/input_manifest.csv")
    for r in proxy:
        problem = proxy_problem(cache / "proxy", r)
        if problem is None:
            continue
        if problem != "missing":
            conflicts.append(dict(task="proxy", file=r["file"], status=problem))
        elif proxy_problem(cache / "D2", r):
            remaining.setdefault((r["file"], r["sha"]), []).append("proxy")
    missing = [dict(file=k[0], sha256=k[1], used_by=v) for k, v in sorted(remaining.items())]
    if audit:
        write_json(audit, dict(offline=True, tasks=records, missing=missing, conflicts=conflicts))
    print("No provider requests. D1 ready. D4-D7 and all three replays use packaged data.")
    print("Missing unique provider files including the optional proxy:", len(missing))
    need(not conflicts, "Conflicting or incomplete cache entries. Review --audit and keep editions separate.")


def data(tasks, cache, fetch, audit):
    need(not audit or not audit.exists(), "Choose a new --audit filename.")
    need(not fetch or cache, "Use --cache PATH with --fetch.")
    if cache:
        cache = cache.resolve()
        need(not fetch or (cache != ROOT and ROOT not in cache.parents),
             "Keep the observation cache outside the package.")
        need(not cache.exists() or cache.is_dir(), "--cache must be a directory")
    # A provider request is the last resort. Do not mutate a read-only inventory.
    if fetch and set(tasks) & {"D1", "D3"} and (ROOT / "kits/SpaceWx-Wind-PSP.zip").is_file():
        bundled(tasks, cache)
    before = inventory(tasks, cache)
    result = obtain(cache, before) if fetch else []
    items = inventory(tasks, cache) if fetch else before
    show(items)
    if audit:
        write_json(audit, dict(tasks=items, acquisition=result))
    if cache and not all(t["matched"] for t in items):
        raise ValueError("Inputs incomplete. Retry missing files with the same --cache and --fetch. "
                         "For conflicting files use a clean cache or recover the pinned edition. "
                         "See docs/ACCESS.md. D4-D7 remain available offline.")
    return items


def run(a):
    tasks = a.tasks
    ext = [t for t in tasks if t in EXTERNAL]
    need(not a.out.exists(), "Choose a new --out directory.")
    need(not (a.cache or a.calendars or a.fetch) or ext, "D4-D7 need no data options.")
    need(not ext or a.calendars or a.cache, "For D1-D3 give --cache PATH or --calendars PATH.")
    need(not a.fetch or a.cache, "--fetch requires --cache.")
    need(not a.model or a.model.is_file(), "Missing --model adapter.")
    model = a.model.resolve() if a.model else ROOT / "experiments/value/entry.py"
    deps = ["numpy"] + (["pandas", "scipy", "scikit-learn", "xarray", "requests"] if ext else [])
    versions = {}
    for pkg in deps:
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            raise ValueError("Install the scalar dependencies with python -m pip install -r docs/requirements/scalar.txt"
                             if ext else "Install NumPy with python -m pip install numpy==2.2.6")
    root = a.out.resolve()
    root.mkdir(mode=0o700, parents=True)
    cal = a.calendars
    if ext and a.cache:
        data(ext, a.cache, a.fetch, root / "inputs.json")
        cal = root / "calendars"
        call(PRIMARY / "bench.py", "prepare", "--tasks", *ext, "--sources", a.cache, "--out", cal)
    args = ["example", "--tasks", *tasks, "--out", root / "run"]
    if ext:
        args.extend(["--calendars", cal])
    if a.model:
        args.extend(["--model", model])
    if a.note:
        args.extend(["--note", a.note])
    call(PRIMARY / "bench.py", *args)
    primary = root / "run/primary.csv"
    with primary.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    need(sorted(r["task"] for r in rows) == sorted(tasks), "Missing task results")
    if not a.model:
        need(all(abs(float(r["ridge_minus_entry"])) < 1e-8 for r in rows), "Reference score mismatch")
    hashes = {p.relative_to(ROOT).as_posix(): digest(p) for p in
              (Path(__file__).resolve(), PRIMARY/"bench.py", ROOT/"analysis/frozen/panels.csv",
               ROOT/"analysis/tools/adapter.py", ROOT/"spacewx/core.py", ROOT/"spacewx/selection.py",
               ROOT/"experiments/controls/controlled.py", ROOT/"experiments/value/workflow.py",
               ROOT/"spacewx/development.py")}
    receipt = dict(tasks=tasks, python=sys.version.split()[0], packages=versions, adapter_sha256=digest(model),
                   inputs={t:digest(cal/t/"checked.json") for t in ext}, files=hashes,
                   primary_sha256=digest(primary), primary=rows, reference_checked=not a.model)
    write_json(root / "receipt.json", receipt)
    print("\nPrimary losses (lower is better)")
    for r in rows:
        print(r["task"], r["metric"], f"{float(r['score']):.6f}", "verified", r["verified"])
    print("Scores:", primary, "\nReceipt:", root / "receipt.json")


def splits(task, calendars=None):
    """Yield exactly the folds used by the primary scoring adapter, including training screens."""
    need(task in ALL, "Use D1 through D7.")
    sys.path.insert(0, str(ROOT / "experiments/controls"))
    from controlled import Controlled
    from spacewx.core import load_dataset
    if task in ("D4", "D5", "D7"):
        ds = Controlled("KP" if task == "D7" else task)
    elif task in EXTERNAL:
        need(calendars, "Pass --calendars RUN/calendars after preparing the task.")
        calendar = Path(calendars).resolve() / task
        need(json.loads((calendar / "checked.json").read_bytes()).get("status") == "passed",
             "Calendar checks failed. Rebuild from pinned observations.")
        ds = load_dataset(task, calendar)
    else:
        ds = load_dataset(task)
    for fold in ds.splits():
        need(fold.test.y is None, "Unexpected test labels")
        yield fold


def export(a):
    need(not a.out.exists(), "Choose a new --out directory.")
    need(a.calendars or not set(a.tasks).intersection(EXTERNAL),
         "D1-D3 need --calendars PATH. Use run with --cache first.")
    for t in a.tasks:
        template = a.out / t / "template.csv"
        template.parent.mkdir(parents=True)
        call(PRIMARY / "bench.py", "template", t, "--out", template,
             *(["--calendars", a.calendars] if t in EXTERNAL else []))
        with template.open(encoding="utf-8", newline="") as f:
            rows = csv.DictReader(f)
            seen = set()
            for fold in splits(t, a.calendars):
                dest = template.parent / str(fold.fold)
                fold.export(dest, a.format)
                # Each test feature row gets one unambiguous key, even at repeated timestamps.
                with (dest / "calls.csv").open("x", encoding="utf-8", newline="") as out:
                    writer = csv.DictWriter(out, fieldnames=rows.fieldnames)
                    writer.writeheader()
                    test = fold.test
                    for i, (issue, target) in enumerate(zip(test.issue, test.target, strict=True)):
                        r = next(rows, None)
                        need(r and r["issue_utc"] == issue and r["target_utc"] == target,
                             "Test rows disagree with the scoring calendar")
                        key = r["call_id"]
                        need(key not in seen and not r["prediction"], "Duplicate or filled key")
                        seen.add(key)
                        if t == "D3":
                            need(r["panel"] == fold.fold, "Wrong transfer direction")
                        if t in ("D4", "D5", "D6", "D7"):
                            parts = json.loads(key)
                            group = "/".join(parts[3:5]) if t in ("D4", "D5") else parts[-1]
                            need(group == str(test.group[i]), "Mismatched test group")
                        writer.writerow(r)
                print(t, fold.fold, "train", len(fold.train), "validation", len(fold.val),
                      "test", len(fold.test), "no test labels")
            need(next(rows, None) is None and seen, "Template length mismatch")


def proxy_inventory(manifest):
    with manifest.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    need(len(rows) == len({r["file"] for r in rows}) == 108, "Unexpected proxy inventory")
    need(all(r["file"].startswith(("omni2_", "m20", "p20")) for r in rows), "Unexpected proxy source")
    for item in rows:
        name = item["file"]
        need(name and Path(name).name == name and name not in (".", ".."), "Bad inventory path")
    return rows


def proxy_problem(folder, item):
    """Use the same decompressed bytes as analysis/history/rebuild.py."""
    import gzip
    import zlib
    name = item["file"]
    if not folder or not (folder / name).exists():
        return "missing"
    if not (folder / name).is_file():
        return "unreadable"
    try:
        opener = gzip.open if name.endswith(".gz") else open
        size = int(item["bytes"])
        with opener(folder / name, "rb") as src:
            raw = src.read(size + 1)
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != item["sha"]:
            return "different edition"
    except (OSError, EOFError, zlib.error):
        return "unreadable"
    return None


def proxy_status(folder, manifest):
    rows = proxy_inventory(manifest)
    problems = [dict(file=r["file"], status=p, expected_sha256=r["sha"])
                for r in rows if (p := proxy_problem(folder, r))]
    return len(rows), problems


def fetch_proxy_file(folder, item):
    """Create one verified cache entry. Never replace a user's local version."""
    import gzip
    from urllib.request import Request, urlopen
    name, size, url = item["file"], int(item["bytes"]), item["url"]
    monthly = name.endswith(".gz")
    prefix = name == "omni2_2026_Jan-Sep.dat"
    base = ("https://iswa.gsfc.nasa.gov/IswaSystemWebApp/hapi/data?" if monthly else
            "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/")
    need(url.startswith(base) and size > 0, "Unexpected provider or size")
    headers = {"Accept-Encoding": "identity"}
    if prefix:
        headers["Range"] = f"bytes=0-{size - 1}"
    with urlopen(Request(url, headers=headers), timeout=60) as stream:
        # Some servers return a full year even for a range request.
        raw = stream.read(size if prefix else size + 1)
    need(len(raw) == size and hashlib.sha256(raw).hexdigest() == item["sha"],
         "Source differs from the registered bytes. Recover the exact edition from an authorized archive.")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp) / name
        staged.write_bytes(gzip.compress(raw, mtime=0) if monthly else raw)
        install(staged, folder / name)


def prepare_proxy(folder, fetch, audit, reuse_d2=None, workers=1):
    import http.client
    import time
    from urllib.error import HTTPError
    manifest = ROOT / "analysis/history/data/input_manifest.csv"
    rows = proxy_inventory(manifest)
    need(workers in (1, 2, 3), "Choose 1 to 3 workers.")
    if audit:
        need(not audit.exists() and audit.resolve() not in {(folder / r["file"]).resolve() for r in rows},
             "Use a new audit path separate from input files.")
    need(not folder.exists() or folder.is_dir(), "Use a directory for --source")
    if reuse_d2:
        need((reuse_d2 / "D2").is_dir(), "--reuse-d2 expects the parent of D2.")
        need(folder.resolve() != (reuse_d2 / "D2").resolve(), "Use a separate proxy folder.")
        if audit:
            need((reuse_d2 / "D2").resolve() not in audit.resolve().parents, "Keep audits outside D2.")
    if fetch or reuse_d2:
        need(ROOT != folder.resolve() and ROOT not in folder.resolve().parents,
             "Keep your private proxy cache outside the package.")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)

    def check_item(item):
        name = item["file"]
        problem = proxy_problem(folder, item)
        record = dict(file=name, url=item["url"], expected_sha256=item["sha"],
                      bytes=int(item["bytes"]), status=problem or "verified")
        if problem != "missing":
            return record
        if reuse_d2 and item["product"] == "OMNI2":
            source = reuse_d2 / "D2"
            if proxy_problem(source, item) is None:
                # Copy rather than link so editing one cache cannot change the other.
                with tempfile.TemporaryDirectory(dir=folder) as tmp:
                    staged = Path(tmp) / name
                    staged.write_bytes((source / name).read_bytes())
                    need(proxy_problem(Path(tmp), item) is None, "D2 changed while copying " + name)
                    install(staged, folder / name)
                record["status"] = "reused"
                return record
        if fetch:
            for attempt in range(2):
                try:
                    fetch_proxy_file(folder, item)
                    record["status"] = proxy_problem(folder, item) or "fetched"
                    break
                except (OSError, ValueError, http.client.HTTPException) as exc:
                    transient = not isinstance(exc, ValueError) and (
                        not isinstance(exc, HTTPError) or exc.code in {408, 500, 502, 503, 504})
                    if transient and not attempt:
                        time.sleep(1)
                        continue
                    record.update(status="failed", reason=str(exc))
                    break
        return record

    records = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, record in enumerate(pool.map(check_item, rows), 1):
            records.append(record)
            if fetch and (i % 10 == 0 or i == len(rows)):
                print(f"Checked {i}/{len(rows)} proxy inputs", flush=True)
    failed = [r for r in records if r["status"] not in ("verified", "fetched", "reused")]
    count = len(records) - len(failed)
    if audit:
        write_json(audit, dict(manifest_sha256=digest(manifest), verified=count, files=records))
    print(f"Proxy inputs verified: {count}/{len(records)}. Reused from D2: "
          f"{sum(r['status'] == 'reused' for r in records)}. Newly fetched: "
          f"{sum(r['status'] == 'fetched' for r in records)}.")
    for r in failed[:3]:
        print(r["file"], r["status"], r.get("reason", ""))
    if failed:
        raise ValueError("Use --audit FILE for details. After reviewing provider terms, --fetch requests "
                         "missing files only. Keep revised copies separate. See analysis/history/REBUILD.md.")
    print("Next, run python wxbench.py doctor proxy --source with the same folder.")


def doctor(args):
    """Read-only readiness check. Never download inputs, import models or run a score."""
    import shlex
    route = args.route
    need(args.source is None or route == "proxy", "--source is only for proxy")
    need(args.cache is None or route in EXTERNAL, "--cache is only for D1, D2 and D3")
    actions = []
    issues = []
    packages = {}
    inputs, inspected = 0, 0
    if sys.version_info[:2] != (3, 11):
        actions.append("Use Python 3.11 to match the reference environment.")
    pins = []
    if route in ("solve", "omni"):
        pins = ["numpy==2.2.6"]
    if route in EXTERNAL or route == "proxy":
        req = "docs/requirements/proxy.txt" if route == "proxy" else "docs/requirements/scalar.txt"
        pins = [v.strip() for v in (ROOT / req).read_text().splitlines()
                if v.strip() and not v.startswith("#")]
    for pin in pins:
        name, expected = pin.split("==")
        try:
            found = metadata.version(name)
        except metadata.PackageNotFoundError:
            found = None
        packages[name] = dict(expected=expected, found=found)
    if any(p["expected"] != p["found"] for p in packages.values()):
        install = "-r " + req if route in EXTERNAL or route == "proxy" else "numpy==2.2.6"
        actions.append("In a fresh environment run python -m pip install " + install)
    checksum = ROOT / "SHA256SUMS"
    if checksum.is_file():
        seen = set()
        for line in checksum.read_text(encoding="utf8").splitlines():
            expected, rel = line.split("  ", 1)
            file = (ROOT / rel).resolve()
            need(ROOT in file.parents and rel not in seen, "Unexpected starter manifest path")
            seen.add(rel)
            if not file.is_file() or digest(file) != expected:
                issues.append(dict(file=rel, status="missing or changed starter file"))
        required = {"wxbench.py", "frozen.py", "kits/SpaceWx-Bench-Frozen.zip",
                    "analysis/frozen/panels.csv", "analysis/warnings/trial.py"}
        need(required <= seen, "Incomplete starter manifest. Extract a clean copy.")
        inspected = len(seen)
        if issues:
            actions.append("Extract a clean starter in a new folder. Keep your own adapter outside it.")
    else:
        need((ROOT / "experiments/support/SHA256SUMS").is_file(),
             "Missing starter manifest. Extract the complete ZIP.")
    def quote(path):
        return subprocess.list2cmdline([str(path)]) if os.name == "nt" else shlex.quote(str(path))
    if route == "proxy":
        inputs, problems = proxy_status(args.source, ROOT / "analysis/history/data/input_manifest.csv")
        issues.extend(problems)
        if problems:
            actions.append("Check missing inputs with python wxbench.py proxy --source DIR --audit FILE. See analysis/history/REBUILD.md. "
                           "For the published counts without those files, use python wxbench.py coverage.")
        command = "trial --source " + quote(args.source or "../inputs") + " --out ../proxy"
    elif route in EXTERNAL:
        task, = inventory([route], args.cache)
        inputs = len(task["items"])
        for row in task["items"]:
            if row.get("status") != "ok":
                issues.append(dict(file=row["file"], status=row.get("status", "no cache supplied")))
        if not task["matched"]:
            actions.extend(task["errors"])
            actions.append("Use the parent cache folder with --cache. See docs/ACCESS.md for " + route + ".")
        command = "run --tasks " + route + " --cache " + quote(args.cache or "../observations") + " --out ../result"
    else:
        command = {"coverage": "coverage", "solve": "coverage --solve",
                   "omni": "trial --omni --out ../demo"}[route]
    result = dict(route=route, ready=not actions and not issues, python=sys.version.split()[0],
                  packages=packages, starter_files_checked=inspected, registered_inputs=inputs,
                  problems=issues, actions=actions, next_command="python wxbench.py " + command)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("SpaceWx-Bench |", route, "|", "READY" if result["ready"] else "NEEDS ATTENTION")
        print("Python", result["python"], "|", f"{inspected} starter files checked" if inspected
              else "Repository checkout (no starter ZIP check)", "|", inputs, "registered inputs")
        for name, pair in packages.items():
            print(" ", name, pair["found"] or "missing", "(reference", pair["expected"] + ")")
        for item in issues[:4]:
            print(" ", item["file"], "-", item["status"])
        if len(issues) > 4:
            print(" ", len(issues) - 4, "more. Add --json for the full list.")
        for instruction in actions:
            print(" ", instruction)
        if result["ready"]:
            print("Next command (use a new output folder if applicable)")
            print(result["next_command"])
    if not result["ready"]:
        raise SystemExit(1)


def paper(argv, coverage=False):
    from analysis.tools.frozen import summary, reproduce
    parser = argparse.ArgumentParser(description="Check the pre-test Frozen release offline")
    parser.add_argument("--solve" if coverage else "--resample", dest="recompute", action="store_true",
                        help="Recompute paired tests and storm bounds with NumPy 2.2.6")
    parser.add_argument("--all-pairs", action="store_true", help="Include 110 OMNI service comparisons")
    parser.add_argument("--out", type=Path, help="Recompute and retain results in a new folder")
    a = parser.parse_args(argv)
    summary()
    if a.recompute or a.out or a.all_pairs:
        reproduce(call, a.out, a.all_pairs)


def images(argv):
    """Use a separately supplied, verified image kit. No downloads or data transfer."""
    parser = argparse.ArgumentParser(description=images.__doc__)
    parser.add_argument("action", choices=("check", "example", "score", "submit", "train"))
    parser.add_argument("--kit", type=Path, default=ROOT / "kits/SpaceWx-Bench-Images.zip",
                        help="Local SpaceWx-Bench-Images.zip or its inner SpaceWx-Images.zip")
    parser.add_argument("--out", type=Path, help="New output folder outside the kit")
    parser.add_argument("--entry", type=Path, help="Image contributions for submit")
    parser.add_argument("--bounds", action="store_true", help="Replay paired outages with g++")
    a = parser.parse_args(argv)
    if (a.action == "submit") != bool(a.entry):
        parser.error("--entry is required for submit only")
    if (a.action != "check") != bool(a.out):
        parser.error("Pass a new --out for every action except check")
    if a.bounds and a.action not in ("score", "submit", "train"):
        parser.error("--bounds requires score, submit or train")
    if a.out and a.out.exists():
        parser.error("Choose a fresh output folder.")
    if a.entry and not a.entry.is_file():
        parser.error("Missing --entry file")
    if not a.kit.is_file():
        parser.error("Supply the separate local image kit. No download attempted.")
    import io
    expected = "1dc762b21057322f1ec9467a171f4e9e21724bc4796e08030270e962a0cb2bdc"
    content = a.kit.read_bytes()
    if hashlib.sha256(content).hexdigest() == "f9b109ca1b8cec2c0d37f39b22c2f3b4dfcf48b9651a42bb59278a731b53d573":
        with ZipFile(io.BytesIO(content)) as outer:
            content = outer.read("SpaceWx-Bench-Images/SpaceWx-Images.zip")
    need(hashlib.sha256(content).hexdigest() == expected, "Image kit SHA-256 mismatch")
    with tempfile.TemporaryDirectory() as temp:
        with ZipFile(io.BytesIO(content)) as bundle:
            bundle.extractall(temp)
        options = [a.action]
        if a.out:
            options += ["--out", str(a.out.resolve())]
        if a.entry:
            options += ["--entry", str(a.entry.resolve())]
        if a.bounds:
            options.append("--bounds")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "SOLAR_ASSETS", "D27")}
        env["PYTHONUTF8"] = "1"
        subprocess.run([sys.executable, "-B", "images.py", *options],
                       cwd=Path(temp) / "SpaceWx-Images", env=env, check=True)


def main(argv):
    if argv and argv[0] == "images":
        return images(argv[1:])
    if argv and argv[0] == "link":
        return call(ROOT / "analysis/paper/link.py", *argv[1:])
    if argv and argv[0] == "paper":
        return paper(argv[1:])
    if argv and argv[0] == "trial":
        return call(ROOT / "analysis/warnings/trial.py", *argv[1:])
    if argv and argv[0] in {"score", "template", "validation-template", "replay"}:
        call(PRIMARY / "bench.py", *argv)
        return
    if argv and argv[0] == "matched":
        return call(ROOT / "analysis/warnings/matched.py", *argv[1:])
    if argv and argv[0] == "tradeoff":
        return call(ROOT / "analysis/warnings/tradeoff.py", *argv[1:])
    if argv and argv[0] == "coverage":
        return paper(argv[1:], coverage=True)
    if argv and argv[0] == "storm":
        call(PRIMARY / "try_forecast.py", "--replay", *argv[1:])
        return
    p = argparse.ArgumentParser(description=__doc__, epilog="Also: template, validation-template, score, storm (D7 to R1), replay (R1 storms, R2 radio flux, R3 flare days). See docs/START-HERE.md.")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("images", help="Run a separately supplied local SUVI kit (optional)")
    sub.add_parser("catalog", help="List seven forecast tasks and their paper replay IDs")
    q = sub.add_parser("offline", help="Install packaged inputs into a private cache and audit the rest")
    q.add_argument("--cache", required=True, type=Path, help="Directory outside this package")
    q.add_argument("--audit", type=Path, help="Write a new JSON inventory, including missing editions")
    q = sub.add_parser("proxy", help="Check 108 historical files offline or fetch missing copies on request")
    q.add_argument("--source", type=Path, required=True, help="Private flat folder for the proxy files")
    q.add_argument("--reuse-d2", type=Path, help="Copy matching files from D2 under this observation cache")
    q.add_argument("--workers", type=int, choices=(1, 2, 3), default=3, help="Maximum concurrent checks (default 3)")
    q.add_argument("--audit", type=Path, help="New JSON receipt with provider URLs, expected hashes and status")
    q.add_argument("--fetch", action="store_true", help="Request missing files only after checking provider terms")
    q = sub.add_parser("doctor", help="Check local prerequisites without downloading, training or scoring")
    q.add_argument("route", nargs="?", choices=("coverage", "solve", "omni", "proxy", *EXTERNAL),
                   default="coverage", help="Choose a workflow. The default checks the offline example.")
    source = q.add_mutually_exclusive_group()
    source.add_argument("--source", type=Path, help="Flat folder with 108 proxy inputs")
    source.add_argument("--cache", type=Path, help="Parent of the D1, D2 or D3 input folder")
    q.add_argument("--json", action="store_true", help="List all issues in JSON for automation")
    sub.add_parser("link", help="Follow one fitted D7 predictor into R1 on OMNI")
    sub.add_parser("paper", help="Recount paper tables and paired tests offline")
    sub.add_parser("trial", help="Verify a model, shuffled CSV and outage replay on OMNI or proxy data")
    sub.add_parser("matched", help="Score your model under Table 6 on packaged OMNI or prepared proxy inputs")
    sub.add_parser("tradeoff", help="Reproduce the budget and measurement-delay comparisons")
    sub.add_parser("coverage", help="Reproduce the matched warning example (add --solve for outage bounds)")
    sub.add_parser("check", help="Verify packaged evidence offline, standard library only")
    for key in ("data", "run"):
        q = sub.add_parser(key, help="Check or recover pinned inputs" if key == "data" else "Prepare calendars, fit and score")
        q.add_argument("--tasks", nargs="+", choices=EXTERNAL if key == "data" else ALL,
                       default=EXTERNAL if key == "data" else ["D7"])
        g = q.add_mutually_exclusive_group()
        g.add_argument("--cache", type=Path, help="Source folder with task subfolders, outside the kit")
        q.add_argument("--fetch", action="store_true", help="Contact providers for missing inputs only")
        if key == "data":
            q.add_argument("--audit", type=Path, help="New JSON report, including missing or conflicting inputs")
        else:
            g.add_argument("--calendars", type=Path, help="Reuse prepared calendars")
            q.add_argument("--out", type=Path, required=True)
            q.add_argument("--model", type=Path, help="Trusted Python adapter defining candidates(task)")
            q.add_argument("--note", default="")
    q = sub.add_parser("export", help="Export screened feature matrices, split manifests and CSV keys")
    q.add_argument("--tasks", nargs="+", choices=ALL, default=["D7"])
    q.add_argument("--format", choices=["npz", "csv"], default="npz")
    q.add_argument("--out", type=Path, required=True)
    q.add_argument("--calendars", type=Path)
    a = p.parse_args(argv)
    if a.action == "catalog":
        return call(ROOT / "experiments/resource/catalog.py")
    if a.action == "offline":
        return offline(a.cache, a.audit)
    if a.action == "proxy":
        return prepare_proxy(a.source, a.fetch, a.audit, a.reuse_d2, a.workers)
    if a.action == "doctor":
        return doctor(a)
    if a.action == "check":
        return check()
    need(len(set(a.tasks)) == len(a.tasks), "Repeated task")
    if a.action == "export":
        return export(a)
    if a.action == "data":
        data(a.tasks, a.cache, a.fetch, a.audit)
    else:
        run(a)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, ImportError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"SpaceWx-Bench: {exc}")
