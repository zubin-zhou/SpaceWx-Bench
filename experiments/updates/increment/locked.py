"""Fixed inputs and plain file I/O for the two conditional comparisons."""
import csv
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = "d8b4373924d65e3165591affc2375899ab74fd469d418a18629f9fc64dd91aee"
FROZEN = {
    "documents.csv": "31eacda892585ed86c58c85af045d3f480ad61febf3a837192ac3979d11854d2",
    "report.csv": "10c8ef7da92c5d40af79a8ee09a13f9f2df1314464598b421dc2a6a30c89fc8f",
    "values.csv": "72197cb7b0cc85b955ad88771ea6e58e93a0587a9c2dbfcfe5c65404c7f4be5d",
    "daily.csv": "acd31ae683b325a811f10122215a919ac7c49ebbd2be418f86b222089c9ee05b",
    "panel/losses.npz": "9cfa37217bfc465587d7bf791dd11b7934c809d18d2366f7f6f0ad2e6144862a",
    "diagnostics/diagnostics.npz": "e36a41b4c1a1cdcd0fd24aa181f509d7b63b1cba27c484e8c3392249aeb18aac",
}
END = "2026-12-13T15:09:54Z"
LEADS = (21, 45, 69)
YEARS = (2024, 2025, 2026)
KEY = ("target_utc", "lead", "decision_utc")
HISTORY = ("lag1", "lag2", "lag3", "lag4", "lag5", "lag6", "lag7", "rot27", "rot54")
OLDER = ("old1", "old2")
CURVE = ("other1", "other2")
SLOTS = HISTORY + OLDER + CURVE
HEADER = KEY + ("latest_release", "pair", "x", "step") + tuple(
    c for k in SLOTS for c in (k, k + "_absent")
)
OBS = ("label_release", "observed")


def must(condition, what):
    if not condition:
        raise ValueError(what)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(path, expected):
    must(sha(path) == expected, f"Unexpected file identity {path.name}")
    return path


def locked(root, name):
    verify(HERE / "protocol.md", PLAN)
    return verify(root / name, FROZEN[name])


def load(path):
    return json.loads(path.read_bytes())


def save(path, content):
    with path.open("x", encoding="ascii", newline="\n") as f:
        json.dump(content, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        must(len(reader.fieldnames) == len(set(reader.fieldnames)), "Duplicate column")
        for row in reader:
            must(None not in row and None not in row.values(), "Ragged CSV")
            yield row


def fmt(x):
    if isinstance(x, float):
        must(math.isfinite(x), "Non-finite table")
        return format(x, ".10f")
    return x


def write(path, records):
    n = 0
    with path.open("x", encoding="ascii", newline="") as f:
        for row in records:
            if not n:
                header = tuple(row)
                out = csv.writer(f, lineterminator="\n")
                out.writerow(header)
            must(tuple(row) == header, "Different row formats")
            out.writerow([fmt(x) for x in row.values()])
            n += 1
    must(n > 0, f"Empty table {path.name}")
    return n


def index(path, keys):
    result = {}
    for r in read(path):
        k = tuple(r[j] for j in keys)
        must(k not in result, "Repeated key")
        result[k] = r
    return result


def yearly_boundary(year):
    return f"{year - 1}-12-05T00:00:00Z"
