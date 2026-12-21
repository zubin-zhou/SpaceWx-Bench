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

REF = "4904e09a9f99ca1ee608cb48564ae2b9e0f1e5e67653a2d73af5fb264d6f03ac"
TITLE = "SpaceWx-Bench: Forecast Accuracy and Event Coverage in Space Weather Prediction"
KEYS = ('https://github.com/zubin-zhou/SpaceWx-Bench/tree/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/experiments/support/benchmark/issue_grid', 'https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/kits/SpaceWx-Bench-Start.zip', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/analysis/warnings', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/experiments/resource', 'https://github.com/zubin-zhou/SpaceWx-Bench/blob/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/SOURCES.md', 'https://github.com/zubin-zhou/SpaceWx-Bench/blob/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/docs/DATA_CARD.md', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/docs/technical', 'https://ccmc.gsfc.nasa.gov/tools/DONKI/')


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
    for text in ('67,028', '24,089', '23,489', 'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'R1', 'R2', 'R3', '9,648', '7,841', 'Codex', '999', '263', '287,840', 'DLinear', 'PatchTST', 'CatBoost', '3.72%', 'WeatherBench-X', '21,557', '95%', '5.53', '3.61', '0.000148', '0.152', '0.020', 'Holm', '0.044440', '0.044416', '20,000', '35.05', '11.00', '412', '111', '1,004', '110', '38 of 104', '0.045068', '15.73', '7.55', '26.13', '21.88', '20.75', '136.96', '208', '34 repeats', '63', '29', '38', '10.25', '28.34', '127', '2,559', '4,824', '439 of 440', '0.091', '5 of 39', '261', '9 January', '419', '349', 'eight more events', '1–12 storms', '28 versus 26', '987', '199', '1,818', '29,868', '--study', '--source', '987 of 999', '3–9 hours', '127', 'coverage', 'Related work', 'WeatherBench-X', 'CCMC Flare Scoreboard', 'SuryaBench', 'MagNet', 'SWORD Track 1', 'SensorFault-Bench', 'Selecting cases.', 'Selecting versions.', 'Scoring shared failures.', '87-entry', '13 chronological splits', '87 through 239', '150 of these 153', '31 intervals in time', '231 nested', '22.835', '0.044675', '7.951', '25.032', '8.065', '1,077', '2.083', '4,840', '63', '104', '29,868', '12 of 23 dates', '29 versus 38', '846', '894', '7ae99bb8'):
        need(text in body, 'main content ' + text)
    need(all(n in " ".join(pages[9:]) for n in ("126, 127 and 128","8,844","17,688","0.541","0.933","10.231","11.005","35.054","45,189,129","0.12486","0.12492","82,880","6,339","WSA","2.7893","20,792","2,287","2,904","653","5.1875","0.0036","0.0429","2,104","572","0.357","429","282","9,034","witnesses.csv","0.000501","0.001256","0.000039","3,289","8,791","0.06838","0.06103","9,018","435","398","1,311","1,314","1,116","1,014","978","21,557","0.80")), "appendix precision")
    need(all(v in " ".join(pages[9:]) for v in ("0.1588","0.1444","21.616","16.693","4.015","3.533","Surya")), "Surya evidence")
    need(len(pages) == 19, "edition length")
    need(any("kits/SpaceWx-Bench-Start.zip" in k.get("uri", "") for k in document[0].get_links()), "starter on the first page")
    level1 = [(t, p) for level, t, p in document.get_toc() if level == 1]
    main = [int(t.split()[0]) for t, p in level1 if p <= 8 and re.match(r"\d+ ", t)]
    need(main == list(range(1, 10)), "main sections 1 to 9")
    appendices = [t[0] for t, p in level1 if re.match(r"[A-P] ", t)]
    need(appendices == list("ABCDEF"), "appendix order A to F")
    need(headings["References"] == [9], "references must start after main text")
    need([p for t, p in level1 if t.startswith("A ")] == [headings["References"][0] + 1], "appendix start")
    numbers = Counter(int(x) for s in pages for x in re.findall(r"^\[(\d+)\]", s, re.M))
    need(numbers == Counter(range(1, 48)), "numbered references 1 to 47")
    captions = {}
    for label, total, inside in (("Figure", 5, 5), ("Table", 22, 8)):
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
    need(all(cmd in full for cmd in (
        "python wxbench.py check", "python wxbench.py coverage",
        "python wxbench.py trial --omni --out ../demo", "python wxbench.py trial --source ../inputs",
        "python wxbench.py tradeoff --out ../curve", "python checks/recount_curve.py", "python analysis/tradeoffs/allocation.py",
        "python analysis/warnings/stress.py --out ../bounds.csv",
        "python analysis/warnings/decision.py --out ../choices",
        "python analysis/decisions/coverage.py", "python analysis/decisions/check.py --intervals",
        "python wxbench.py data --cache ../raw --fetch", "python wxbench.py run --tasks D1 D2 D3",
    )), "replay commands")
    need("technical reference" in full.lower() and "249" in full and
         "wxbench.py check" in full, "technical reference and provider access")
    need("–out" not in full and "–model" not in full and "–external" not in full, "CLI punctuation")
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
