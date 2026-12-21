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

REF = "531cbf9a65d4e40c692a78d0e929d29cfcfb90bf44de45ab65376ec7b657039d"
TITLE = "SpaceWx-Bench: When Do Forecast Updates Help?"
KEYS = (
    "/tree/main/experiments/models",
    "/tree/e8b9d4dd9efdc49d3c2c4a5e899c45846eb061e0/experiments/access",
    "https://github.com/ZubinZhou/SpaceWx-Bench",
    "/blob/9838b71f862727a5a74be186bac2d9c567f853fa/reproduce/records/paper/preserve.py",
    "/tree/main/experiments/alerts",
    "/tree/17555cde4d21f714b17f5163b5c08d227d29756e/experiments/decisions",
    "/tree/05e0ba88da88bca0611bf6e44fc657e3210ed78c/reproduce/records/leads",
    "/blob/05e0ba88da88bca0611bf6e44fc657e3210ed78c/reproduce/records/leads/decisions.csv",
    "/tree/9838b71f862727a5a74be186bac2d9c567f853fa/reproduce/records/paper",
    "/683c9855195b99e6886cbc8150489be471c31cca/companions/records/horizon/SpaceWx-Bench-Horizons.zip",
    "/tree/010e8680518f58272b3a0296c05b66129b5df1cf/reproduce/records/horizon",
    "/blob/010e8680518f58272b3a0296c05b66129b5df1cf/reproduce/records/horizon/SCORING.md",
    "/blob/21159710f512b132b28ae9afe82403bb41a7e540/experiments/records/TOOL.md",
    "/blob/35cfc77f1c1d59d8de9fd37fce1f9cc37e7bc10b/experiments/transfer/ADAPTER.md",
    "/blob/ed2595ef466cc03c2fab6e33ce18bce2069d6163/reproduce/COVERAGE.md",
    "/blob/ed2595ef466cc03c2fab6e33ce18bce2069d6163/reproduce/VALUE.md",
)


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
        headings[name] = hits
        need(len(hits) == 1 and hits[0] <= (9 if name == "References" else 8), name)
    body = " ".join(" ".join(pages[:8]).split())
    body = re.sub(r"(?<=[a-z])-\s+(?=[a-z])", "", body)
    need(
        all(
            k in body
            for k in (
                "Abstract",
                "Belgian",
                "No loss",
                "19.18",
                "4.94",
                "10,204",
                "2,918",
                "17,532",
                "1,462",
                "149,960",
                "147,800",
                "1,004",
                "1,461",
                "12 to 20 years",
                "0.064 MW",
                "one of 90",
                "322.5",
                "45 h",
                "Actual delivery remains unknown.",
                "4,371",
                "Codex",
                "31,714",
                "31,580",
                "31,300",
                "python -IBS check.py",
                "17,863",
                "98 of 981",
                "1,876",
                "8,256",
                "42 of 60",
                "360 tests",
                "74.93%",
                "75.02%",
                "73.51%",
                "75.66%",
                "55.23%",
                "53.40%",
                "73.90%",
                "29.5",
                "Weights.html",
                "5 January 2024",
                "Elexon Limited copyright and database right 2026",
            )
        ),
        "main results, disclosure, credit or rapid reproduction",
    )
    # A count that appears in both a table and the narrative must survive in both.
    # Allow the byline and typesetting to add digits, but require signed anchors.
    copies = {
        "6.060": 1, "43,416": 1, "31.93": 1, "33.70": 1, "5.30": 1, "960": 1, "240": 1,
        "147,800": 2,
        "19.18": 1,
        "4.94": 1,
        "1,462": 1,
        "31,300": 2,
        "1,461": 1,
        "−198": 2,
        "+0.115": 1,
        "−0.058": 1,
        "+0.078": 1,
        "+0.271": 1,
        "1,001": 1,
        "+82": 1,
        "−175.92": 1,
        "−7.161": 1,
        "96.7%": 1,
        "5,780": 1, "11,592": 1, "18,475": 1, "1.433": 1, "0.07564": 1, "0.07880": 1,
        "+0.166": 1,
        "−0.392": 1,
        "+0.045": 1,
        "−0.135": 1,
        "1219": 1,
        "+10.95": 1,
        "−60.00": 1,
        "+46.34": 1,
        "−9.15": 1,
        "−52.42": 1,
        "+3.03": 1,
        "24.87%": 1,
        "8.23": 1,
        "33.95": 1,
        "20.07": 1,
        "74.50": 1,
        "+0.176": 1,
        "+0.134": 1,
        "−0.052": 1,
        "+0.474": 1,
        "+0.565": 1,
        "0.023": 1,
        "−0.027": 1,
        "+0.027": 1,
    }
    signed = body.replace("-", "−")
    for number, minimum in copies.items():
        pattern = r"(?<![0-9])" + re.escape(number) + r"(?![0-9])"
        need(len(re.findall(pattern, signed)) >= minimum, "missing result " + number)
    level1 = [(t, p) for level, t, p in document.get_toc() if level == 1]
    main = [int(t.split()[0]) for t, p in level1 if p <= 8 and re.match(r"\d+ ", t)]
    need(main == list(range(1, 10)), "main sections 1 to 9")
    appendices = [t[0] for t, p in level1 if re.match(r"[A-L] ", t)]
    need(appendices == list("ABCDEFGHIJKL"), "appendix order A to L")
    numbers = Counter(int(x) for s in pages for x in re.findall(r"^\[(\d+)\]", s, re.M))
    need(numbers == Counter(range(1, 83)), "numbered references 1 to 82")
    captions = {}
    for label, total, inside in (("Figure", 6, 4), ("Table", 35, 6)):
        entries = [
            (int(x), i)
            for i, s in enumerate(pages, 1)
            for x in re.findall("^" + label + r" (\d+):", s, re.M)
        ]
        need(
            Counter(x for x, i in entries) == Counter(range(1, total + 1)),
            label + " captions",
        )
        need(all((i <= 8) == (x <= inside) for x, i in entries), label + " positions")
        captions[label] = dict(
            total=len(entries), in_main=sum(i <= 8 for x, i in entries)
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
                "python -IBS check.py demo --mode quick",
                "python -IB check.py rerun --mode replay",
                "python -IB check.py --full",
                "python -IB check.py --replay new-run",
            )
        ),
        "replay commands",
    )
    top = pages[0].partition("Abstract")[0]
    pending = bool(
        digest == REF
        or "@" not in top
        or re.search(
            r"authors?\s+pending|placeholder|anonymous|@example\.(org|net|com)",
            top,
            re.I,
        )
    )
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
        possible_placeholder=pending,
        result="inspect_layout"
        if issues
        else "complete_byline"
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
    return {"inspect_layout": 1, "complete_byline": 2, "layout_ok": 0}[result["result"]]


if __name__ == "__main__":
    raise SystemExit(main())
