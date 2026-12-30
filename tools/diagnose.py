"""Diagnose a D7 adapter or D6 submission with the frozen SpaceWx Starter."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

NAME = "SpaceWx-Bench-Start.zip"
SHA = "9f9fa9347eced3b1fc540b1eca2e7963a14803eaa7b7043719ae4a8590ec74b6"
COMMIT = "0bcb7770b4a810333e609bb7bc9543a3e8b816b8"
URL = f"https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/{COMMIT}/kits/{NAME}"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(path, data):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)


def extract(a, kit):
    candidates = [Path(NAME), Path(__file__).resolve().parent.parent / "kits" / NAME]
    archive = a.kit or next((p for p in candidates if p.is_file()), candidates[0])
    if a.fetch and not archive.exists():
        print("Downloading verified Starter from", URL, flush=True)
        with urlopen(URL, timeout=60) as src:
            blob = src.read()
        check(hashlib.sha256(blob).hexdigest() == SHA, "Unexpected download. Nothing saved.")
        with archive.open("xb") as f:
            f.write(blob)
    check(archive.is_file(), f"Supply --kit PATH to {NAME} or use --fetch.")
    with archive.open("rb") as f:
        check(hashlib.file_digest(f, "sha256").hexdigest() == SHA,
              f"Wrong Starter checksum for {archive}. Use the ZIP linked in the guide.")
        f.seek(0)
        with ZipFile(f) as z:
            z.extractall(kit)


def intact(label, report, quiet, scores, cap):
    import numpy as np
    q = [report["q24"], report["q48"]]
    used = int((scores[:, quiet] > np.array(q)[:, None]).any(axis=0).sum())
    check(used == report.get("used", used), "Validation usage differs from official scorer")
    entry = [r for r in report["annual"] if r["service"] == "Entry"]
    return dict(policy=label, used=used, cap=cap, status="OVER" if used > cap else "within",
                hits=sum(r["hits"] for r in entry), false_h=sum(r["false_hours"] for r in entry),
                q24=q[0], q48=q[1])


def notice_table(folder, ref):
    ledger = rows(folder / "events.csv")
    def series(name):
        data = [r for r in ledger if r["model"] == name]
        notices = {r["onset"]: int(r["notice_h"]) for r in data}
        check(len(data) == len(notices) == 104, "Missing or duplicate storm")
        return notices
    user, other = series("User"), series(ref)
    check(user.keys() == other.keys(), "Different storm calendars")
    result = []
    for hours in (12, 24, 48):
        a, b = [{k for k, v in d.items() if v >= hours} for d in (user, other)]
        result.append(dict(hours=hours, entry=len(a), reference=len(b), both=len(a & b),
                           gained=len(a - b), lost=len(b - a)))
    return result


def gap_table(folder, ref):
    endpoints = [r for r in rows(folder / "endpoints.csv") if r["left"] == ref
                 and r["right"] == "User" and r["metric"] == "H" and r["runs"] == "2"]
    result = []
    for year in ("2025", "2026"):
        pair = {r["side"]: r for r in endpoints if r["year"] == year}
        low, high = pair["min"], pair["max"]
        check(low["intact"] == high["intact"], "Inconsistent intact scores")
        result.append(dict(window=year, intact=int(low["intact"]), minimum=int(low["endpoint"]),
                           maximum=int(high["endpoint"]), missing_at_min=int(low["n_lost"])))
    return result


def table(data, keys):
    def line(vals):
        return "| " + " | ".join(map(str, vals)) + " |"
    return "\n".join([line(keys), line(["---"] * len(keys))] +
                     [line(f"{r[k]:.6g}" if isinstance(r[k], float) else r[k] for k in keys)
                      for r in data])


def forecast(p, metric):
    return (f"{metric} on {p['verified']:,} verified forecasts · entry **{p['entry']:.6f}**, "
            f"ridge **{p['ridge']:.6f}**. Ridge minus entry {p['gain']:+.6f}, "
            f"paired 95% interval [{p['lo']:.6f}, {p['hi']:.6f}]. "
            "Positive favors the entry. The scorer resamples 28-day blocks within year.")


def storms(a, out, run):
    from controlled import Controlled
    from entry_review import validate_keys
    from wx_metrics import join_leads
    link = out / "linked"
    run("link", "--out", link, *(["--model", a.model] if a.model else []))
    run("score", "D7", "--csv", link / "calls.csv", "--validation", link / "valid.csv",
        "--out", out / "calibrated")
    warning = link / "warning"
    if a.against != "Bulletin":
        warning = out / "comparison"
        run("matched", "--omni", "--csv", link / "options.csv", "--against", a.against,
            "--out", warning)
    source = warning.relative_to(out).as_posix()
    info = read(link / "summary.json")
    raw = read(link / "forecast/evaluation.json")
    calibrated = read(out / "calibrated/evaluation.json")
    check(raw["paired"] == calibrated["paired"], "Different forecasts across policies")
    v = Controlled("KP").split.val
    valid, _ = validate_keys("D7", v, using=link / "valid.csv")
    _, index, scores = join_leads(v.issue, v.target, v.x[:, 2], valid)
    quiet = v.y[index[0]] == 0
    cap = int(quiet.sum()) * 5 // 100
    policies = [intact(name, data["R1"], quiet, scores, cap)
                for name, data in [("D7 transferred", raw), ("D7 calibrated", calibrated)]]
    limits = {r["model"]: r for r in rows(warning / "thresholds.csv")}
    totals = {r["model"]: r for r in rows(warning / "scores.csv") if r["year"] == "all"}
    for name in ("User", a.against):
        q, t = limits[name], totals[name]
        check(int(q["negative"]) == quiet.sum() and int(q["used"]) == cap,
              "R1 validation budgets do not match")
        policies.append(dict(policy="R1 " + name, used=cap, cap=cap, status="matched",
                             hits=int(t["H"]), false_h=int(t["F"]),
                             q24=float(q["q24"]), q48=float(q["q48"])))
    notices = notice_table(warning, a.against)
    gaps = gap_table(warning, a.against)
    check(notices[0]["entry"] == info["hits"] == policies[2]["hits"]
          and info["false_hours"] == policies[2]["false_h"]
          and notices[0]["reference"] == policies[3]["hits"], "R1 ledger mismatch")
    lo, hi = [sum(r[k] for r in gaps) for k in ("minimum", "maximum")]
    save(out / "policies.csv", policies)
    save(out / "notice.csv", notices)
    save(out / "outages.csv", gaps)
    message = ("**Over budget.** The transferred cutoffs exceed the validation allowance. "
               if policies[0]["status"] == "OVER" else "")
    text = [
        "# D7 forecast and R1 warning review",
        f"**Compare the two R1 rows.** Retrospective OMNI · "
        f"{'custom adapter' if a.model else 'ridge example'} vs {a.against}. "
        "These replays cannot establish live receipt times.",
        forecast(raw["paired"], "D7 24 h Brier"),
        "## Which counts can I compare?",
        table(policies, ["policy", "used", "cap", "status", "hits", "false_h"]),
        message + f"Used counts distinct quiet validation targets out of {int(quiet.sum()):,} across both leads. "
        "The cap is 5%. Hits require at least 12 hours of notice. False hours are measured on test.",
        "D7 uses the entry even on missing bulletins. The first row transfers Fusion cutoffs. "
        "The second calibrates on your validation predictions. Strict thresholds can leave budget unused. "
        f"R1 excludes {info['unpaired']} calls, shares a fallback on {info['fallbacks']} calls "
        "and breaks ties to match validation usage. Changes across rows include policy changes.",
        f"[Cutoffs](policies.csv) · [R1 tie rules]({source}/thresholds.csv) · "
        "[Forecast intervals](linked/forecast/paired.csv) · [Call paths](linked/calls_by_path.csv)",
        f"## How early? User vs {a.against} on 104 storms",
        table(notices, list(notices[0])),
        "Hours are minimum notice before onset. Gained and lost count different events. "
        f"[Event times]({source}/events.csv) · [Test costs by window]({source}/scores.csv)",
        "## What if both services lose the same files?",
        f"User minus {a.against} at 12 h ranges from **{lo:+d} to {hi:+d} storms** across both windows. "
        "Each window allows up to 5% of files in at most two runs. These are attainable extremes "
        "on this archive, not probabilities or confidence intervals.",
        table(gaps, list(gaps[0])),
        f"[File lists]({source}/endpoints.csv) · [Event changes at the minimum]({source}/changes.csv). "
        "Select runs=2 and metric=H in endpoints. Other metrics can use different files."
    ]
    return text, dict(selected=info["selected"], reference=a.against, source=source, forecast=raw["paired"],
                      policies=policies, notice=notices, outages=gaps, hit_gap_range=[lo, hi])

def flux(a, out, run):
    import numpy as np
    from entry_review import load_dataset, panels, reference
    ds = load_dataset("D6")
    split, = list(ds.splits())
    test = split.test
    check(list(test.columns) == ["current", "forecast", "prior", "reserve", "lead_h"],
          "Unexpected D6 columns")
    current, issued, _, reserve, lead = test.x.T
    keep = np.isfinite(current)
    persistence = np.where(keep, current, reserve)
    bulletin = np.where(keep, issued, reserve)
    check(np.isfinite([persistence, bulletin]).all(), "Missing baseline")
    submission = a.csv or out / "persistence.csv"
    if not a.csv:
        run("template", "D6", "--out", out / "template.csv")
        template = rows(out / "template.csv")
        for r, p, issue, target in zip(template, persistence, test.issue, test.target, strict=True):
            check((r["issue_utc"], r["target_utc"]) == (issue, target), "Unexpected row order")
            r["prediction"] = float(p)
        save(submission, template)
    dest = out / "forecast"
    run("score", "D6", "--csv", submission, "--out", dest)
    check(sha(submission) == read(dest / "receipt.json")["sha256"], "Submission changed")
    score = read(dest / "evaluation.json")["paired"]
    by_key = {(r["issue_utc"], r["target_utc"]): float(r["prediction"]) for r in rows(submission)}
    entry = np.array([by_key[k] for k in zip(test.issue, test.target)])
    ridge, _ = reference("D6", [split])
    truth = np.full(len(test.x), np.nan)
    for i, _, target, _, y in panels("D6", ds, [split]):
        check(target == test.target[i], "Misaligned verification date")
        truth[i] = float(y)
    check(np.isfinite(truth).all() and len(by_key) == len(entry) == score["verified"],
          "Incomplete D6 verification")
    low, high = map(float, (split.train.y.min(), split.train.y.max()))
    states = {"all": np.ones(len(entry), bool), "below": current < low,
              "inside": (current >= low) & (current <= high),
              "above": current > high, "missing": ~keep}
    errors = {k: abs(p - truth) for k, p in dict(entry=entry, ridge=ridge,
                                                 bulletin=bulletin, persistence=persistence).items()}
    for k in ("entry", "ridge"):
        check(abs(errors[k].mean() - score[k]) < 1e-9, "D6 primary mismatch")
    data = []
    for h in ["all", *np.unique(lead).astype(int)]:
        for state, group in states.items():
            idx = group if h == "all" else group & (lead == h)
            data.append(dict(lead=str(h), state=state, n=int(idx.sum()),
                             **{k: float(e[idx].mean()) if idx.any() else None for k, e in errors.items()}))
    save(out / "states.csv", data)
    text = [
        "# D6 radio flux review",
        "**Entry** · " + ("submitted CSV" if a.csv else "persistence example"),
        forecast(score, "F10.7 MAE (sfu)"),
        f"## Does error change outside the training label range [{low:g}, {high:g}] sfu?",
        table([r for r in data if r["lead"] == "all" and r["n"]], list(data[0])),
        "Each row groups requests by the current value available at issue. Inside includes both "
        "boundaries. The missing group stays separate. Bulletin and persistence use reserve there. "
        "The submitted predictions are unchanged. Each MAE uses the same rows as its comparators.",
        "These splits describe the fitted models. High error alone cannot identify a mechanism. "
        "The overall interval keeps the three leads of a target day together.",
        "[All groups by lead](states.csv) · [Paired intervals](forecast/paired.csv) · "
        "[Scorer report](forecast/evaluation.md). Empty groups have count zero and no MAE."
    ]
    return text, dict(forecast=score, training_range=[low, high], states=data)


def page(blocks):
    """Render only the headings, tables and local links emitted above."""
    from html import escape
    import re
    html = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SpaceWx-Bench | Prediction review</title>
<style>
body{margin:auto;padding:2.5rem 5%;max-width:900px;color:#152e42;background:#f6f8fa;
font:16px/1.55 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header{color:#076762;font-weight:700;letter-spacing:.12em;font-size:.8rem}
h1,h2{line-height:1.2;letter-spacing:-.025em}h2{font-size:1.28rem;margin-top:2rem}
a{color:#075e81;text-underline-offset:3px}div{overflow:auto;border:1px solid #d6dde3;border-radius:8px}
table{border-collapse:collapse;width:100%;background:white;font-size:.93rem}
th,td{text-align:right;padding:.6rem .85rem;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{background:#183c52;color:white}
td{border-top:1px solid #e3eaf0}tr.matched{background:#e1f4ee}tr.over{background:#fff0e0;color:#8e3007;font-weight:700}
</style><body><header>SPACEWX-BENCH &nbsp; / &nbsp; MODEL REVIEW</header>"""]
    for block in blocks:
        if block.startswith("|"):
            html.append("<div><table>")
            for i, row in enumerate(block.splitlines()):
                if i == 1:
                    continue
                tag = "td" if i else "th"
                cells = [s.strip() for s in row.strip("|").split("|")]
                style = "over" if "OVER" in cells else "matched" if "matched" in cells else ""
                html.append(f'<tr class="{style}">' + "".join(
                    f"<{tag}>{escape(s)}</{tag}>" for s in cells) + "</tr>")
            html.append("</table></div>")
        else:
            tag = "h1" if block.startswith("# ") else "h2" if block.startswith("## ") else "p"
            s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escape(block.lstrip("# ")))
            s = re.sub(r"\[([^\]]+)\]\(([a-zA-Z0-9_/]+\.(?:csv|md))\)", r'<a href="\2">\1</a>', s)
            html.append(f"<{tag}>{s}</{tag}>")
    html.append('<p><a href="diagnostics.json">Machine-readable results and run details</a></p></body></html>')
    return "\n".join(html)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--out", type=Path, required=True, help="New output directory")
    common.add_argument("--kit", type=Path, help="Path to the pinned Starter ZIP")
    common.add_argument("--fetch", action="store_true", help="Download the Starter if absent")
    sub = parser.add_subparsers(dest="task", required=True)
    d7 = sub.add_parser("D7", parents=[common], help="Forecast, notice and outage diagnostics")
    d7.add_argument("--model", type=Path, help="Trusted Python adapter with candidates('D7')")
    d7.add_argument("--against", choices=["Bulletin", "Probability"], default="Bulletin")
    d6 = sub.add_parser("D6", parents=[common], help="Flux error by lead and current state")
    d6.add_argument("--csv", type=Path, help="Filled D6 template, default is persistence")
    a = parser.parse_args()
    out = a.out.resolve()
    check(sys.version_info >= (3, 11), "Use Python 3.11 with NumPy 2.2.6.")
    check(not out.exists(), "Choose a new --out directory. Existing results are kept.")
    source = a.model if a.task == "D7" else a.csv
    if source:
        check(source.is_file(), f"Missing input {source}")
    digest = sha(source) if source else None
    os.environ.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1",
                      OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    import numpy as np
    check(np.__version__ == "2.2.6", "Install the pinned scorer dependency: python -m pip install numpy==2.2.6")
    with tempfile.TemporaryDirectory() as temp:
        kit = Path(temp).resolve()
        extract(a, kit)
        sys.path[:0] = [str(kit / p) for p in ("analysis/primary", "experiments/controls", "")]
        out.mkdir(parents=True)

        def run(*args):
            print("Running", args[0], flush=True)
            result = subprocess.run([sys.executable, "-B", kit / "wxbench.py", *args],
                                    stdout=subprocess.PIPE)
            if result.returncode:
                sys.stderr.write(result.stdout.decode("utf8", errors="replace"))
                result.check_returncode()

        text, data = (storms if a.task == "D7" else flux)(a, out, run)
    check(not source or sha(source) == digest, "Input changed during scoring")
    data.update(task=a.task, starter_sha256=SHA, script_sha256=sha(Path(__file__)),
                python=sys.version.split()[0], numpy=np.__version__, submission_sha256=digest)
    (out / "diagnostics.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")
    (out / "report.md").write_text("\n\n".join(text) + "\n", encoding="utf8")
    print("\n" + text[2] + "\n" + text[4])
    (out / "report.html").write_text(page(text), encoding="utf8")
    print("Open", out / "report.html")


if __name__ == "__main__":
    try:
        main()
    except (ImportError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"SpaceWx diagnostics: {exc}")
