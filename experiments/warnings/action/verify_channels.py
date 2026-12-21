"""Independent reconstruction from issue-to-target expansion and integer losses."""

import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta
from zipfile import ZipFile

from verify_fit import require, rows
from verify_selection import close


def check(data, out):
    with ZipFile(data / "inputs.zip") as z:

        def source(name):
            return list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode())))

        messages = source("messages")
        x = {r["target_utc"][:10]: int(r["flux"]) * 100 for r in source("flare")}
        kp = {r["target_utc"]: int(r["kp_thirds"]) for f in ("kp", "kp26") for r in source(f)}
    names = {
        t["endpoint_sha256"]: t["original_sha256"]
        for t in rows(data / "digests.csv")
        if t["group"] == "ncei"
    }
    third = {}
    for v in rows(data / "iswa.csv"):
        if v["sha256"] not in names or not v["modified"].startswith(v["listing"]):
            continue
        key = names[v["sha256"]]
        third[key] = min(third.get(key, v["modified"]), v["modified"])
    # Expand each product into its two possible uses. Strings have canonical
    # UTC formatting, so sorting a candidate key also sorts the 12-hour slots.
    offer = defaultdict(list)
    for m in messages:
        s = m["archive"]
        if m["status"] not in ("retained", "chosen"):
            continue
        slot = m["scheduled_utc"]
        path = m["sha256"]
        for n in (1, 2):
            t = str(datetime.fromisoformat(slot).date() + timedelta(days=n))
            cut = str(datetime.fromisoformat(slot).date() + timedelta(days=n - 1)) + "T12:35:00Z"
            if t not in x:
                continue
            keys = ["d%d_kp%02d" % (n, h) for h in range(0, 24, 3)]
            vector = tuple(int(m[a]) for a in keys) + (int(m["d%d_r3" % n]),)
            modes = ["end", "start", "print_end", "print_start"]
            if s == "ncei" and path in third:
                modes += ["matched_only", "also_modified"]
            for clock in modes:
                optimistic = clock.endswith("start")
                use_print = clock.startswith("print")

                def read(v):
                    return v if optimistic else v[:17] + "59Z"

                ok = read(m["issued_utc"]) <= cut and (
                    use_print or (read(m["stamp_utc"]) if s == "iem" else m["stamp_utc"]) <= cut
                )
                if clock == "also_modified":
                    ok = ok and third[path] <= cut
                if ok:
                    offer[s, clock, t].append((slot, path, vector))
    blank = ("", "", (6,) * 8 + (5,))
    loss = defaultdict(list)
    book = {}
    for d in sorted(x):
        observed = [kp[d + "T%02d:00:00Z" % j] for j in range(0, 24, 3)]
        for name in ["iem", "ncei", "also_modified", "matched_only"]:
            for mode in (
                ["end", "start", "print_end", "print_start"] if name in ("iem", "ncei") else [name]
            ):
                s = name if name in ("iem", "ncei") else "ncei"
                chosen = sorted(offer[s, mode, d], reverse=True)
                take = chosen[0] if chosen else blank
                old = next(
                    (
                        v
                        for v in chosen
                        if v[0][11:16] != "12:30"
                        or str(datetime.fromisoformat(v[0]).date() + timedelta(days=1)) != d
                    ),
                    blank,
                )
                for task in ["D4", "D5"]:

                    def err(v):
                        return (
                            sum(abs(u - w) for u, w in zip(observed, v[2]))
                            if task == "D4"
                            else (x[d] - v[2][8]) ** 2
                        )

                    new, prev = err(take), err(old)
                    loss[task, name, mode, "2026" if d[:4] == "2026" else "2023-25"].append(
                        (new, prev)
                    )
                    if mode not in ("start", "print_start", "print_end"):
                        book[d, task, name] = take[1], old[1], new, prev
    scale = {"D4": 24, "D5": 10000}
    for r in rows(out / "clocks.csv"):
        a = loss[r["task"], r["source"], r["clock"], r["period"]]
        unit = scale[r["task"]] * len(a)
        require(
            int(r["n"]) == len(a)
            and close(sum(t[0] for t in a) / unit, r["include"])
            and close(sum(t[1] for t in a) / unit, r["withhold"]),
            "clock values",
        )
    for r in rows(out / "channel-ranges.csv"):
        p, q = [
            [v - u for u, v in loss[r["task"], s, r["clock"], r["period"]]] for s in ("iem", "ncei")
        ]
        den = scale[r["task"]] * len(p)
        require(
            close(sum(map(min, p, q)) / den, r["lower"])
            and close(sum(map(max, p, q)) / den, r["upper"]),
            "paired channels",
        )
    checks = 0
    for r in rows(out / "third-ledger.csv"):
        p, q, a, b = book[r["target"], r["task"], r["source"]]
        require(
            (p, q, a, b)
            == (
                r["include_doc"],
                r["withhold_doc"],
                int(r["include_loss"]),
                int(r["withhold_loss"]),
            ),
            "third site",
        )
        checks += 1
    require(checks == 1288, "ledger")
    return dict(two_channels=1369 * 2 * 4, third_cases=checks)
