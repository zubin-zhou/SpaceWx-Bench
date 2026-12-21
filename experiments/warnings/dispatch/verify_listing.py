"""Optional inspection of the names in the relevant NCEI historical indexes.

Only checks the filename interpretation of the fixed HTTP inventory.
Never downloads alternate files, imports data, or repairs a missing report.
"""

import argparse
from collections import defaultdict
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from time import sleep
import requests
from fetch import HERE, need, address, digest


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.files = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            v = dict(attrs).get("href", "")
            if re.fullmatch(r"[a-zA-Z0-9._-]+\.txt", v):
                self.files.append(v)


def run(out):
    ref = json.loads((HERE / "index.json").read_bytes())
    lookup = defaultdict(list)
    for k in ref:
        if k.endswith(".txt"):
            url = address(k).rsplit("/", 1)[0] + "/"
            lookup[url].append(k)
    checked = {}
    with requests.Session() as sess:
        for url, keys in sorted(lookup.items()):
            for i in range(3):
                sleep([0.32, 2, 8][i])
                try:
                    r = sess.get(url, timeout=(12, 35))
                    r.raise_for_status()
                    need(len(r.content) < 500000, "Directory overview")
                    break
                except requests.RequestException:
                    if i == 2:
                        raise
            links = Links()
            links.feed(r.text)
            nominal = {k for k in keys if ref[k]["status"] == 200}
            expected = set(keys)
            present = set(links.files)
            extras = [
                k
                for k in sorted(present - expected)
                if not k[:8].isdigit() or min(keys)[:8] <= k[:8] <= max(keys)[:8]
            ]
            checked[url] = dict(
                checked_slots=len(keys),
                expected=len(nominal),
                reported_absent=len(keys) - len(nominal),
                present_instead=sorted((present & expected) - nominal),
                absent_instead=sorted(nominal - present),
                alternate_filenames=extras,
                listed_names_sha256=digest(("\n".join(sorted(present)) + "\n").encode()),
            )
    summary = dict(
        directories=len(checked),
        **{
            s: sum(v[s] for v in checked.values())
            for s in ["checked_slots", "expected", "reported_absent"]
        },
        **{
            s: sum(len(v[s]) for v in checked.values())
            for s in ["present_instead", "absent_instead", "alternate_filenames"]
        },
    )
    with out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(dict(summary=summary, listing=checked), f, indent=1)
        f.write("\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    run(p.parse_args().out)
