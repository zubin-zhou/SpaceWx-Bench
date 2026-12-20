"""Reconstruct the paired storm ledger from the released event records, offline."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rows(name, **terms):
    with (HERE / "data" / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if all(row[key] == str(value) for key, value in terms.items()):
                yield row


def one(name, **terms):
    result, = rows(name, **terms)
    return result


def require(ok, message):
    if not ok:
        raise ValueError(message)


def ledger():
    events = []
    for r in rows("notice", rule="any"):
        t = datetime.strptime(r["onset"], "%Y-%m-%dT%H:%M:%SZ")
        a, b = (int(r["Q_Ridge_" + arm]) for arm in ("B", "R"))
        require(all(x == 0 or (12 <= x <= 48 and x % 3 == 0) for x in (a, b)), r["onset"])
        label = ("Shared" if a else "Added") if b else ("Lost" if a else "Neither")
        stamp = lambda x: (t - timedelta(hours=x)).strftime("%Y-%m-%dT%H:%M:%SZ") if x else ""
        events.append(dict(onset_utc=r["onset"], result=label, bulletin_h=a, history_h=b,
                           bulletin_issue_utc=stamp(a), history_issue_utc=stamp(b)))
    require(len(events) == len({x["onset_utc"] for x in events}) == 104, "Expected 104 distinct onsets")
    return sorted(events, key=lambda r: r["onset_utc"])


def summarize(events, period, product="Q"):
    subset = [e for e in events if period == "all" or e["onset_utc"].startswith(period)]
    counts = Counter(e["result"] for e in subset)
    total = []
    for arm, name in (("B", "bulletin_h"), ("R", "history_h")):
        service = one("services", rule="any", product=product, family="Ridge", arm=arm, year=period)
        hits = sum(e[name] > 0 for e in subset)
        require(hits == int(service["hits"]) and len(subset) == int(service["n"]), "Hit count mismatch")
        require(sum(e[name] for e in subset) == int(service["total_notice_h"]), "Notice mismatch")
        total.append((hits, int(service["false_h"]), float(service["brier"])))
    (hb, fb, lb), (hr, fr, lr) = total
    net = 48 * (hr - hb) - (fr - fb)
    effect = one("event_effects", rule="any", product=product, family="Ridge", arm="R", year=period,
                 ref_product=product, ref_family="Ridge", ref_arm="B")
    require((counts["Added"], counts["Lost"], net) == tuple(int(effect[k]) for k in ("added", "lost", "u48_change")), "Pair mismatch")
    return dict(window=period, events=len(subset), bulletin=hb, history=hr, added=counts["Added"],
                lost=counts["Lost"], shared=counts["Shared"], neither=counts["Neither"],
                over24=sum(e["history_h"] > 24 and not e["bulletin_h"] for e in subset),
                bulletin_false_h=fb, history_false_h=fr, delta_false_h=fr-fb, delta_u48=net,
                bulletin_brier=lb, history_brier=lr)


def table(headers, records):
    title = "".join("<th>" + escape(h) + "</th>" for h in headers)
    body = "".join("<tr>" + "".join("<td>" + escape(str(v)) + "</td>" for v in row)
                   + "</tr>" for row in records)
    return f"<div class='scroll'><table><thead><tr>{title}</tr></thead><tbody>{body}</tbody></table></div>"


def page(events, results):
    agg = results[-1]
    added = [e for e in events if e["result"] == "Added"]
    h = Counter(r["history_h"] for r in added)
    delta = agg["history"] - agg["bulletin"]
    dates = table(["Test window", "Storms", "Bulletin", "History", "Added", "Lost", "Extra false h", "Net h at 48"],
                  [[r["window"].title(), r["events"], r["bulletin"], r["history"], r["added"], r["lost"],
                    r["delta_false_h"], r["delta_u48"]] for r in results])
    bars = "".join(f'<div class="bar"><b>{v} h</b><span style="width:{h[v]*100/max(h.values()):.2f}%"></span><b>{h[v]}</b></div>'
                   for v in sorted(h, reverse=True))
    def stamp(s):
        return s[:16].replace("T", " ") if s else "—"
    groups = []
    for kind in ("Added", "Lost", "Shared", "Neither"):
        rr = [r for r in events if r["result"] == kind]
        tb = table(["Storm onset", "Bulletin issued", "Notice (h)", "History issued", "Notice (h)"],
                   [[stamp(e["onset_utc"]), stamp(e["bulletin_issue_utc"]), e["bulletin_h"] or "—",
                     stamp(e["history_issue_utc"]), e["history_h"] or "—"] for e in rr])
        state = " open" if kind in ("Added", "Lost") else ""
        groups.append(f"<details{state}><summary>{kind} · {len(rr)}</summary>{tb}</details>")
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Storm warnings | SpaceWx-Bench</title><style>
*{box-sizing:border-box}body{max-width:990px;margin:auto;padding:4% 5%;background:#f6f9fa;color:#153247;font:16px/1.52 system-ui,sans-serif}
h1,h2{letter-spacing:-.025em;line-height:1.17}h1{font-size:clamp(30px,5vw,48px);margin:.35em 0}h2{margin-top:1.6em}
header{border-top:5px solid #096c62;padding-top:20px}small,summary{color:#00685f;font-weight:650}
.scroll{overflow:auto}table{border-collapse:collapse;background:white;width:100%;font-size:14px;white-space:nowrap}
td,th{text-align:right;padding:9px 11px;border-bottom:1px solid #d8e4e7;font-variant-numeric:tabular-nums}
th{background:#183b50;color:white}td:first-child,th:first-child{text-align:left}
details{margin:1em 0}summary{cursor:pointer;padding:.6em;background:#e0efec}article{padding:1.3em;background:#16384b;color:white}
.bar{display:grid;grid-template-columns:52px 1fr 25px;align-items:center;gap:1em;max-width:560px;margin:.35em auto}
.bar span{height:14px;background:#60d5bf}footer{border-top:1px solid #adbec5;margin-top:2em;font-size:14px}
a{color:#00685f}code{overflow-wrap:anywhere}p{max-width:80ch}@media print{details{break-before:auto}tr{break-inside:avoid}}
</style>""" + f"""<header><small>SPACEWX-BENCH &nbsp; / &nbsp; D7 → R1 &nbsp; / &nbsp; PROXY INPUTS</small>
<h1>Which storms gained a warning?</h1></header>
<p>In a historical replay, the ridge model using the outlook and a day of observations (History) detected
<b>{agg['history']} of {agg['events']}</b> storms. The outlook and lead time alone (Bulletin) detected {agg['bulletin']}.
Across the same 9,648 forecast calls, Brier loss rose from {agg['bulletin_brier']:.6f} to {agg['history_brier']:.6f}.</p>
{dates}
<p>At 48 hours of credit per hit, {delta} extra hits minus {agg['delta_false_h']} extra false hours give
<b>{agg['delta_u48']} net hours</b>. The break-even credit is {agg['delta_false_h']/delta:.1f} hours per extra hit.
These are values assigned in the replay, distinct from hours of advance notice.</p>
<h2>Advance notice on the {len(added)} added storms</h2>
<article>{bars}</article>
<p>{agg['over24']} of {len(added)} received more than a day of notice. Each bar counts storms. Notice runs from issue to onset.
A forecast for a later interval can give less notice than its nominal lead.</p>
<h2>Find a storm by its onset</h2>
<p>All times are UTC. A dash indicates no alert at least 12 hours before onset.
The two events on 21 April 2025 begin at 12:00 and 18:00. Select a group to show or hide it.</p>
{''.join(groups)}
<footer><p><b>What was recomputed?</b> The paired hits, issue times and notice distribution use
<code>notice.csv</code>. The false hours and Brier losses come from <code>services.csv</code>.
Both models use the same fallback when an outlook is missing. The joint validation cap was 127 negative
targets. Bulletin used 111 and History 126. The proxy uses archived operational streams, without receipt logs.</p>
<p>Run <code>python analysis/history/replay.py --out storms</code> from the package root to regenerate this report
and export its tables. See <code>analysis/history/REBUILD.md</code> to fit models from the registered files.
Credit NOAA SWPC, NASA SPDF and CCMC, WDC Kyoto and GFZ with the contributing observatories.
<a href="https://doi.org/10.5880/Kp.0001">Kp</a> is used under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
Kp was thresholded and grouped into episodes. This is a research replay.</p></footer></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New directory for the offline HTML and two CSVs")
    args = parser.parse_args()
    events = ledger()
    results = [summarize(events, p) for p in ("2025", "2026", "all")]
    for r in results:
        print("{window}: {bulletin} -> {history} of {events}, +{added} -{lost}, {over24} added with >24 h notice, "
              "{delta_false_h} extra false hours, U48 change {delta_u48}".format(**r))
    if args.out:
        if args.out.exists():
            parser.error("Choose a new output directory.")
        args.out.mkdir(parents=True)
        for name, seq in [("events", events), ("summary", results)]:
            with (args.out / (name + ".csv")).open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(seq[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(seq)
        (args.out / "index.html").write_bytes(page(events, results).encode("utf-8"))
        print(args.out / "index.html")


if __name__ == "__main__":
    main()
