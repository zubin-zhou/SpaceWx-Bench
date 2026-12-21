"""Inspect the review PDF for this edition only. Requires PyMuPDF.

This is an optional typesetting check independent of the numerical replay.
No network, manuscript upload or author information in the results.
It does not certify authorship, scientific quality or conference eligibility.
"""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

import pymupdf as pdf

REF = "1c422fab664b2d372aed2f0d8b80e98c3159f71a788cab318dda45b19d020df9"
TITLE = "SpaceWx-Bench: A Benchmark for Space Weather Forecasts and the Warnings They Support"
KEYS = ('https://github.com/zubin-zhou/SpaceWx-Bench/tree/45a5bb48d4c20a1daea71b50c39db5aaf7e03738', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/45a5bb48d4c20a1daea71b50c39db5aaf7e03738/experiments/support/benchmark/issue_grid', 'https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/45a5bb48d4c20a1daea71b50c39db5aaf7e03738/kits/SpaceWx-Bench-Start.zip', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/45a5bb48d4c20a1daea71b50c39db5aaf7e03738/analysis/warnings', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/45a5bb48d4c20a1daea71b50c39db5aaf7e03738/experiments/resource', 'https://github.com/zubin-zhou/SpaceWx-Bench/blob/45a5bb48d4c20a1daea71b50c39db5aaf7e03738/SOURCES.md', 'https://github.com/zubin-zhou/SpaceWx-Bench/blob/45a5bb48d4c20a1daea71b50c39db5aaf7e03738/docs/DATA_CARD.md', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/45a5bb48d4c20a1daea71b50c39db5aaf7e03738/docs/technical', 'https://ccmc.gsfc.nasa.gov/tools/DONKI/')


def inspect(document, digest):
    if not document.is_pdf or document.needs_pass or len(document) < 1:
        raise ValueError("supply an unencrypted PDF")
    issues = []

    def need(value, reason):
        if not value:
            issues.append(reason)

    pages = [p.get_text() for p in document]
    need(" ".join((document.metadata.get("title") or "").split()) == TITLE, "edition")
    need(
        all(text.strip() and "??" not in text for text in pages),
        "blank pages or unresolved text",
    )
    sizes = [(p.rect.width, p.rect.height) for p in document]
    need(
        all(abs(x - 612) < 1 and abs(y - 792) < 1 for x, y in sizes), "letter page size"
    )
    need(
        all(
            x >= -0.1
            and y >= -0.1
            and w <= p.rect.width + 0.1
            and h <= p.rect.height + 0.1
            for p in document
            for x, y, w, h, *_ in p.get_text("blocks")
        ),
        "text outside media box",
    )
    fonts = {r[0] for p in document for r in p.get_fonts(full=True)}
    need(
        fonts and all(x and document.extract_font(x)[3] for x in fonts),
        "font embedding",
    )
    headings = {}
    for name in ("Conclusion", "Use of Generative AI", "Acknowledgments", "References"):
        hits = [
            i
            for i, s in enumerate(pages, 1)
            if name in {t.strip() for t in s.splitlines()}
        ]
        if name == "References":
            bookmark = [idx for level, label, idx in document.get_toc()
                        if level == 1 and label == name]
            hits = [idx for idx in hits if idx in bookmark]
        headings[name] = hits
        need(len(hits) == 1 and hits[0] <= (9 if name == "References" else 8), name)
    need(headings["References"] == [9], "exactly eight main pages")
    if not headings["References"]:
        raise ValueError("missing references")
    body = " ".join(" ".join(pages[:headings["References"][0]-1]).split())
    body = re.sub(r"(?<=[a-z])-\s+(?=[a-z])", "", body)
    for text in (
        '67,028', '24,089', '23,489', 'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7',
        'R1', 'R2', 'R3', '9,648', 'Codex', '999', '264 of 585', '24 of 70', '97.739',
        'DLinear', 'PatchTST', 'CatBoost', '3.72%', 'WeatherBench-X',
        '95%', 'Holm', '0.044440', '0.044385', '0.044700', '0.044675',
        '0.044416', '20,000', '412', '111', '1,004', '110', '38 of 104', '0.045068',
        '0.000501', '210', '192', '0.001256', '9,018', '630', '744', '104', '12.31',
        '10.25', '127', '2,559', '4,824', '439 of 440', '15 versus 18', '19 versus 17',
        '28 versus 26', 'Discussion and Outlook', 'Implications for machine learning',
        'Scope and limitations', 'Future directions', '987 of 999', '199', 'Related work',
        '87 through 239', '150 of these 153', '231 nested', '141 false hours', '1,077',
        '4,840', '29 versus 38', 'about 18 false hours', 'Benchmark access and reproducibility',
    ):
        moved = ('0.044416', '0.045068', '111', '0.000501', '210', '192', '0.001256', '87 through 239', '150 of these 153', '231 nested')
        need(text in (" ".join(" ".join(pages[9:]).split()) if text in moved else body), 'result ' + text)
    need(all(t in body for t in ("resolution.html", "compare.py", "detectable gain", "13%", "exploratory")), "paired report")
    need(all(n in " ".join(pages[9:]) for n in ("25.032", "8.065", "126, 127 and 128","8,844","17,688","0.541","0.933","10.231","11.005","35.054","45,189,129","0.12486","0.12492","82,880","6,339","WSA","2.7893","20,792","2,287","2,904","653","5.1875","0.0036","0.0429","2,104","572","0.357","429","282","9,034","154 registered files","model/changes.csv","verified.json","0.000501","0.001256","0.000039","3,289","8,791","0.06838","0.06103","435","398","1,311","1,314","1,116","1,014","978","21,557","0.80")), "appendix precision")
    need(all(v in " ".join(pages[9:]) for v in ("0.1588","0.1444","21.616","16.693","4.015","3.533","Surya")), "Surya evidence")
    need(len(pages) == 21, "edition length")
    need(any("kits/SpaceWx-Bench-Start.zip" in k.get("uri", "") for k in document[0].get_links()), "starter on the first page")
    level1 = [(t, p) for level, t, p in document.get_toc() if level == 1]
    main = [int(t.split()[0]) for t, p in level1 if p <= 8 and re.match(r"\d+ ", t)]
    need(main == list(range(1, 10)), "main sections 1 to 9")
    appendices = [t[0] for t, p in level1 if re.match(r"[A-P] ", t)]
    need(appendices == list("ABCDEFG"), "appendix order A to G")
    need(headings["References"] == [9], "references must start after main text")
    need([p for t, p in level1 if t.startswith("A ")] == [headings["References"][0] + 1], "appendix start")
    numbers = Counter(int(x) for s in pages for x in re.findall(r"^\[(\d+)\]", s, re.M))
    need(numbers == Counter(range(1, 49)), "numbered references 1 to 48")
    captions = {}
    for label, total, inside in (("Figure", 5, 5), ("Table", 25, 7)):
        entries = [
            (int(x), i)
            for i, s in enumerate(pages, 1)
            for x in re.findall("^" + label + r" (\d+):", s, re.M)
        ]
        need(
            Counter(x for x, i in entries) == Counter(range(1, total + 1)),
            label + " captions",
        )
        need(all((i < headings["References"][0]) == (x <= inside) for x, i in entries), label + " positions")
        captions[label] = dict(
            total=len(entries), in_main=sum(i < headings["References"][0] for x, i in entries)
        )
    need(all(x in " ".join(" ".join(pages[9:]).split()) for x in ("2.64%", "7.11%", "3,289", "7,841", "9,648", "37 versus 38")), "outage and edition details")
    need(all(x in body for x in ("59 groups", "104 storms", "24 h quiet gap", "Onset only", "7 / 2", "8 / 3", "981 complete issues", "12.31", "Published approach", "SWAN-SF", "SWORD", "MagNet")), "group definitions, flux and gaps")
    need(all(x in body for x in ("From a prediction to a service", "Seven tasks and three replays", "127", "24 had identical notice", "The same ridge fit")), "protocol and scope")
    need(all(x in pages[19] for x in ("Table 23:", "12.502", "12.310", "1.784", "1.821", "0.109",
              "589,824", "Earlier bulletin coverage", "32,269", "Chronos-2")), "Appendix G")
    need(all(x in pages[17] for x in ("121–123", "143–154", "480–481", "551–553")), "outage list")
    compact = re.sub(r"\s+", "", body)
    need("24quiethours" in compact and "[−1,11]" in compact,
         "grouped warning interval")
    need("earliertesttargetsfrom2025" in compact, "rolling classifier")
    need("5%validationfalsealarmallowance" in compact and "real-timedataproxy" in compact,
         "proxy and allowance")
    names = document.resolve_names()
    links = [link for page in document for link in page.get_links()]
    internal = [k for k in links if k["kind"] in (pdf.LINK_GOTO, pdf.LINK_NAMED)]
    urls = [k["uri"] for k in links if k["kind"] == pdf.LINK_URI]
    need(all(any(t.endswith(k) for t in urls) for k in KEYS), "reproduction links")
    need(
        all(t.startswith(("http://", "https://", "mailto:")) for t in urls),
        "link scheme",
    )
    need(
        len(internal) > 0
        and all(
            0 <= k.get("page", -1) < len(pages)
            and (
                not k.get("nameddest")
                or names.get(k["nameddest"], {}).get("page") == k["page"]
            )
            for k in internal
        ),
        "internal destinations",
    )
    full = " ".join(" ".join(pages).split())
    guide = " ".join(pages[18].split()).split("Reproduction guide")[-1]
    for cmd in ("python wxbench.py paper --resample", "python wxbench.py link --out ../trace",
                "python analysis/paper/outage.py", "python wxbench.py check", "python wxbench.py coverage", "python wxbench.py coverage --solve",
                "python wxbench.py trial --omni --out ../demo", "python wxbench.py trial --source ../inputs --out ../proxy",
                "python wxbench.py tradeoff --out ../curve", "python test_bench.py", "python tests/test_bench.py",
                "1,818", "29,868", "--study", "894", "2026.12.21.1", "requirements-proxy.txt"):
        need(cmd in guide, "Appendix F " + cmd)
    need("checks/" not in full and "python checks/" not in guide, "private reproduction path")
    need("Table 8:" in pages[9] and "Ridge scores rebuilt" in pages[9], "Appendix A rebuild")
    need("Discussion and Outlook" in pages[7] and "python wxbench" not in body, "discussion layout")
    for idx in (0, 7):
        boxes = document[idx].search_for("benchmark" if idx == 0 else "github.com/zubin-zhou/SpaceWx-Bench")
        need(any(url.get("uri", "") == KEYS[0] and box.intersects(url["from"])
                 for box in boxes for url in document[idx].get_links()), "visible code link")
    need("technical reference" in full.lower() and "249" in full and
         "wxbench.py check" in full, "technical reference and provider access")
    need("–out" not in full and "–model" not in full and "–external" not in full, "CLI punctuation")
    table = " ".join(pages[5].split())
    need(all(row in table for row in ("88 33 →42 20 →30","16 30 →21 9 →8","104 63 →63 29 →38",
             "73 21 →30 15 →22","21 10 →12 6 →9","10 32 →21 8 →7")), "Table 5B rows")
    need(all(x in full for x in ("24 had identical notice", "189 runs", "178", "94,797,086",
                                  "45,189,129", "5,182,409", "3,128,346", "148 and 80",
                                  "Concurrent service interruptions")), "joint and notice controls")
    overview = pages[1].partition("Figure 2:")[0]
    need(all(t in overview for t in (
        "Deadline", "Shared loss", "Forecast", "Storm score", "Paired DP",
        "Remove the same", "survivor or fallback", "Find both gap limits",
        "History warns 48 h ahead", "Without the 28 Oct file, no warning.", "First alert", "Repeat"
    )), "Figure 2 overview and example")
    atlas = " ".join(pages[1].split()).partition("Table 1:")[2].partition("Using SpaceWx-Bench")[0]
    need(all(t in atlas for t in ("Inputs and sampling", "Gaps", "26.8%", "8.0%", "37.0%", "4.3%", "2.9%", "0.0%", "630 of 9,648")), "Table 1 coverage")
    need(all(t in " ".join(pages[7].split()) for t in ("Keep the hard dates.", "Test a calibrated outlook.", "Test changes alongside levels.", "Count each storm once.")), "ML practice")
    words = {t[4]: t for t in document[1].get_text("words") if t[1] < 100}
    for task, replay in (("D7", "R1"), ("D5", "R2"), ("D6", "R3")):
        need(task in words and replay in words and words[task][0] < words[replay][0]
             and abs(words[task][1] - words[replay][1]) < 2, "Figure 2 " + task + " to " + replay)
    for word in ("To compare architectures", "disagree on ten storms", "18 false hours per hit",
                 "accounting for report reuse", "148 targets without either forecast"):
        need(word in body, "ML reporting " + word)
    need(all("Figure " + str(i) + ":" in pages[p-1] for i,p in enumerate([1,2,3,4,6],1)), "main figure placement")
    need(all("Table " + str(i) + ":" in pages[p-1] for i,p in enumerate([2,3,4,5,6,7,7],1)), "main table placement")
    need(any("/3cc51099ccefe31bf649ae075a8ec2254de6dcf3/" in u and u.endswith("START-HERE.md") for u in urls), "model example link")
    need(any(u.endswith("/8fb6acfcb9c8099f468a46d21c7972868b6bd062/kits/SpaceWx-Bench-ML.zip") for u in urls)
         and "train.py" in guide and "mlp.py" in guide, "ML example")
    need(all(t in body for t in ('66 annual', '16 strict orders', '399 fewer','0.152 nT', '4,594')),
         'external comparisons and rule sensitivity')
    need(all(any(u.endswith(name) for u in urls) for name in ('cross3/pairs.csv','transfer/out/ep_pairs.csv')),
         'external records')
    need(all(any(u.endswith("/3cc51099ccefe31bf649ae075a8ec2254de6dcf3/" + k) for u in urls) for k in ("docs/PROTOCOL.md", "analysis/freeze.py")), "protocol links")
    need(all(t in body for t in ("Fixed split", "Annual folds", "What stays frozen?", "R1 comparison", "Joint ceiling", "8,311")), "input and policy guide")
    need(all(t in full for t in ("2,279","1,008 and 945","Reserve","Score only")), "classifier sensitivity and controls")
    need(all(t in pages[2] for t in ("Forecast scores.", "Service decisions.", "D5/R2", "D6/R3")), "results guide")
    need(all(t in " ".join(pages[1].split()) for t in ("three physical settings", "D4", "D7", "Solar Orbiter")), "physical coverage")
    need(all(t in " ".join(pages[7].split()) for t in ("Replay and metric", "R2 Flare days", "R3 Flux MAE", "0.091", "3.72%")), "replay and baselines")
    need(all(v in pages[20] for v in ('Table 24:', 'Table 25:', '1,190', '0.421', '1,098', '0.044547', '0.045023')), 'additional baseline and training controls')
    need(all(v in body for v in ('120', '0.159', '637', '29 versus 37')), 'main sensitivity results')
    need(any(u.endswith('0880ae246048a429887784a9354c27d1a56a73b3/analysis/roster') for u in urls), 'expanded reproduction')
    need(all(v in " ".join(pages[9:]) for v in ("0.000148", "287,840", "10,715")), "R3 appendix detail")
    need("0.052%" in full and "28.34" in full, "transfer and utility detail")
    top = pages[0].partition("Abstract")[0]
    has_contact = "@" in top
    placeholder = bool(re.search(
        r"authors?\s+pending|placeholder|anonymous|@example\.(org|net|com)",
        top, re.I,
    ))
    pending = placeholder or not has_contact
    if not placeholder:
        names_expected = ("Zhibin Zhou", "Yanjie Fu", "Yunlong Li", "Ziming Zou")
        offsets = [top.find(person) for person in names_expected]
        need(min(offsets) >= 0 and offsets == sorted(offsets), "author order")
        normalized = " ".join(top.split())
        need(normalized.count("National Space Science Center, Chinese Academy of Sciences") == 3
             and normalized.count("University of Macau") == 1, "affiliation counts")
        need("Corresponding author" in pages[0], "corresponding author note")
    return dict(
        sha256=digest,
        reference_preview=digest == REF,
        pages=len(pages),
        headings=headings,
        captions=captions,
        references=sum(numbers.values()),
        font_objects=len(fonts),
        internal_destinations=len(internal),
        uri_annotations=len(urls),
        issues=issues,
        possible_placeholder=placeholder,
        contact_listed=has_contact,
        result="inspect_layout"
        if issues
        else "confirm_contact"
        if pending
        else "layout_ok",
        manual_author_confirmation_required=True,
    )


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("pdf", type=Path)
    a = p.parse_args()
    data = a.pdf.read_bytes()
    with pdf.open(stream=data, filetype="pdf") as document:
        result = inspect(document, sha256(data).hexdigest())
    print(json.dumps(result, indent=2))
    return {"inspect_layout": 1, "confirm_contact": 2, "layout_ok": 0}[result["result"]]


if __name__ == "__main__":
    raise SystemExit(main())
