"""Compare delivery assumptions without changing a forecast or selecting test cases.

Proof replay and restricted searches need only Python 3.11. Discovery is optional.
"""

from argparse import ArgumentParser
from dataclasses import dataclass, replace
from datetime import date, timedelta
from fractions import Fraction
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
JOINT = HERE.parent / "joint"
sys.path.insert(0, str(JOINT))
from archive import Archive, N, SCALE, decimal, digest, dsd, need, parse, save, write
from frontier import Episode, check_episodes, problem, single, verify
from menus import reports
from panels import GROUPS, IDS, bulletin_events, offers, radio_events

LOCK = "a57ff295c476ec6e6c4ef7f3c518a375da18386372fb39fd71b32695f1d01c7c"
VARIANTS = ("all", "current", "zero")


def source(path):
    need(digest(HERE / "lock.json") == LOCK, "Study manifest")
    spec = json.loads((HERE / "lock.json").read_bytes())
    need(digest(HERE / "DESIGN.md") == spec["design"], "Design")
    for name, expected in spec["joint"].items():
        need(digest(JOINT / name) == expected, name)
    # The content lock in Archive, not container timestamps, defines identity.
    return Archive(path)


@dataclass(frozen=True)
class Panel:
    name: str
    cap: int
    events: list
    cols: tuple
    names: tuple
    first: dict
    current: set
    divisors: tuple

    def select(self, variant):
        if variant == "all":
            return self.events
        if variant == "current":
            return [
                Episode(
                    e.name, {s: v for s, v in e.states.items() if all(f in self.current for f in s)}
                )
                for e in self.events
            ]
        need(variant == "zero", "Unknown mechanism")
        # Any nonempty miss at a date zeroes the contrast on that date.
        # Keeping just the cheapest singleton is exact under this restriction.
        out = []
        for e in self.events:
            states = {(): e.states[()]}
            if len(e.states) > 1:
                f = min(max(e.states, key=len))
                states[(f,)] = (0,) * len(e.states[()])
            out.append(Episode(e.name, states))
        return out

    def validate(self):
        need(len(self.cols) == len(self.names) == len(self.divisors), self.name)
        need(check_episodes(self.events) == len(self.first), "Miss roster")
        need(
            self.current <= set(self.first)
            and all(1 <= t <= self.cap for t in self.first.values()),
            "Current reports or cutoff",
        )
        need(set(self.first) == {f for e in self.events for f in max(e.states, key=len)}, self.name)
        start = date.fromisoformat(self.events[0].name)
        need(
            all(e.name == str(start + timedelta(days=i)) for i, e in enumerate(self.events)),
            "Noncontiguous schedule",
        )


def roster(menu, cap, is_current):
    first, current = {}, set()
    for t, clocks, _ in menu:
        for file, sec in clocks.items():
            if sec <= cap:
                need(file not in first, "Coupled episodes")
                first[file] = sec
                if is_current(t, file):
                    current.add(file)
    return first, current


def panels(archive):
    menus = offers(archive)
    truth = dsd(archive)
    stamp = {v.file: str(d) for d, v in reports(archive).items()}
    for cap in (3541, 3542, 10800):
        ev = radio_events(menus["radio"], truth, cap)
        first, current = roster(menus["radio"], cap, lambda t, f: stamp[f] == t)
        for group, cols in GROUPS.items():
            yield Panel(
                f"radio_{cap}_{group}",
                cap,
                ev,
                cols,
                tuple(IDS[i] for i in cols),
                first,
                current,
                (N * SCALE,) * len(cols),
            )
    scheduled = {
        (r["archive"], r["sha256"]): parse(r["scheduled_utc"])
        for r in archive.rows("messages.csv")
        if r["status"] in {"chosen", "retained"}
    }
    for src, period, ev in bulletin_events(archive, menus):
        segment = [q for q in menus[src] if (q[0][:4] == "2026") == (period == "2026")]

        def latest(t, file):
            d = scheduled[src, file]
            return d.hour == 12 and str(d.date() + timedelta(days=1)) == t

        first, current = roster(segment, 10800, latest)
        yield Panel(
            f"{src}_{period}",
            10800,
            ev,
            (0, 1),
            ("D4", "D5"),
            first,
            current,
            (24 * len(ev), 10000 * len(ev)),
        )


def raised(p, half_steps):
    # For integer gains, G > (1+r)|S| is equivalent to G > floor((1+r)|S|).
    need(half_steps in (0, 1, 2), "Unsupported effect size")
    return replace(p, rhs=tuple(n * (2 + half_steps) // 2 for n in p.rhs))


def nominate(panel, rho, variant):
    return f"{panel.name}_r{rho}_{variant}"


def discover(path, folder):
    from search import solve
    import scipy
    import numpy

    source_archive = source(path)
    folder.mkdir(parents=True, exist_ok=True)
    print("Discovery only", scipy.__version__, numpy.__version__, flush=True)
    failed = []
    for panel in panels(source_archive):
        panel.validate()
        for variant in VARIANTS:
            p0 = problem(panel.select(variant), panel.cols)
            for rho in range(3):
                p = raised(p0, rho)
                key = nominate(panel, rho, variant)
                target = folder / (key + ".json")
                try:
                    if target.exists():
                        cert = json.loads(target.read_bytes())
                    else:
                        cert = solve(p)
                    result = verify(p, cert)
                    if not target.exists():
                        save(target, cert)
                    print(key, result["minimum"], result["leaves"], flush=True)
                except (RuntimeError, ValueError) as err:
                    failed.append(key)
                    print("UNRESOLVED", key, str(err), flush=True)
    need(not failed, failed)


def tied_changes(panel):
    return tuple(
        sum(e.states[()][j] == 0 and any(row[j] for row in e.states.values()) for e in panel.events)
        for j in panel.cols
    )


def uniform(panel, nominal):
    # A file first misses when its eligibility time plus delay is strictly past the cutoff.
    ticks = sorted({0, *panel.first.values()})
    rows = []
    for t in ticks:
        miss = {f for f, s in panel.first.items() if s <= t}
        state = [
            e.states[tuple(f for f in max(e.states, key=len) if f in miss)] for e in panel.events
        ]
        totals = [sum(r[j] for r in state) for j in panel.cols]
        worst = max(Fraction(a, b) for a, b in zip(totals, nominal, strict=True))
        rows.append((worst, t, len(miss), totals))
    need(rows[0][3] == list(nominal), "Nominal delay")
    return min(rows), rows


def ranges(panel, nominal):
    """Try every nonempty interval, including dates at which no file can miss."""
    limits = {r: [0, None, None] for r in range(3)}
    signed = [1 if n > 0 else -1 for n in nominal]
    base = [abs(n) for n in nominal]
    count = [0]
    steps = [[0] * len(nominal)]
    for e in panel.events:
        keys = max(e.states, key=len)
        count.append(count[-1] + len(keys))
        steps.append(
            [
                v + 2 * s * (e.states[()][j] - e.states[keys][j])
                for j, v, s in zip(panel.cols, steps[-1], signed, strict=True)
            ]
        )
    n = len(panel.events)
    m = len(nominal)
    for a in range(n):
        left = steps[a]
        for b in range(a + 1, n + 1):
            right = steps[b]
            if right[0] - left[0] <= 2 * base[0]:
                continue
            achieved = 2
            for j in range(m):
                # Largest integer r such that twice the gain exceeds (2+r) |S|.
                attained = (right[j] - left[j] - 1) // base[j] - 2
                if attained < achieved:
                    achieved = attained
                    if achieved < 0:
                        break
            for r in range(achieved + 1):
                z = limits[r]
                z[0] += 1
                k = count[b] - count[a]
                days = b - a
                if z[1] is None or (k, days, a) < z[1]:
                    z[1] = k, days, a
                if z[2] is None or (days, k, a) < z[2]:
                    z[2] = days, k, a
    return limits


def encode(values):
    return " ".join("-" if n is None else str(n) for n in values)


def records(panel, proofs, out, details, delays, checks):
    panel.validate()
    versions = {v: problem(panel.select(v), panel.cols) for v in VARIANTS}
    nominal = versions["all"].nominal
    need(all(p.nominal == nominal for p in versions.values()), "Unequal origins")
    closest, states = uniform(panel, nominal)
    outage = ranges(panel, nominal)
    n = len(panel.events)
    changes = tied_changes(panel)
    for ratio, sec, files, sums in states:
        delays.append(
            dict(
                panel=panel.name,
                seconds=sec,
                misses=files,
                sums=encode(sums),
                worst_ratio=str(ratio),
                ties=sums.count(0),
            )
        )
    last = {v: 0 for v in VARIANTS}
    for r in range(3):
        distance, sec, affected, at_best = closest
        count, cheapest, shortest = outage[r]
        passes = 2 * distance < -r
        base = dict(
            panel=panel.name,
            cap=panel.cap,
            ratio=r / 2,
            columns=encode(panel.names),
            decisions=n,
            exposed=len(panel.first),
            current_exposed=len(panel.current),
            ties_changed=encode(changes),
            uniform_states=len(states),
            uniform_best_sec=sec,
            uniform_best_files=affected,
            uniform_best_ties=at_best.count(0),
            uniform_reversal=int(passes),
            ranges=n * (n + 1) // 2,
            successful=count,
            range_files=cheapest[0] if cheapest else None,
            range_days=shortest[0] if shortest else None,
            range_start=panel.events[shortest[2]].name if shortest else None,
        )
        for variant, p0 in versions.items():
            key = nominate(panel, r, variant)
            p = raised(p0, r)
            result = verify(p, proofs[key])
            minima = [single(p, j) for j in range(len(panel.cols))]
            hardest = None if None in minima else max(minima)
            cost = result["minimum"]
            need(cost is None or (hardest is not None and cost >= hardest), "Individual bound")
            need(cost is None or (last[variant] is not None and cost >= last[variant]), "Order")
            last[variant] = cost
            if variant == "all":
                need(not count or (cost is not None and cost <= cheapest[0]), "Range relaxation")
                need(not passes or (cost is not None and cost <= affected), "Uniform relaxation")
            if variant == "current":
                full = base["all_joint"]
                need(cost is None or (full is not None and full <= cost), "Missing restriction")
            base[variant + "_lower"] = hardest
            base[variant + "_joint"] = cost
            checks[key] = result["leaves"]
            for i, name in enumerate(panel.names):
                gap = None
                if cost is not None:
                    sign = 1 if nominal[i] < 0 else -1
                    gap = sign * (result["strict_margins"][i] + p.rhs[i] - p0.rhs[i])
                    need(-2 * gap * nominal[i] > r * nominal[i] ** 2, "Effect size")
                details.append(
                    dict(
                        key=key,
                        column=name,
                        sum=nominal[i],
                        divisor=panel.divisors[i],
                        gap=decimal(nominal[i], panel.divisors[i]),
                        single=minima[i],
                        joint=cost,
                        witness_sum=gap,
                        witness_gap=decimal(gap, panel.divisors[i]) if gap is not None else "",
                    )
                )
        out.append(base)


def load_proofs(path):
    if path.is_dir():
        return {q.stem: json.loads(q.read_bytes()) for q in path.glob("*.json")}
    return json.loads(path.read_bytes())


def replay(path, proofs, out):
    a = source(path)
    out.mkdir(parents=True)
    table, cases, delays, checked = [], [], [], {}
    for panel in panels(a):
        records(panel, proofs, table, cases, delays, checked)
    need(len(table) == 75 and len(checked) == 225 and set(checked) == set(proofs), "Result roster")
    write(out / "comparison.csv", table)
    write(out / "columns.csv", cases)
    write(out / "uniform.csv", delays)
    save(
        out / "counts.json",
        dict(
            panels=25,
            settings=len(table),
            checks=len(checked),
            leaves=sum(checked.values()),
            supported=sum(r["all_joint"] is not None for r in table),
        ),
    )
    print("Verified", len(checked), "proofs and", len(table), "settings")


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("inputs", type=Path)
    ap.add_argument("proofs", type=Path)
    ap.add_argument("out", type=Path, nargs="?")
    ap.add_argument("--discover", action="store_true")
    args = ap.parse_args()
    if args.discover and args.out is None:
        discover(args.inputs, args.proofs)
    elif not args.discover and args.out is not None:
        replay(args.inputs, load_proofs(args.proofs), args.out)
    else:
        ap.error("Specify output for replay only")
