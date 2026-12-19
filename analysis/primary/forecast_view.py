"""Static offline report. Only trusted headings, counts, scores and dates enter HTML."""
import json
from html import escape
from wx_metrics import read_csv


def view(folder, stages, bounds):
    evidence = json.loads((folder / "report/evaluation.json").read_bytes())
    score = evidence["paired"]
    change = read_csv(folder / "notice.csv")
    old = [int(r["fusion_notice"]) for r in change]
    new = [int(r["r1_notice"]) for r in change]
    gains = sum(a == 0 < b for a, b in zip(old, new))
    lost = sum(b == 0 < a for a, b in zip(old, new))
    meta = '''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SpaceWx-Bench | Forecast and warning report</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f7;color:#152e40;font:16px/1.52 system-ui,sans-serif}
main{max-width:960px;margin:auto;padding:24px 16px 56px}
header,section{border-radius:14px;padding:24px;margin:14px 0;background:white}
header{background:#11364c;color:white}header p{color:#d1e8f1}header a{color:white}
a{color:#065f71;text-underline-offset:3px}h1,h2,p{margin:0 0 12px}h2{font-size:21px}
small{display:block;font-weight:650;letter-spacing:1.1px;color:#1c6f70;margin-bottom:7px}header small{color:#92e5d8}
table{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid #e6edf2;padding:9px;white-space:nowrap}
thead{color:#4d6575;font-size:14px;background:#f7fafb}td:first-child,th:first-child{text-align:left}
p{max-width:79ch}div{overflow:auto;margin-bottom:13px}
.gain{color:#006657}.loss{color:#aa4225}.shade{background:#eafaef}
label{display:inline-block;margin:6px 0 16px;cursor:pointer}
#filter:checked~div tr.same{display:none}
@media(max-width:600px){header,section{padding:14px}h1{font-size:25px}}
@media print{section{break-inside:avoid}body,header{background:white;color:#123}header p,header small,header a{color:#123}}
</style><main><header><small>SPACEWX-BENCH &nbsp; / &nbsp; D7 &amp; R1</small>
<h1>Did the forecast improve the warnings?</h1>
<p>9,664 forecasts &nbsp; · &nbsp; 4,824 targets with both leads &nbsp; · &nbsp; 104 storms</p>
<a href="overview.md">Text report</a> &nbsp; <a href="run.json">Run record</a></header>'''
    page = [meta]
    def table(columns, data):
        s = "<div><table><thead><tr>" + "".join(f"<th>{escape(c)}</th>" for c in columns)
        s += "</tr></thead><tbody>"
        for style, row in data:
            s += f'<tr class="{style}">' + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>"
        return s + "</tbody></table></div>"

    page.append(f'''<section><small>01 &nbsp; PROBABILITY</small><h2>Brier loss {score["entry"]:.6f}</h2>
<p>On 4,840 targets at 24 hours, a positive gain means lower loss for your entry. Both comparisons use the same dates.</p>''')
    def compare(label, r):
        return "", [label, f'{r["gain"]:+.6f}', f'[{r["lo"]:+.6f}, {r["hi"]:+.6f}]']
    page.append(table(["Reference","Gain","Paired 95% interval"],[
        compare("Combined ridge", score), compare("Calibrated bulletin",evidence["against_bulletin"])]))
    page.append('''<a href="report/paired.csv">Block sensitivity</a> · <a href="report/evaluation.json">All scores</a></section>
<section><small>02 &nbsp; WARNING POLICY</small><h2>What changed when the bulletin was missing?</h2>
<p>D7 uses your supplied predictions. Base only changes the fallback, keeping your thresholds. R1 recalibrates on 2024 negatives with the new fallback. Only the intermediate step can exceed the validation allowance.</p>''')
    page.append(table(["Window","Policy","Validation false alerts / cap","Hits","False hours","U48 (h)"],
        [("shade" if r["stage"]=="R1" else "",
          [r["year"],r["stage"],f'{r["validation_false"]} / {r["allowance"]}',r["hits"],r["false_hours"],r["u48"]])
         for r in stages]))
    page.append('''<p>U48 credits each timely hit with 48 hours and subtracts false hours. Each negative interval alerted by either lead costs three hours.</p>
<a href="stages.csv">Thresholds</a> · <a href="alignment.csv">Aligned predictions</a></section>
<section><small>03 &nbsp; SHARED FILE LOSS</small><h2>Can a gap reverse the ranking?</h2>
<p>The entry and Fusion lose the same files, up to 5% of each archive in at most two runs. The exact ranges below apply to hit counts on these dates. Both endpoints were replayed.</p>''')
    rows=[]
    for a,b in zip(bounds[::2],bounds[1::2],strict=True):
        l,h=a["gap"],b["gap"]
        label=("Entry leads" if l>0 else "Fusion leads" if h<0 else
               "Either can lead" if l<0<h else "Always tied" if l==h==0 else "A tie is possible")
        rows.append(("",[a["year"],f'{a["intact"]:+d}',f"[{l:+d}, {h:+d}]",label]))
    page.append(table(["Window","Entry − Fusion","Range","Outcome"],rows))
    page.append(f'''<a href="endpoints.csv">Files and costs</a> · <a href="outage/witnesses.json">Replay details</a></section>
<section><small>04 &nbsp; STORMS ON THE INTACT ARCHIVE</small>
<h2>R1 gained {gains} storms and lost {lost} against Fusion</h2>
<p>Hours of notice before onset. A dash means no timely detection. Use one trained model for D7 and R1. Only R1 switches to Base on empty lists. The first-available probabilities are checked across submissions.</p>
<input type="checkbox" id="filter" checked> <label for="filter">Show only storms with a change in detection or notice</label>''')
    rows=[]
    for a,b,r in zip(old,new,change,strict=True):
        d=int(r["d7_notice"])
        style="gain" if b>a else "loss" if b<a else "same" if d==b else ""
        rows.append((style,[r["onset"][:16].replace("T"," "),d or "—",b or "—",a or "—",
                            "Gained" if b>a==0 else "Lost" if a>b==0 else
                            "Earlier" if b>a else "Later" if a>b else "Same"]))
    page.append(table(["Onset UTC","D7","R1","Fusion","R1 vs Fusion"],rows))
    page.append('''<a href="notice.csv">Entry by policy</a> · <a href="report/events.csv">All matching rules</a></section>
Historical replay for research. Scheduled and issued times do not establish receipt.</main></html>''')
    (folder/"overview.html").write_text("\n".join(page),encoding="utf8")

