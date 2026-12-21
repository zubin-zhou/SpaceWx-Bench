"""A bounded repair for a historical TAP export. Accept only the frozen bytes."""

import hashlib
import json
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sha(x):
    return hashlib.sha256(x).hexdigest()


def recorded():
    src = ROOT / "table-proof.zip"
    if sha(src.read_bytes()) != "c484f1724c92672638caf21b7a82606633467fdd8e18c4c876ca95606acceba7":
        raise ValueError("Changed witness")
    with zipfile.ZipFile(src) as z:
        info = json.loads(z.read("record.json"))
        orders = [
            struct.unpack("<" + "H" * info["records"], z.read(k)) for k in ("order1", "order2")
        ]
    return info, orders


def index(data, rec):
    rows = data.decode("utf8").splitlines()
    out = {r.split(",")[0]: r for r in rows[1:]}
    if (
        len(out) != len(rows) - 1
        or len(out) != rec["records"]
        or sha("\n".join(sorted(out)).encode()) != rec["key_hash"]
        or rows[0] != rec["heading"]
    ):
        raise ValueError("Unexpected table keys, duplicates or schema")
    return out


def enc(rec, rows, order, no):
    ordered = [rows[k] for k in sorted(rows)]
    body = ("\r\n".join([rec["heading"]] + [ordered[i] for i in order]) + "\r\n").encode()
    if sha(body) != rec[no]["sha256"]:
        raise ValueError("Unrecognized content, cannot restore " + no)
    return body


def recover(data):
    rec, orders = recorded()
    rows = index(data, rec)
    count = 0
    for line in rec["restore"]:
        key = line.split(",")[0]
        count += int(line != rows[key])
        rows[key] = line
    body = enc(rec, rows, orders[0], "first")
    manifest = json.loads((ROOT / "archives.json").read_bytes())
    if sha(body) != manifest["pre/sidc_202609.csv"]["sha256"]:
        raise ValueError("wrong scored vintage")
    return body, count


def counterexample():
    rec, _ = recorded()
    changed = rec["changes"]
    example = rec["example"]
    dates = [i["granule"][5:15] for i in changed]
    q1 = []
    q2 = []
    fields = []
    for e in changed:
        x = e["printed_original"].split(",")
        y = e["comparison"].split(",")
        assert x[0] == y[0] == e["granule"]
        fields.extend(j for j in range(len(x)) if x[j] != y[j])
        if x[0][5:15] == example["day"]:
            q1.append(int(float(x[-1])))
            q2.append(int(float(y[-1])))
    legal = example["printed"]
    assert sorted(fields) == [4] * 5 + [5] * 3
    assert len(set(dates)) == 4 and len(set(tuple(v) for v in [q1, q2] + legal)) == 4
    assert all(
        sorted(v) == sorted(w)
        for v, w in zip(zip(q1, q2, strict=True), zip(*legal, strict=True), strict=True)
    )
    return dict(
        rows=rec["records"],
        changed=len(changed),
        days=len(set(dates)),
        issue_seconds=5,
        flux=3,
        date=example["day"],
        original_messages=legal,
        first=q1,
        second=q2,
    )


def verify(original, report):
    """Recreate both response hashes from one intake, the eight differences and permutations."""
    rec, orders = recorded()
    rows = index(original, rec)
    enc(rec, rows, orders[0], "first")
    for c in rec["changes"]:
        assert rows[c["granule"]] == c["printed_original"]
        rows[c["granule"]] = c["comparison"]
    other = enc(rec, rows, orders[1], "second")
    restored, n = recover(other)
    assert n == 8 and sha(restored) == rec["first"]["sha256"]
    first, second = report.split(b":Issued: 2003 Feb 27 ", 1)
    snippet = b":Issued: 2003 Feb 27 " + second.split(b":Issued: ", 1)[0]
    values = [
        int(line.split(b"FLUX:")[1].split(b"/")[0])
        for line in snippet.splitlines()
        if line.startswith(b"PREDICTIONS FOR ")
    ]
    assert values == sum(rec["example"]["printed"], [])
    return counterexample()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    root = Path(sys.argv[1])
    print(
        json.dumps(
            verify(
                (root / "pre/sidc_202609.csv").read_bytes(),
                (root / "sidc/2003-01-01.txt").read_bytes(),
            ),
            indent=2,
        )
    )
