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


ARMS = (("B", "Bulletin"), ("S", "Fusion"), ("SR", "Both additions"), ("R", "History"))


def alternatives():
    """Count storms from the ledger. Only service summaries supply F and probability loss."""
    events = list(rows("notice", rule="any"))
    out = []
    for year in ("all", "2025", "2026"):
        part = [r for r in events if year == "all" or r["year"] == year]
        for arm, name in ARMS:
            v = one("services", rule="any", product="Q", family="Ridge", arm=arm, year=year)
            hours = [int(r["Q_Ridge_" + arm]) for r in part]
            h = sum(x > 0 for x in hours)
            f = int(v["false_h"])
            require(h == int(v["hits"]) and len(hours) == int(v["n"]), "Service count " + name)
            require(sum(hours) == int(v["total_notice_h"]) and 48*h-f == int(v["u48"]), name)
            if arm == "B":
                hb, fb = h, f
            else:
                e = one("event_effects", rule="any", product="Q", family="Ridge", arm=arm,
                        year=year, ref_product="Q", ref_family="Ridge", ref_arm="B")
                require((h-hb, f-fb) == (int(e["net_hits"]), -int(e["saved_h"])), name)
            out.append(dict(window=year, service=name, storms=len(part), hits=h, false_h=f,
                            delta_hits=h-hb, delta_false_h=f-fb, delta_u48=48*(h-hb)-(f-fb),
                            brier=v["brier"], total_notice_h=sum(hours)))
    return out


def allocation():
    """Inclusion and exclusion use different units for intervals and storms."""
    out = []
    for arm, label in (("B", "Bulletin"), ("R", "History")):
        d = {}
        for lead in ("24", "48", "joint"):
            r = one("lead_decomposition", model=arm, leads=lead)
            f = int(r["false_h"])
            require(f % 3 == 0, "False hours must count whole intervals")
            d[lead] = (int(r["alarm_bins"]) - f//3, f//3, int(r["hits"]))
        for j, unit in enumerate(("Positive intervals", "Negative intervals", "Timely storm hits")):
            a, b, total = (d[k][j] for k in ("24", "48", "joint"))
            repeated = a+b-total
            require(0 <= repeated <= min(a, b), "Invalid overlap")
            out.append(dict(service=label, unit=unit, lead24=a, lead48=b, overlap=repeated, union=total))
        full = one("services", rule="any", product="Q", family="Ridge", arm=arm, year="all")
        require(d["joint"][2] == int(full["hits"]) and 3*d["joint"][1] == int(full["false_h"]), label)
    return out


def decisions(policies, parts):
    body = []
    for r in policies:
        if r["window"] != "all":
            continue
        body.append('<tr data-h="{}" data-f="{}"><td>{}</td><td>{}</td><td>{:,}</td>'
                    '<td>{:.6f}</td><td>{:+d}</td></tr>'.format(r["delta_hits"], r["delta_false_h"],
                    r["service"], r["hits"], r["false_h"], float(r["brier"]), r["delta_u48"]))
    leads = table(["Service", "What counts", "24 h", "48 h", "Both", "Either"],
                  [[r[k] for k in ("service", "unit", "lead24", "lead48", "overlap", "union")] for r in parts])
    return """<h2>Where did the extra hits come from?</h2>
<p>One storm can cover several three-hour intervals. An interval can receive alerts at both leads.
In each row, add the two leads and subtract the overlap to get the last column.</p>""" + leads + """
<p>Across both leads, positive alerts fell from 84 to 80. Repeats fell from 23 to 14,
so coverage rose from 61 to 66 distinct positive intervals. The two leads covered 15 of the same storms for Bulletin
and 13 for History. A storm earns one hit if any alert for it arrives at least 12 hours before onset.</p>
<h2>Which inputs would you keep?</h2>
<p>All four services use the outlook and lead time. Fusion adds a probability derived from measurements.
History adds 24 hours of observations. The fourth service uses both additions.</p>
<section class="choice"><label for="credit">False hours you would accept per extra hit</label>
<output for="credit" id="value">48 h</output>
<input type="range" min="0" max="72" step="0.1" value="48" id="credit">
<div class="presets"><button data-c="8.2">8.2 h</button><button data-c="18">18 h</button><button data-c="48">48 h</button></div>
<p id="pick" aria-live="polite">At 48 h, History leads the four services by utility.</p></section>
<div class="scroll"><table id="options"><thead><tr><th>Service</th><th>Hits</th><th>False h</th>
<th>Brier</th><th>Gain vs Bulletin (h)</th></tr></thead><tbody>""" + "".join(body) + """</tbody></table></div>
<p>Gain = credit × extra hits − extra false hours. The comparison uses fixed thresholds and the same
104 storms. At 8.2 h History ties Bulletin. At 18 h History ties the service with both additions, which covers 31 storms
with 951 false hours. The crossing is 15 h in 2025 and 25.5 h in 2026. These are descriptive comparisons
of four services. A policy that never warns is outside this comparison.</p>
<script>
(function () {
  const slider = document.getElementById("credit");
  const rows = Array.from(document.querySelectorAll("#options tbody tr"));
  function refresh() {
    const ticks = Math.round(10 * Number(slider.value));
    const scores = rows.map(r => ticks * Number(r.dataset.h) - 10 * Number(r.dataset.f));
    const top = Math.max(...scores);
    const names = [];
    rows.forEach((r,i) => {
      const win = scores[i] === top;
      r.classList.toggle("best", win);
      if (win) names.push(r.cells[0].textContent);
      r.cells[4].textContent = (scores[i]>0 ? "+" : "") + Number((scores[i]/10).toFixed(1));
    });
    document.getElementById("value").textContent = ticks/10 + " h";
    document.getElementById("pick").textContent = names.map(n => n === "Both additions" ? "The model with both additions" : n).join(" and ") +
      (names.length > 1 ? " tie for the highest utility." : " has the highest utility.");
  }
  slider.addEventListener("input", refresh);
  document.querySelectorAll("[data-c]").forEach(b => b.addEventListener("click", () => {
    slider.value = b.dataset.c; refresh();
  }));
  refresh();
})();
</script>"""





def page(events, results, options, parts):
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
tr.best{background:#d6f3ed;font-weight:650}
.choice{padding:1.2em;background:white;border-top:3px solid #00685f}
.choice label{font-weight:650;display:inline-block}.choice output{color:#00685f;font-weight:700;float:right}
.choice input{width:100%;margin:1.1em 0;accent-color:#00685f}.choice p{margin:.65em 0 0;font-weight:650}
button{font:inherit;padding:.25em .85em;color:#153247;background:#e0efec;border:1px solid #87aaa5;border-radius:5px;cursor:pointer}
a{color:#00685f}code{overflow-wrap:anywhere}p{max-width:80ch}@media print{details{break-before:auto}tr{break-inside:avoid}}
</style>""" + f"""<header><small>SPACEWX-BENCH &nbsp; / &nbsp; D7 → R1 &nbsp; / &nbsp; PROXY INPUTS</small>
<h1>Which storms gained a warning?</h1></header>
<p>In a historical replay, the ridge model using the outlook and a day of observations (History) detected
<b>{agg['history']} of {agg['events']}</b> storms. The outlook and lead time alone (Bulletin) detected {agg['bulletin']}.
Across the same 9,648 forecast calls, Brier loss rose from {agg['bulletin_brier']:.6f} to {agg['history_brier']:.6f}.</p>
{dates}
<p>At 48 hours of credit per hit, {delta} extra hits minus {agg['delta_false_h']} extra false hours give
<b>{agg['delta_u48']} net hours</b>. Compared with Bulletin, History breaks even at {agg['delta_false_h']/delta:.1f} hours per extra hit.
These are values assigned in the replay, distinct from hours of advance notice.</p>
{decisions(options, parts)}
<h2>Advance notice on the {len(added)} added storms</h2>
<article>{bars}</article>
<p>{agg['over24']} of {len(added)} received more than a day of notice. Each bar counts storms. Notice runs from issue to onset.
A forecast for a later interval can give less notice than its nominal lead.</p>
<h2>Find a storm by its onset</h2>
<p>All times are UTC. A dash indicates no alert at least 12 hours before onset.
The two events on 21 April 2025 begin at 12:00 and 18:00. Select a group to show or hide it.</p>
{''.join(groups)}
<footer><p><b>What was recomputed?</b> The paired hits, issue times and notice distribution use
<code>notice.csv</code>. The overlap calculation uses <code>lead_decomposition.csv</code>. The false hours and Brier losses come from <code>services.csv</code>.
All four services use the same fallback when an outlook is missing. The joint validation cap was 127 negative
targets. Bulletin used 111 and History 126. The proxy uses archived operational streams, without receipt logs.</p>
<p>Run <code>python analysis/history/replay.py --out storms</code> from the package root to regenerate this report
and export its tables. See <code>analysis/history/REBUILD.md</code> to fit models from the registered files.
Credit NOAA SWPC, NASA SPDF and CCMC, WDC Kyoto and GFZ with the contributing observatories.
<a href="https://doi.org/10.5880/Kp.0001">Kp</a> is used under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
Kp was thresholded and grouped into episodes. This is a research replay.</p></footer></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New directory for the offline HTML and four CSVs")
    args = parser.parse_args()
    options, parts = alternatives(), allocation()
    events = ledger()
    results = [summarize(events, p) for p in ("2025", "2026", "all")]
    for r in results:
        print("{window}: {bulletin} -> {history} of {events}, +{added} -{lost}, {over24} added with >24 h notice, "
              "{delta_false_h} extra false hours, U48 change {delta_u48}".format(**r))
    if args.out:
        if args.out.exists():
            parser.error("Choose a new output directory.")
        args.out.mkdir(parents=True)
        for name, seq in [("events", events), ("summary", results), ("policies", options), ("allocation", parts)]:
            with (args.out / (name + ".csv")).open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(seq[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(seq)
        (args.out / "index.html").write_bytes(page(events, results, options, parts).encode("utf-8"))
        print(args.out / "index.html")


if __name__ == "__main__":
    main()
