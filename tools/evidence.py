"""Read released aggregates, check the paper contrasts and build a portable report."""
import argparse
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "experiments" / "comparisons"


def select(path, **query):
    with (BASE / path).open(encoding="utf-8-sig", newline="") as stream:
        return [r for r in csv.DictReader(stream) if all(r[k] == str(v) for k, v in query.items())]


def one(path, **query):
    rows = select(path, **query)
    if len(rows) != 1:
        raise ValueError(f"{path} expected one row for {query}, found {len(rows)}")
    return rows[0]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def evidence():
    result = {"dst": {}, "archives": {}, "kp": {}}
    for year in ("both", "2023", "2024"):
        rows = []
        for scope in ("all", "any_external", "latest", "external"):
            r = one("external/dst.csv", year=year, scope=scope)
            gap = float(r["ridge_full"]) - float(r["tree_full"])
            check(math.isclose(gap, float(r["model_full"]), abs_tol=1e-10), "D2 gap mismatch")
            rows.append(dict(scope=scope, calls=int(r["calls"]), storm=int(r["storm"]), gap=gap))
        entry = dict(rows=rows, reduction=rows[0]["gap"]-rows[-1]["gap"])
        for key in ("calls", "storm"):
            entry[key] = rows[-1][key] / rows[0][key]
        u = one("external/uncertainty.csv", year=year, base="all", metric="model_full")
        check(math.isclose(entry["reduction"], float(u["all_minus_external"]), abs_tol=1e-10), "Paired shift mismatch")
        entry["interval"] = [float(u[k]) for k in ("low", "high")]
        for model in ("ridge", "tree"):
            r = one("external/substitute.csv", year=year, model=model)
            check(int(r["kept"]) == rows[-1]["calls"], "Substitution support mismatch")
            entry[model] = float(r["substituted"]) - float(r["subset"])
        result["dst"][year] = entry
    for year in (2024, 2025, 2026):
        pairs = []
        for common in (0, 1):
            pair = {}
            for source in ("NOAA", "IEM"):
                r = one("../atlas/archive/common.csv", task="R1", year=year, rule="cal23",
                        source=source, common=common, extra5=0)
                pair[source] = {k: int(r[k]) for k in ("H", "F", "available", "unequal_values")}
            pairs.append(pair)
        result["archives"][str(year)] = pairs
    for year in (2025, 2026):
        r = one("translation.csv", task="R1", year=year, scenario="available", effect="info_ridge")
        result["kp"][str(year)] = [int(r["extra_hits"]), int(r["extra_false"])]
    hits, hours = map(sum, zip(*result["kp"].values()))
    result["break_even_hours_per_hit"] = hours / hits
    check((hits, hours) == (10, 423), "Service contrast mismatch")
    check(result["archives"]["2024"][1]["NOAA"] == result["archives"]["2024"][1]["IEM"], "Matched archive audit failed")
    check(round(result["dst"]["both"]["reduction"], 3) == 0.603, "D2 reduction mismatch")
    return result


def report(data):
    dst, archives = [], []
    for i, (year, r) in enumerate(data["dst"].items()):
        rows = r["rows"]
        label = "2023–24" if year == "both" else year
        dst.append(f'<input name="period" id="s{i}" type="radio" {"checked" if not i else ""}><label for="s{i}">{label}</label>')
        body = ""
        for title, row in zip(("All forecasts", "At least one hour", "Latest hour", "All 24 hours"), rows):
            body += f'<tr><th scope="row">{title}</th><td>{row["calls"]:,}</td><td>{row["storm"]}</td><td>{row["gap"]:+.3f}</td></tr>'
        low, high = r["interval"]
        dst.append(f"""<div class="panel"><div class="stats">
        <div><strong>{r['calls']:.1%}</strong> of forecasts retained</div>
        <div><strong>{r['storm']:.1%}</strong> of severe times retained</div></div>
        <table><thead><tr><th>External history</th><th>Calls</th><th>Severe</th><th>Gap (nT)</th></tr></thead><tbody>{body}</tbody></table>
        <p>Gap reduction <b>{r['reduction']:+.3f} nT</b> with a 95% paired interval of [{low:.3f}, {high:.3f}].</p>
        <p>On the retained calls, substituting speed, density and Bz changes RMSE by {r['ridge']:+.6f} nT for ridge and {r['tree']:+.6f} nT for LightGBM.</p></div>""")
    for year, pairs in data["archives"].items():
        for name, p in zip(("All slots", "Shared slots"), pairs):
            a, b = p["NOAA"], p["IEM"]
            archives.append(f'<tr><th scope="row">{year} · {name}</th><td>{a["H"]} / {b["H"]}</td><td>{a["F"]} / {b["F"]}</td></tr>')
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SpaceWx-Bench | Two checks on forecast coverage</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:850px;padding:4vw 5vw 48px;font:16px/1.55 system-ui;color:#142f45}
small{color:#00645a;font-weight:700;letter-spacing:.07em}h1,h2{line-height:1.14;letter-spacing:-.025em}h1{font-size:clamp(32px,5vw,48px);margin:.35em 0}h2{font-size:24px}
section{padding:16px 0;border-top:2px solid #bdd3da;margin-top:26px}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:clamp(12px,2vw,15px)}
td,th{text-align:right;padding:9px 4px;border-bottom:1px solid #ccd8df}th:first-child{text-align:left}thead{background:#e6f1f4}
label{padding:5px 9px;cursor:pointer;border:1px solid #8daab6;border-radius:6px;margin-right:6px;font-size:14px}
input{position:absolute;opacity:0}input:checked+label{background:#00675b;color:white}input:focus-visible+label{outline:3px solid #d17c30}
.panel{display:none;order:1;width:100%}input:checked+label+.panel{display:block}.chooser,.stats{display:flex;flex-wrap:wrap}.stats{gap:22px;margin:18px 0}.stats div{flex:1}
strong{font-size:28px;color:#00675b;display:block}aside{padding:15px;background:#eef5f6}code{overflow-wrap:anywhere}
</style><main><small>SPACEWX-BENCH &nbsp; / &nbsp; EVIDENCE GUIDE</small>
<h1>Which forecasts count?</h1><p>Two checks on coverage using published aggregate tables. All calculations are local. No data download or model training is needed.</p>
<section><small>01 &nbsp; D2 · FIGURE 1</small><h2>Keep the forecasts. Change the test sample.</h2>
<p>Compare 24-hour Dst forecasts under different requirements for the preceding SuryaBench history. Positive gaps favor LightGBM over ridge. Severe times have Dst at or below −100 nT. A storm may span several times.</p>
<div class="chooser" role="group" aria-label="Issue period">""" + "".join(dst) + """</div>
<aside>Compare 2023 and 2024. Most of the pooled change comes from 2024. The external history rule belongs to this downstream test.</aside></section>
<section><small>02 &nbsp; R1 · ARCHIVE CHECK</small><h2>Keep the rule. Change the available bulletins.</h2>
<p>Both numbers in each cell follow the order NOAA NCEI / Iowa Environmental Mesonet. A bulletin-only rule calibrated in 2023 uses either archive in full or the eligible issue slots shared at each deadline.</p>
<table><thead><tr><th>Year and coverage</th><th>Storm hits</th><th>False hours</th></tr></thead><tbody>""" + "".join(archives) + """</tbody></table>
<p>Matching slots removes the 2024 difference. Some shared values differ in 2025, so equal coverage need not give identical scores. Archive gaps do not establish live outages.</p></section>
<section><small>03 &nbsp; D7 TO R1 · FIGURE 4</small><h2>What is another detection worth?</h2>
<p>A separate test adds the latest outlook to a ridge model over 2025–26. The model detects ten additional storms and incurs 423 more false alarm hours. The pooled break-even value is <b>42.3 false hours per hit</b>. The two window-specific values are 37 and 50.25.</p>
<aside>Run <code>python tools/evidence.py --json</code> for the numbers. See START-HERE.md for a model run. Full Dst refitting requires separate provider files.</aside></section></main></html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--html", type=Path, help="Write a new self-contained HTML file")
    args = parser.parse_args()
    data = evidence()
    if args.html:
        with args.html.open("x", encoding="utf-8", newline="\n") as f:
            f.write(report(data))
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        for period, entry in data["dst"].items():
            a, b = entry["rows"][0], entry["rows"][-1]
            print(f"D2 {period}: gap {a['gap']:+.3f} to {b['gap']:+.3f} nT; kept {entry['calls']:.1%} of forecasts, {entry['storm']:.1%} of severe times")
        for period, pairs in data["archives"].items():
            for label, pair in zip(("all", "shared"), pairs):
                print(f"R1 {period} {label} NOAA/IEM: {pair['NOAA']['H']}/{pair['IEM']['H']} hits, {pair['NOAA']['F']}/{pair['IEM']['F']} false hours")
        print("D7 to R1 break-even false hours per extra hit:", data["break_even_hours_per_hit"])
