"""Effect-size thresholds, uncertain verification fields, and two contiguous outages."""

from pathlib import Path

import numpy as np
from archive import HERE, SCALE, Archive, N, decimal, digest, dsd, need, save, write
from controls import SECOND
from frontier import Cover, Episode, problem, verify
from menus import actions, reports, sealed
from panels import RADIO, offers, radio_events
from verifiers import readings


def envelope(source, truth):
    labels, _ = readings(source, truth)
    paths = sealed(source, actions(reports(source)))
    ranges = {}
    for (t, h), f in paths.items():
        vals = []
        for _, lead, a, b in RADIO:
            if h == lead:
                vals.append(
                    [abs(f[a] - z * SCALE) - abs(f[b] - z * SCALE) for z in labels[t].values()]
                )
            else:
                vals.append([0])
        ranges[str(t), h] = vals
    return ranges


def variants(source, menus):
    need(digest(HERE / "sensitivity.md") == SECOND, "Scope")
    truth = dsd(source)
    records = menus["radio"]
    ev = radio_events(records, truth, 3542)
    cols = tuple(range(10))
    original = problem(ev, cols)
    need(
        max(original.nominal) < 0
        and all(len(e.states) <= 2 and not any(e.states[max(e.states, key=len)][:10]) for e in ev),
        "Not a pure loss mask",
    )
    for target in (5, 10):
        floor = target * N * SCALE // 100
        yield (
            f"exceed_{target}",
            Cover(tuple(x + floor for x in original.rhs), original.groups, original.nominal),
            ev,
        )
    limits = envelope(source, truth)
    for name, extreme in (("every_field", min), ("relaxed_fields", max)):
        derived = []
        for e, (_, _, choices) in zip(ev, records, strict=True):
            row = [0] * 10
            for h, (day, f) in choices[()].items():
                for i, values in enumerate(limits[day, h]):
                    row[i] += extreme(values)
            states = {s: (0,) * 10 if s else tuple(row) for s in e.states}
            if len(e.states) == 1:
                need(not any(row), "Unmasked contribution")
            derived.append(Episode(e.name, states))
        p = problem(derived, cols)
        need(max(p.nominal) < 0, "Verifier direction")
        yield name, p, ev


def two_outages(events):
    """Exact search. A retained gap cannot exceed its column's best subarray."""
    a = np.array([e.states[()][:10] for e in events], dtype=np.int64)
    n = len(a)
    need(all(sum(abs(int(x)) for x in col) < 2**60 for col in a.T), "Overflow risk")
    p = np.vstack([np.zeros(10, np.int64), a.cumsum(0)])
    upper = (p - np.minimum.accumulate(p, axis=0)).max(0)
    # With two delayed intervals [i,j) and [k,t), what remains is a prefix,
    # an interior gap [j,k), and a suffix. A single interval failed previously.
    j, k = np.triu_indices(n - 1, 1)
    j += 1
    k += 1
    h = p[k, 0] - p[j, 0]
    order = np.argsort(h, kind="stable")
    j, k, h = j[order], k[order], h[order]
    best = None
    possible = examined = 0
    for i in range(n - 2):
        outside = p[i] + p[-1] - p[i + 3 :]
        for index in np.flatnonzero((outside + upper > 0).all(1)):
            t = i + 3 + int(index)
            outer = outside[index]
            possible += 1
            start = np.searchsorted(h, -outer[0], side="right")
            feasible = (j[start:] > i) & (k[start:] < t)
            left = j[start:][feasible]
            right = k[start:][feasible]
            examined += len(left)
            works = (p[right] - p[left] + outer > 0).all(1)
            if not works.any():
                continue
            duration = t - i + left[works] - right[works]
            take = duration.argmin()
            hit = (int(duration[take]), i, int(left[works][take]), int(right[works][take]), t)
            if best is None or hit < best:
                best = hit
    output = dict(outer_candidates=possible, interior_checks=examined, days=None)
    if best:
        length, i, j, k, t = best
        hit = list(range(i, j)) + list(range(k, t))
        count = sum(len(events[q].states) - 1 for q in hit)
        remaining = p[-1] - a[hit].sum(0)
        need(len(hit) == length and min(remaining) > 0, "Duration")
        output.update(
            days=length,
            files=count,
            intervals=[
                [events[left].name, events[right - 1].name] for left, right in [(i, j), (k, t)]
            ],
            totals=remaining.tolist(),
        )
    return output


def common_field_witness(source, proof):
    """Search DSD and every single recorded substitution in calendar order."""
    truth = dsd(source)
    labels, _ = readings(source, truth)
    views = actions(reports(source))
    frozen = sealed(source, views)
    delayed = set(proof["witness"])

    def vector(t, v):
        values = []
        for _, h, a, b in RADIO:
            prediction = frozen[t, h]
            values.append(
                0
                if views[t, h].current in delayed
                else abs(prediction[a] - v * SCALE) - abs(prediction[b] - v * SCALE)
            )
        return np.array(values, dtype=np.int64)

    base = sum(vector(t, r["dsd"]) for t, r in labels.items())
    result = []
    for t, r in labels.items():
        for field in ("report", "first", "last"):
            if field not in r or r[field] == r["dsd"]:
                continue
            totals = base + vector(t, r[field]) - vector(t, r["dsd"])
            if min(totals) > 0:
                result.append(
                    dict(
                        target=str(t),
                        field=field,
                        original=r["dsd"],
                        alternative=r[field],
                        sums=totals.tolist(),
                    )
                )
    need(min(base) <= 0 and result, "No sharp joint construction")
    return dict(
        files=len(delayed),
        default="dsd",
        default_sums=base.tolist(),
        single_substitutions=result,
        proof="relaxed_fields",
    )


def validate(source, menus, certs, out):
    table = []
    for name, p, ev in variants(source, menus):
        result = verify(p, certs[name])
        vals = result["strict_margins"]
        base = int(name.split("_")[1]) * N * SCALE // 100 if name.startswith("exceed") else 0
        table.append(
            dict(
                setting=name,
                minimum=result["minimum"],
                leaves=result["leaves"],
                smallest_witness_gap=decimal(min(vals) + base, N * SCALE) if vals else "",
            )
        )
    need(set(certs) == {r["setting"] for r in table}, "Extended proof set")
    write(out / "thresholds.csv", table)
    save(out / "shared_witness.json", common_field_witness(source, certs["relaxed_fields"]))
    result = two_outages(ev)
    save(out / "two_episodes.json", result)
    return result


if __name__ == "__main__":
    import sys

    from search import solve

    if len(sys.argv) != 3:
        raise SystemExit("python sensitivity.py inputs.zip new_proof_directory")
    a = Archive(sys.argv[1])
    scenes = offers(a)
    out = Path(sys.argv[2])
    out.mkdir(parents=True)
    print(two_outages(radio_events(scenes["radio"], dsd(a), 3542)), flush=True)
    for label, case, _ in variants(a, scenes):
        proof = solve(case)
        check = verify(case, proof)
        print(label, check["minimum"], check["leaves"], flush=True)
        save(out / (label + ".json"), proof)
