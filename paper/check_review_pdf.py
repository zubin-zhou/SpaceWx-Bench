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

REF = "6f089ae379466f85b6fe45715167353b4dd7d29dd8d11f8c11e8e2cff238816a"
TITLE = "SpaceWx-Bench: Evaluating Space Weather Forecasts from Input Data to Storm Warnings"
KEYS = ('https://github.com/zubin-zhou/SpaceWx-Bench/blob/4739f19063047c54f11fb9e952ec521a73766fa9/SOURCES.md', 'https://github.com/zubin-zhou/SpaceWx-Bench/blob/4739f19063047c54f11fb9e952ec521a73766fa9/docs/DATA_CARD.md', 'https://github.com/zubin-zhou/SpaceWx-Bench/blob/4739f19063047c54f11fb9e952ec521a73766fa9/experiments/unified/stability/out/tracking.csv', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/analysis/matched', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/analysis/matched/results', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/docs/technical', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/experiments/atlas/models', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/experiments/certify', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/experiments/controls', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/experiments/replication', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/experiments/resource', 'https://github.com/zubin-zhou/SpaceWx-Bench/tree/4739f19063047c54f11fb9e952ec521a73766fa9/experiments/unified/time', 'https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/4739f19063047c54f11fb9e952ec521a73766fa9/kits/SpaceWx-Bench-Start.zip')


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
    for text in ('29.2', '147 hours', '18 to 28', '22.83', '0.175', '0.943', '0.135', '8.2', '25.5', '126', '18 hours per hit', '439 of 440', '33.0', '951', '84', '80', 'Abstract', '67,028', '24,089', '23,489', 'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'R1', 'R2', 'R3', '9,648', '7,841', 'Codex', '756', '999', '1,192', '263', '287,840', 'DLinear', 'PatchTST', 'CatBoost', '104', '3.72%', 'WeatherBench-X', '21,557', '1,074', '95%', '5.53', '3.61', '0.000148', '0.007', 'SuryaBench', '0.152', '0.020', 'Holm', '0.044440', '0.044416', '20,000', '35.05', '11.00', '412', '111', '1,004', '110', '75 additional false hours', '38 of 104', '123', '0.045068', '0.000972', '0.000320', '597', '210', '264', '3.6%', 'Shared segments', 'Greedy search', '0.0013', '0.043923', '9,648', '0.338', '1,077', '.044683', '.045184', '4,824', '21 April', '19 April', '588', '42 to 48', 'python analysis/history/replay.py --out storms'):
        need(text in body, 'main content ' + text)
    need(all(n in " ".join(pages[9:]) for n in ("8,844","17,688","0.541", "0.933", "10.231", "11.005", "35.054", "45,189,129", "4.369873", "22.430920", "101.140010", "0.044440", "4,590", "0.001337")), "appendix precision")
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
    for label, total, inside in (("Figure", 7, 6), ("Table", 21, 8)):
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
    need(
        all(
            cmd in full
            for cmd in (
                "python try_forecast.py --replay --out trial",
                "python try_forecast.py --replay --templates",
                "python try_forecast.py --replay --from-csv blank",
                "python analysis/history/check.py", "python analysis/audit.py intervals",
                "python analysis/audit.py warnings --out ../warnings",
                "python analysis/audit.py matched",
                "python analysis/matched/replay.py ../warnings",
            )
        ),
        "replay commands",
    )
    need("technical reference" in full.lower() and "249" in full and "python analysis/evidence/check.py" in full, "technical reference and provider access")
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
