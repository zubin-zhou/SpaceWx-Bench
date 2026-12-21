"""Clock-specific temporary delay, eventual catch-up and permanent loss."""

from datetime import timedelta

import numpy as np
from feeds import CLOCKS, SCALE, inventory, ledger, table
from outages import runs, stamp
from panels import measures


def best(pay):
    # pay[length,end]. Combine separated intervals using a prefix maximum.
    k, n = pay.shape[0] - 1, pay.shape[1]
    pref = np.maximum.accumulate(np.maximum.accumulate(pay, axis=0), axis=1)
    best = int(pref[-1, -1])
    result = None
    for length in range(1, k):
        a = pay[length, length + 1 :] + pref[k - length, : n - length - 1]
        i = int(a.argmax())
        if a[i] > best:
            best = int(a[i])
            result = (i, length)
    if result is None:
        a = pay
        right = []
    else:
        i, length = result
        right = list(range(i + 2, i + length + 2))
        a = pay[: k - length + 1, : i + 1]
    length, i = map(int, np.unravel_index(a.argmax(), a.shape))
    mask = list(range(i - length + 1, i + 1)) + right
    assert len(mask) <= k and runs(mask) <= 2
    return best, mask


def calculate(groups, archive, clock, mode):
    keys = sorted(set((s, r) for group in groups for row in group for r, s, _ in row["options"]))
    index = {r: i for i, (t, r) in enumerate(keys)}
    n = len(keys)
    k = n * 5 // 100
    release = [stamp(t) for t, r in keys]
    times = {}
    for items in archive[clock].values():
        for slot, printed, evidence, _, name in items:
            if name in index:
                t = max(slot, printed, "" if clock == "header" else evidence)
                assert times.setdefault(name, t) == t
    weights, den = measures("Kp", list(map(len, groups)), (1, 1))
    pay = np.zeros((2, k + 1, n), dtype=np.int64)
    singleton = np.zeros_like(pay)
    events = []
    nom = 0
    end = np.array([(s + timedelta(hours=12)).timestamp() for s in release])
    for h, group in enumerate(groups):
        for row in group:
            y = row["truth"]
            u = stamp(row["issue"]).timestamp()
            ids = [index[r] for r, _, p in row["options"]]
            if not ids:
                continue
            first = ids[0]
            assert ids == list(range(first, first - len(ids), -1))
            values = [
                weights[h] * round(SCALE * ((row["matched"] - y) ** 2 - (p - y) ** 2))
                for r, s, p in row["options"]
            ] + [0]
            nom += values[0]
            # For a run ending at e, the use is lost until the next nominal slot.
            # Uniform shifts apply to the known eligibility timestamp instead.
            start = int(np.searchsorted(end, u, side="right")) if mode == "restore" else first
            delayed = []
            for i in ids:
                t = stamp(times[keys[i][1]]).timestamp()
                assert t <= u
                delayed.append(mode in ("restore", "lost") or t + int(mode) * 3600 > u)
            events.append((ids, delayed, values, u))
            for j, i in enumerate(ids):
                if not delayed[j]:
                    break
                diff = values[j] - values[j + 1]
                # An interaction is active when [i,first] fits inside the run.
                # For each end e, add at minimum length, then prefix-sum lengths.
                lo = max(first, start)
                hi = min(n, i + k)
                if lo >= hi:
                    continue
                es = np.arange(lo, hi)
                pay[h, es - i + 1, es] += diff
                if j == 0 and start <= first:
                    singleton[h, es - i + 1, es] += diff
    pay = pay.cumsum(axis=1)
    a = singleton.cumsum(axis=1).sum(axis=0)
    for j in range(2, k + 1):
        pay[:, j, : j - 1] = -(10**18)
        a[j, : j - 1] = -(10**18)
    v, m = best(pay.sum(axis=0))
    parts = sum(best(p)[0] for p in pay)
    linear, s = best(a)

    def replay(mask):
        gone = set(mask)
        recovery = {}
        for i in reversed(mask):
            recovery[i] = recovery.get(i + 1, end[i])
        gain = 0
        changed = 0
        for ids, delay, val, u in events:
            q = 0
            for i, d in zip(ids, delay):
                if i not in gone or not d or (mode == "restore" and recovery[i] <= u):
                    break
                q += 1
            gain += val[q]
            changed += q > 0
        return gain, changed

    actual, changed = replay(m)
    upper, _ = replay(s)
    assert actual == nom - v and nom - parts <= actual <= upper
    return dict(
        versions=n,
        cap=k,
        used=len(m),
        changed=changed,
        nominal=nom / den,
        separate=(nom - parts) / den,
        shared=actual / den,
        additive=(nom - linear) / den,
        replay=upper / den,
        indices=" ".join(map(str, m)),
    )


def run(data, source, out, curves):
    book = ledger(data, source)
    archive = inventory(data / "experiments/kp")
    rows_out = []
    for yr in ("2025", "2026"):
        for clock in CLOCKS:
            groups = [book[yr, clock, h] for h in (24, 48)]
            for mode in ("6", "12", "24", "36", "restore", "lost"):
                item = calculate(groups, archive, clock, mode)
                if mode == "lost":
                    (ref,) = [
                        r
                        for r in curves
                        if [
                            r[k]
                            for k in (
                                "task",
                                "period",
                                "sample",
                                "clock",
                                "policy",
                                "segments",
                                "rate",
                                "adjacency",
                            )
                        ]
                        == ["Kp", yr, "scheduled", clock, "chain", "2", "5", "eligible"]
                    ]
                    for v in ["shared", "separate", "additive"]:
                        assert abs(float(ref[v]) - item[v]) < 1e-7
                rows_out.append(dict(period=yr, clock=clock, mode=mode, **item))
    table(out / "delays.csv", rows_out)
