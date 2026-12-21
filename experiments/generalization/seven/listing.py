"""Optional independent check for date aliases in the historic evening archive."""

import argparse
from collections import defaultdict, Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
from time import sleep
from collect import HERE, BASE, need, calendar, requests


class Names(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            name = dict(attrs).get("href", "")
            if name and "/" not in name and "?" not in name and ":" not in name:
                self.names.append(name)


def run(out, check):
    dates = defaultdict(list)
    for n in calendar():
        dates[n[:6]].append(n)
    result = {}
    with requests.Session() as s:
        for key, group in dates.items():
            url = BASE + key[:4] + "/" + key[4:] + "/"
            for i in range(4):
                sleep([0.6, 2, 8, 16][i])
                try:
                    r = s.get(url, timeout=(15, 40))
                    if r.status_code == 404:
                        found = []
                    else:
                        r.raise_for_status()
                        need(len(r.content) < 500000 and "Index of" in r.text, "Wrong index")
                        parser = Names()
                        parser.feed(r.text)
                        found = sorted(
                            v
                            for v in parser.names
                            if not v[:8].isdecimal() or group[0][:8] <= v[:8] <= group[-1][:8]
                        )
                    break
                except requests.RequestException:
                    if i == 3:
                        raise
            result[key] = dict(
                status=r.status_code,
                slots=len(group),
                names=found,
                aliases=sorted(set(found) - set(group)),
                name_sha256=sha256("\n".join(found).encode()).hexdigest(),
            )
            print(key, r.status_code, len(found), result[key]["aliases"][:5], flush=True)
    print("Directory statuses", Counter(r["status"] for r in result.values()))
    if check:
        validate(result)
    with out.open("x", encoding="utf8", newline="") as f:
        f.write(json.dumps(result, indent=1) + "\n")


def validate(record):
    meta = json.loads((HERE / "sources.json").read_bytes())
    names = sorted(k for r in record.values() for k in r["names"])
    need(
        list(meta) == list(calendar())
        and names == [k for k, v in meta.items() if v["status"] == 200],
        "Inventory changed or names differ",
    )
    print("All listed slots agree", len(names), len(meta) - len(names))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    run(args.out, args.check)
