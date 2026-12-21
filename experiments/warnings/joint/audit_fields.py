"""Independent verification of the observed alternatives and fixed-prediction ranges."""

from collections import Counter, defaultdict

from independent import LEADS, UNIT, VARIANTS, close, midnight, ok, read, sec, unique


def compare_fields(v, out):
    observations = unique(read(out / "verifiers.csv"), lambda r: r["target"])
    ok(list(observations) == v.test, "Field dates")
    options = defaultdict(list)
    for r in v.z["values"]:
        if r["date"] not in observations or not int(r["flux"] or 0) > 0:
            continue
        doc = v.publications[r["doc"]]
        if doc["kind"] != "DAYIND":
            continue
        t = r["date"]
        if t > "2026-09-27":
            continue
        hours = sec(doc["issued_utc"]), sec(doc["archive_utc"])
        start = midnight(t) + 72000
        if min(hours) >= start and max(hours) + 59 <= start + 172800:
            options[t].append((hours, r["doc"], int(r["flux"])))
    alternatives = {}
    for t, record in observations.items():
        alt = {"dsd": v.y[t]}
        if t in v.copies:
            alt["report"] = v.copies[t][1]
            ok(record["report_id"] == v.copies[t][2], "Report identity")
        ok(int(record["followup"]) == int(t <= "2026-09-27"), "Follow-up")
        for k, j in (("first", 0), ("last", -1)):
            docs = sorted(options[t])
            status = "missing" if t <= "2026-09-27" else "incomplete"
            if docs:
                rows = [r for r in docs if r[0] == docs[j][0]]
                if len({z[2] for z in rows}) == 1:
                    alt[k] = rows[0][2]
                    ok(rows[0][1] == record[k + "_id"], "Edition")
                    status = "available"
                else:
                    status = "conflict"
            ok(record[k + "_status"] == status, status)
        for field in ("report", "dsd", "first", "last"):
            ok(record[field] == str(alt.get(field, "")), "Alternate label")
        alternatives[t] = alt
    for r in read(out / "overlap.csv"):
        f, g = r["reference"], r["alternative"]
        q = [a[g] - a[f] for a in alternatives.values() if f in a and g in a]
        ok(len(q) == int(r["common"]) and len(q) - q.count(0) == int(r["disagreement"]), "Overlap")
        close(sum(q) / len(q), r["signed"])
        close(sum(map(abs, q)) / len(q), r["absolute"])
    spans = unique(read(out / "ranges.csv"), lambda r: r["contrast"])
    common = read(out / "common.csv")
    changes = unique(read(out / "field_extrema.csv"), lambda r: (r["contrast"], r["target"]))
    counts = Counter()
    ok(len(spans) == 24 and len(common) == 96, "Coverage")
    for arm in VARIANTS:
        totals = defaultdict(Counter)
        ends = [0, 0]
        for h in [*LEADS, 0]:
            if arm in ["P", "Q"] and h in (0, 69):
                continue
            tag = arm + str(h) if h else "mean_" + arm
            divisor = len(v.test) * UNIT * (1 if h else 3)
            if h:
                a, b = {"adaptive": ("D", "C"), "f": ("f", "x"), "half": ("half", "x")}.get(
                    arm, (arm + "_plus", arm)
                )
                grouped = {}
                for t in v.test:
                    row = v.predictions[t, h]
                    grouped[t] = {}
                    for field, label in alternatives[t].items():
                        y = label * UNIT
                        val = abs(row[b] - y)
                        delta = abs(row[a] - y) - val
                        totals[t][field] += delta
                        grouped[t][field] = delta
            else:
                grouped = totals
            low, high, base = 0, 0, 0
            for t, options in grouped.items():
                u = min(options.values())
                w = max(options.values())
                low += u
                high += w
                base += options["dsd"]
                if u != w:
                    r = changes.pop((tag, t))
                    ok(
                        u == int(r["low_sum"]) == options[r["minimum"]]
                        and w == int(r["high_sum"]) == options[r["maximum"]],
                        "Witness",
                    )
                    counts["extrema"] += 1
            if h:
                ends[0] += low
                ends[1] += high
            row = spans[tag]
            ok(
                low == int(row["margin_low"]) and high == int(row["margin_high"]),
                "Reachable limits",
            )
            for k, val in [
                ("dsd", base),
                ("low", low),
                ("high", high),
                ("separate_low", low if h else ends[0]),
                ("separate_high", high if h else ends[1]),
            ]:
                close(val / divisor, row[k])
            counts["ranges"] += 1
            for rec in [r for r in common if r["contrast"] == tag]:
                x, y = rec["reference"], rec["alternative"]
                pair = [(r[x], r[y]) for r in grouped.values() if x in r and y in r]
                n = len(pair)
                ok(
                    n == int(rec["n"]) and sum(a != b for a, b in pair) == int(rec["changed"]),
                    "Common support",
                )
                o, f = [sum(nums) / (n * UNIT * (1 if h else 3)) for nums in zip(*pair)]
                close(o, rec["original"])
                close(f, rec["other"])
                close(f - o, rec["shift"])
                counts["paired"] += 1
    ok(not changes and counts["paired"] == 96, "Missing alternative")
    return dict(counts)
