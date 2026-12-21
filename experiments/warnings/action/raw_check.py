"""Optional independent check of historical originals and exact dated replays.
Accepts local files only. Inputs need not be redistributed to rerun the score study.
"""

import base64
import hashlib
import re
import sys
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import need, original, read, save, sha

ABC = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def radio(text, d):
    def field(d):
        return "%02d %s" % (d.day, ABC[d.month - 1])

    hit = re.findall(r"^Observed\s+(\d+ \w+)\s+(\d+)\s*$", text, re.M | re.I)
    future = re.findall(
        r"^Predicted\s+(\d+ \w+-\d+ \w+)\s+(\d+) */ *(\d+) */ *(\d+)\s*$", text, re.M | re.I
    )
    if len(hit) != 1 or len(future) != 1:
        return None
    required = field(d + timedelta(days=1)) + "-" + field(d + timedelta(days=3))
    if hit[0][0].lower() != field(d).lower() or future[0][0].lower() != required.lower():
        return None
    return [int(hit[0][1]), *map(int, future[0][1:])]


def verify_legacy(data, z):
    index = {r["date"]: r for r in read(data / "earlier.csv")}
    counts = Counter()
    with zipfile.ZipFile(z) as stream:
        for key in stream.namelist():
            name = Path(key).name
            if (
                not re.fullmatch("[0-9]{8}RSGA.txt", name)
                or not "20121226" <= name[:8] <= "20221228"
            ):
                continue
            d = date.fromisoformat(name[:8])
            r = index.pop(str(d))
            raw = stream.read(key)
            need(sha(raw) == r["doc"], "Dated issue identity")
            text = raw.decode("ascii")
            parts = re.search(
                r"^:Issued:\s+(\d{4})\s+(\w{3})\s+(\d+)\s+(\d\d)(\d\d)", text, re.M | re.I
            )
            y, m, a, h, j = parts.groups()
            issue = datetime(int(y), ABC.index(m.title()) + 1, int(a), int(h), int(j))
            need(issue.isoformat() + "Z" == r["issue"], "Issue clock")
            values = radio(text, d)
            result = (
                "issue_date_or_hour"
                if issue.date() != d or issue.hour < 20
                else "field_or_date"
                if not values
                else "ready"
            )
            need(result == r["status"], (name, result, r["status"]))
            if result == "ready":
                need(
                    [int(r["x"]), *map(int, r["forecast"].split("/"))] == values,
                    "Numerical mismatch",
                )
            else:
                need(not r["x"] and not r["forecast"], "Invalid values present")
            counts[result] += 1
    need(not index and counts["ready"] == 3617, "Legacy roster")
    return dict(counts)


def geomag(text, cell):
    parsed = {}
    for line in text.splitlines():
        if re.match(r"^\d\d-\d\dUT", line.strip()):
            x = re.findall(r"\b\d+[.]\d+\b", line)
            need(len(x) == 3, "Kp row")
            for k in (1, 2):
                parsed["d%d_kp" % k + line.strip()[:2]] = round(float(x[k]) * 3)
        if line.strip().lower().startswith("r3 or greater"):
            x = re.findall(r"(\d+)%", line)
            need(len(x) == 3, "X-class row")
            for k in (1, 2):
                parsed["d%d_r3" % k] = int(x[k])
    need(len(parsed) == 18 and all(int(cell[k]) == v for k, v in parsed.items()), "Bulletin fields")


def verify_replays(data, folder):
    digests = {r["cdx_digest"]: r for r in read(data / "digests.csv")}
    solar = {
        q["doc"]: [int(q["x"]), *map(int, q["forecast"].split("/"))]
        for q in read(data / "earlier.csv")
        if q["status"] == "ready"
    }
    files = {r["doc"]: r["sha256"] for r in original(data, "documents") if r["kind"] == "RSGA"}
    for r in original(data, "report"):
        if r["status"] == "ready":
            solar[files[r["doc"]]] = [int(r["flux"]), 0, 0, 0]
    for r in original(data, "values"):
        if files.get(r["doc"]) in solar and r["flux"]:
            solar[files[r["doc"]]][int(r["position"])] = int(r["flux"])
    messages = {r["sha256"]: r for r in original(data, "messages") if r["archive"] == "ncei"}
    count = Counter()
    for r in read(data / "captures.csv"):
        if not r["direct_sha256"]:
            continue
        when = re.sub("[^0-9]", "", r["stamp"])
        raw = (folder / (r["product"] + "-" + when)).read_bytes()
        copy = digests[r["digest"]]
        need(
            base64.b32encode(hashlib.sha1(raw, usedforsecurity=False).digest()).decode()
            == r["digest"]
            and sha(raw) == r["direct_sha256"] == copy["endpoint_sha256"],
            "Replay identity",
        )
        text = raw.decode("ascii")
        if r["product"] == "sgarf":
            need(
                radio(text, date.fromisoformat(when[:8])) == solar[copy["original_sha256"]],
                "RSGA replay",
            )
        else:
            geomag(text, messages[copy["original_sha256"]])
        count[r["product"]] += 1
    need(sum(count.values()) == 7, "Replay roster")
    return dict(count)


if __name__ == "__main__":
    data, old, crawl, out = map(Path, sys.argv[1:])
    receipt = dict(legacy=verify_legacy(data, old), captures=verify_replays(data, crawl))
    save(out, receipt)
    print(receipt)
