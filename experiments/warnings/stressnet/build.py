"""Rebuild compact release identities and validation chains from the full distribution."""

import csv, io, json, sys, zipfile, hashlib
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spacewx import load_split
from spacewx.core import read, check, sha
from spacewx.paired.models import pack
from spacewx.development import history


def slot(t, i):
    day = datetime.fromisoformat(t[:10])
    return (day - timedelta(minutes=2850 - 720 * i)).strftime("%Y-%m-%dT%H:%M:%SZ")


def name(t):
    return datetime.fromisoformat(t[:-1]).strftime("%Y%m%d%H%Mthree_day_forecast.txt")


def build(dest):
    kp = defaultdict(list)
    versions = {}
    files = {}
    slots = {}
    for k, path, h in [
        (
            "D4",
            "kp/data/updates.csv",
            "4608ece4d429a2f53b72fa3cdb9346ff2c8dece23450a51720e244c215752a11",
        ),
        (
            "D4",
            "kp/data-2026/updates.csv",
            "39f8efc50f808a15aa1303e7b0464d10c881263a8ff8656b57b96ae62983e451",
        ),
        (
            "D5",
            "flare/forecasts.csv",
            "d82e63f5f3cd201e0731190274b8b92d7f07100f041a23fe2d950b8dcc4214ef",
        ),
    ]:
        f = ROOT / "experiments" / path
        check(sha(f) == h, "Changed bulletin source")
        for r in csv.DictReader(f.open(encoding="utf8", newline="")):
            if not r["issued_utc"] or (
                k == "D5" and (r["archive"] != "ncei" or r["state"] != "ok")
            ):
                continue
            t = r["target_utc"]
            s = r["scheduled_utc"]
            file = r["file" if k == "D4" else "message"]
            check(
                files.setdefault(s, file) == file and slots.setdefault(file, s) == s,
                "Release identity",
            )
            if k == "D4":
                kp[t].append([s, r["issued_utc"], int(r["kp_thirds"]), file])
            versions[k, t, s] = (
                file,
                r["issued_utc"],
                int(r["kp_thirds"]) / 3 if k == "D4" else int(r["r3_pct"]) / 100,
            )
    for k in ("D4", "D5"):
        for r in read(k, "train") + read(k, "test"):
            if r["clock"] != "header":
                continue
            t = r["target_utc"]
            for i in range(4):
                if not r[f"value_{i}"]:
                    continue
                s = slot(t, i)
                check(
                    versions[k, t, s] == (files[s], r[f"ready_{i}_utc"], float(r[f"value_{i}"]))
                    and max(s, r[f"ready_{i}_utc"]) <= r["decision_utc"],
                    "Wrong lag",
                )
    val = load_split("KP").val
    chains = []
    for d, t, x in zip(val.issue, val.target, val.x, strict=True):
        opts = [[s, v] for s, issued, v, file in sorted(kp[t], reverse=True) if max(s, issued) <= d]
        check((opts and opts[0][1] == x[1]) or (not opts and x[1] != x[1]), "KP validation latest")
        chains.append(opts)
    for d, t, h, p, opts in pack("header")["cases"]:
        check(
            [
                [s, v, file]
                for s, issued, v, file in sorted(kp[t], reverse=True)
                if max(s, issued) <= d
            ]
            == [[a, int(b), c] for a, _, _, b, c in opts],
            "KP test chain",
        )
    source = ROOT / "kits/SpaceWx-Bench-Records.zip"
    check(
        sha(source) == "caae96368b06266abff10c6b421e4a7b508e170b20a700dbab0b82d39de03ecb", "History"
    )
    with zipfile.ZipFile(source) as z, zipfile.ZipFile(io.BytesIO(z.read("inputs.zip"))) as b:
        raw = list(csv.DictReader(io.StringIO(b.read("N15-base.csv").decode())))
    index = {}
    for r, v in zip(raw, history(), strict=True):
        check(r["deadline"] == v["issue_utc"] and r["target"] == v["target_utc"][:10], "D6 join")
        if r["active"] == "1":
            check(r["observation"] == r["forecast"] and r["forecast"], "D6 file")
            index[r["deadline"], v["target_utc"]] = [r["forecast"], r["history"]]
    v = load_split("D6").val
    solar = [index.get((d, t), ["", ""]) for d, t in zip(v.issue, v.target, strict=True)]
    print(len(files), sum(name(s) != f for s, f in files.items()))
    obj = dict(KP=chains, D6=solar, files=files)
    b = json.dumps(obj, separators=(",", ":")).encode()
    with zipfile.ZipFile(dest, "x") as z:
        z.writestr(zipfile.ZipInfo("identities.json", (2026, 12, 17, 0, 0, 0)), b, compress_type=8)
    print(len(chains), len(solar), hashlib.sha256(b).hexdigest())


if __name__ == "__main__":
    build(Path(sys.argv[1]))
