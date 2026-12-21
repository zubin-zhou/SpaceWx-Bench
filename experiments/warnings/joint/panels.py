"""Build joint comparisons from the two previously scored archives."""

from collections import defaultdict
from datetime import date

from archive import DAY, HOURS, SCALE, N, dates, decimal, dsd, need, save, write
from frontier import Episode, check_episodes, problem, shortest_episode, single, verify
from menus import actions, bulletin_options, menu_hash, radio_options, reports, sealed

MENUS = {
    "radio": "b2935d05b4dba5b4d65490a86b498dbef8e56dcec6e9824fef90c2fe794a605f",
    "iem": "488431ea06406bbe8704ce4113669f5c6ced93291b1cba999f83071e236253ad",
    "ncei": "2fc5d896b91c4152d197c8d92e1ed1f954209274860c9b89773906aa2fe3da4e",
}
RADIO = tuple(
    (k, h, k + "_plus", k)
    for k in ("H", "P", "G", "Q")
    for h in HOURS
    if not (k in ("P", "Q") and h == 69)
)
DIRECT = tuple((k, h, k, "x") for k in ("f", "half") for h in HOURS)
ALL = RADIO + DIRECT
IDS = tuple(k + str(h) for k, h, _, _ in ALL)
GROUPS = {"all10": tuple(range(10))}
for label, _, _, _ in ALL:
    GROUPS[label] = tuple(i for i, r in enumerate(ALL) if r[0] == label)


def offers(source, out=None):
    data = reports(source)
    a = actions(data)
    f = sealed(source, a)
    menus = dict(radio=radio_options(source, data, a, f), **dict(bulletin_options(source)))
    hashes = {k: menu_hash(v) for k, v in menus.items()}
    need(hashes == MENUS, "Unexpected release options")
    if out is not None:
        save(out / "menus.json", hashes)
    return menus


def loss(arm, truth):
    def value(h, a, b):
        if h not in arm:
            return 0  # Different dates support different leads at the endpoints.
        day, f = arm[h]
        y = truth[day]
        return abs(f[a] - y) - abs(f[b] - y)

    return tuple(value(h, a, b) for _, h, a, b in ALL)


def radio_events(opts, truth, cap):
    labels = {str(t): truth[t][1] * SCALE for t in dates()}
    episodes = []
    for day, first, states in opts:
        values = {
            absent: loss(arm, labels)
            for absent, arm in states.items()
            if all(first[file] <= cap for file in absent)
        }
        episodes.append(Episode(day, values))
    need(all(sum(h in s[()] for d, f, s in opts) == N for h in HOURS), "D6 denominator")
    need(
        all(
            date.fromisoformat(v.name) - date.fromisoformat(u.name) == DAY
            for u, v in zip(episodes, episodes[1:])
        ),
        "Outage calendar",
    )
    return episodes


def bulletin_events(source, menus):
    y = defaultdict(list)
    for filename in ("kp.csv", "kp26.csv"):
        for r in source.rows(filename):
            stamp = r["target_utc"]
            cells = y[stamp[:10]]
            need(stamp[10:] == f"T{len(cells) * 3:02}:00:00Z", "Kp bin")
            cells.append(int(r["kp_thirds"]))
    flare = {r["target_utc"][:10]: 100 * int(r["flux"]) for r in source.rows("flare.csv")}
    need(
        len(y) == 1369 and set(y) == set(flare) and all(len(row) == 8 for row in y.values()),
        "D4 and D5 calendar",
    )
    for src in ("iem", "ncei"):
        result = []
        for t, _, states in menus[src]:

            def score(new, old):
                a = sum(
                    abs(x - z) - abs(w - z) for x, w, z in zip(new[:8], old[:8], y[t], strict=True)
                )
                b = (new[8] - flare[t]) ** 2 - (old[8] - flare[t]) ** 2
                return (a, b)

            result.append(Episode(t, {lost: score(*arms) for lost, arms in states.items()}))
        check_episodes(result)
        yield src, "2023-25", result[:1096]
        yield src, "2026", result[1096:]


def series(source, menus):
    labels = dsd(source)
    for cap in (3541, 3542, 10800):
        events = radio_events(menus["radio"], labels, cap)
        for name, cols in GROUPS.items():
            for mode in ("reverse", "protect") if cap == 3542 else ("reverse",):
                yield f"radio_{cap}_{mode}_{name}", events, cols, [IDS[j] for j in cols]
    for src, period, events in bulletin_events(source, menus):
        yield f"{src}_{period}_reverse_pair", events, (0, 1), ["D4", "D5"]


def cost(s):
    return int(s) if s != "" else None


def previous(source, rows):
    radio = {r["contrast"]: r for r in source.rows("bounds.csv")}
    bulletin = {(r["clock"], r["period"], r["task"]): r for r in source.rows("summary.csv")}
    checked = 0
    for (archive, period, mode, tag), row in rows.items():
        if mode != "reverse":
            continue
        if archive == "radio":
            if tag.startswith("half"):
                continue
            _, h, a, b = ALL[IDS.index(tag)]
            r = radio[f"{h}_{a}-vs-{b}"]
            need(abs(float(row["gap"]) - float(r["estimate"])) < 1.01e-10, "Original D6 score")
            if period == "10800":
                need(cost(r["files_cap"]) == row["minimum"], "D6 marginal cost")
            else:
                first = cost(r["first_strict"])
                if first is None or first > int(period):
                    need(row["minimum"] is None, "Premature reversal")
                elif first == int(period):
                    need(cost(r["files_first"]) == row["minimum"], "First reversal")
        else:
            r = bulletin[archive + "-end", period, tag]
            need(
                int(r["numerator"]) == row["sum"] and cost(r["reverse_files"]) == row["minimum"],
                "Original bulletin marginal",
            )
        checked += 1
    need(checked == 47, "Marginal overlap")
    return checked


def check(source, menus, proofs, out):
    individual, joint, margins, episodes, used = {}, [], [], [], set()
    for key, events, cols, labels in series(source, menus):
        archive, period, mode, group = key.split("_")
        files = check_episodes(events)
        p = problem(events, cols, mode == "protect")
        result = verify(p, proofs[key])
        used.add(key)
        costs = []
        for j, tag in enumerate(labels):
            m = single(p, j)
            costs.append(m)
            den = N * SCALE if archive == "radio" else len(events) * (24 if tag == "D4" else 10000)
            row = dict(
                archive=archive,
                cap_or_period=period,
                mode=mode,
                comparison=tag,
                sum=p.nominal[j],
                divisor=den,
                gap=decimal(p.nominal[j], den),
                minimum=m,
            )
            idx = archive, period, mode, tag
            need(individual.setdefault(idx, row) == row, "Conflicting marginals")
            if result["minimum"] is not None:
                value = result["strict_margins"][j]
                sign = (1 if p.nominal[j] > 0 else -1) * (-1 if mode == "reverse" else 1)
                margins.append(
                    dict(
                        scenario=key,
                        comparison=tag,
                        original=row["gap"],
                        signed_total=sign * value,
                        divisor=den,
                        witness_gap=decimal(sign * value, den),
                    )
                )
        necessary = None if None in costs else max(costs)
        optimum = result["minimum"]
        if optimum is not None:
            need(necessary is not None and optimum >= necessary, "Joint optimum")
        joint.append(
            dict(
                scenario=key,
                comparisons=len(cols),
                episodes=len(events),
                eligible=files,
                max_separate=necessary,
                minimum=optimum,
                leaves=result["leaves"],
                status="impossible" if optimum is None else "exact",
            )
        )
        if mode == "reverse" and period == "3542":
            episodes.append(dict(group=group, **shortest_episode(events, cols)))
    need(used == set(proofs) and len(joint) == 32, "Missing or extra claims")
    overlap = previous(source, individual)
    write(out / "marginal.csv", individual.values())
    write(out / "joint.csv", joint)
    write(out / "margins.csv", margins)
    write(out / "outages.csv", episodes)
    return dict(
        joint=len(joint),
        comparisons=len(individual),
        matched=overlap,
        impossible=sum(j["minimum"] is None for j in joint),
        leaves=sum(j["leaves"] for j in joint),
    )
