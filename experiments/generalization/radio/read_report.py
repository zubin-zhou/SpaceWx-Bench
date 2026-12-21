"""Extract RSGA verification-independent measurements for the extra baseline."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from datetime import datetime, timedelta
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from source import require, sha, rsga_names, stamp
from grid import export, source
from curate import lines, from_line, locate, archive_time, MONTH
from archive import raw, paths

PLAN = "cf918f8664e3b1cc6f0b8b6c73eab3d05eea74827e25ae7443884a3a6f2aba70"


def extract(a):
    require(sha(HERE / "information.md") == PLAN, "Supplement")
    reports = {d["filename"]: d for d in source("documents.csv") if d["kind"] == "RSGA"}
    out = []
    for name, meta, data in raw(a, rsga_names()):
        record = reports.pop(name)
        text = lines(data.decode("ascii"))
        (i,) = [i for i, q in enumerate(text) if "Penticton 10.7 cm Flux" in q]
        when = from_line(text[locate(text, ":Issued:")])
        sent = archive_time(meta)
        eligible = max(sent, when + timedelta(seconds=59))
        require(
            [record[k] for k in ("sha256", "issued_utc", "archive_utc", "eligible_utc")]
            == [meta["sha256"], stamp(when), stamp(sent), stamp(eligible)],
            name,
        )
        label, day, month, f = text[i + 1].split()
        origin = datetime.strptime(name[:8], "%Y%m%d")
        (dt,) = [
            t
            for t in (origin, origin - timedelta(days=1))
            if (day, month) == (f"{t.day:02d}", MONTH[t.month - 1])
        ]
        value = "" if f == "NA" else int(f)
        start = origin + timedelta(days=1)
        end = start + timedelta(days=2)
        expected = (
            f"Predicted{start.day:02d}{MONTH[start.month - 1]}-{end.day:02d}{MONTH[end.month - 1]}"
        )
        dates = dt == origin and "".join(text[i + 2].split()).startswith(expected)
        require(label == "Observed" and dates == (record["status"] == "ready"), name)
        status = "ready"
        if not dates:
            status = "date_conflict"
        elif not value or value < 0:
            status = "invalid"
        elif min(when, sent) < dt.replace(hour=20):
            status = "too_early"
        out.append(
            dict(
                doc=record["doc"],
                date=dt.date().isoformat(),
                flux=value,
                release=stamp(eligible),
                status=status,
            )
        )
    require(not reports, "All RSGA files")
    a.out.mkdir(parents=True, exist_ok=False)
    path = a.out / "report.csv"
    export(path, out)
    if a.verify:
        require(sha(HERE / "data/report.csv") == sha(path), "RSGA observations")
    print(len(out), Counter(r["status"] for r in out), sha(path))


if __name__ == "__main__":
    p = paths(ArgumentParser(description=__doc__))
    p.add_argument("--verify", action="store_true")
    p.add_argument("--out", required=True, type=Path)
    extract(p.parse_args())
