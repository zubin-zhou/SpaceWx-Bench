"""Rebuild the earlier printed-time inventory from the pinned historical reports.
Run with the original Camporeale v1 ZIP (or the 4,735 selected files) and the
reference context.csv. This is not required when using the derived CSV.
"""

import csv
import hashlib
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

D = timedelta(days=1)
months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
sha = lambda b: hashlib.sha256(b).hexdigest()
LOCK = json.loads(Path(__file__).with_name("lock.json").read_bytes())


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def originals(path):
    with ZipFile(path) as z:
        data = {}
        for item in z.infolist():
            name = Path(item.filename).name
            if (
                not re.fullmatch("[0-9]{8}RSGA.txt", name)
                or not "20091231" <= name[:8] <= "20221230"
            ):
                continue
            require(name not in data and item.file_size < 100000, name)
            data[name] = z.read(item)
    sig = "".join(n + " " + sha(data[n]) + "\n" for n in sorted(data)).encode()
    require(sha(sig) == LOCK["earlier_sorted_identities"], "Historical report identities")
    return data


def day(d):
    return "%02d %s" % (d.day, months[d.month - 1])


def read(archive, context):
    data = originals(archive)
    require(sha(context.read_bytes()) == LOCK["inputs"]["context.csv"], "Earlier field ledger")
    with context.open(encoding="utf8") as f:
        rr = {r["filename"]: r for r in csv.DictReader(f) if r["doc"].startswith("history-")}
    require(
        len(rr) == 3642 and set(rr) == {n for n in data if "20121226" <= n < "20221229"}, "Roster"
    )
    for name, r in sorted(rr.items()):
        raw = data[name]
        require(r["sha256"] == sha(raw), name)
        origin = date.fromisoformat(name[:8])
        lines = [" ".join(x.lower().split()) for x in raw.decode("ascii").splitlines()]
        (header,) = [s for s in lines if s.startswith(":issued:")]
        _, y, m, d, hm, *_ = header.split()
        when = datetime(int(y), months.index(m) + 1, int(d), int(hm[:2]), int(hm[2:]))
        require(when.isoformat() + "Z" == r["issued_utc"], "Issue mismatch")
        obs = [s for s in lines if s.startswith("observed " + day(origin) + " ")]
        quote = [
            s
            for s in lines
            if s.startswith("predicted " + day(origin + D) + "-" + day(origin + 3 * D) + " ")
        ]
        vals = r["flux"].split("/")
        valid = (
            len(obs) == len(quote) == 1
            and obs[0].split()[-1].isdigit()
            and all(x.isdigit() for x in vals)
        )
        status = "ready"
        if when.date() != origin or when.hour < 20:
            status = "issue_date_or_hour"
        elif r["start"] != str(origin + D) or not valid:
            status = "field_or_date"
        else:
            require(
                [int(x) for x in quote[0].split(" ", 4)[-1].replace(" ", "").split("/")]
                == list(map(int, vals)),
                name,
            )
            require(min(int(obs[0].split()[-1]), *map(int, vals)) > 0, "Invalid flux")
        yield dict(
            date=origin,
            doc=r["sha256"],
            issue=r["issued_utc"],
            status=status,
            x=int(obs[0].split()[-1]) if status == "ready" else "",
            forecast=r["flux"] if status == "ready" else "",
        )


def main(path, context, out):
    data = list(read(path, context))
    with out.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, list(data[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    print(
        "Earlier files",
        len(data),
        sum(row["status"] == "ready" for row in data),
        sha(out.read_bytes()),
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
