"""Independently recompute all point losses, paired intervals and allocations."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reference import (
    np,
    need,
    read,
    compare,
    active,
    use,
    evidence,
    DATES,
    YEARS,
    KNOWN,
    FOCAL,
    LAGS,
)


def count(x):
    return int(x.sum())


def avg(x):
    return np.mean(x) if len(x) else np.nan


def verify(d, **expected):
    for field, value in expected.items():
        compare(
            d[field], value, (field, d.get("era"), d.get("lead"), d.get("method"), d.get("study"))
        )


def basic(row, region, reported, truth):
    mask = region & KNOWN(reported) & KNOWN(truth)
    diff = reported[mask] - truth[mask]
    verify(row, n=len(diff), mae=avg(abs(diff)), bias=avg(diff), rmse=np.sqrt(avg(np.square(diff))))


def check_points(a, ys, lookup):
    y = ys["dsd"]
    common = KNOWN(ys["early"]) & KNOWN(ys["last"]) & KNOWN(y)
    sizes = Counter()
    for row in read(a.scores / "verification.csv"):
        m = active(row["era"])
        v = m & common
        verify(
            row,
            scheduled=count(m),
            observed=count(m & KNOWN(y)),
            complete=count(v),
            followup=count(m & ys["full"]),
            early=count(m & KNOWN(ys["early"])),
            last=count(m & KNOWN(ys["last"])),
            different_early=count(v & (ys["early"] != y)),
            different_last=count(v & (ys["last"] != y)),
            revisions=count(v & (ys["early"] != ys["last"])),
        )
        sizes["verification"] += 1
    for path, kind in (
        (a.scores, "scores"),
        (a.scores, "labels"),
        (a.info, "scores"),
        (a.info, "delays"),
    ):
        for row in read(path / (kind + ".csv")):
            m = active(row["era"])
            frame = lookup[int(row["lead"])]
            if kind == "delays":
                lag = row["lag"]
                need(int(lag) in LAGS, "Delay")
                est = frame["lag_" + lag]
                verify(
                    row,
                    scheduled=count(m),
                    newer=count(m & frame["lagmore_" + lag]),
                    changed=count(m & (frame["original"] != est)),
                    same_day=count(m & (frame["lagdate_" + lag] == frame["decision"])),
                )
                basic(row, m, est, y)
            else:
                k = row["method"]
                if path == a.info:
                    verify(row, scheduled=count(m), present=count(m & KNOWN(frame[k])))
                    basic(row, m, frame[k], y)
                else:
                    dates = m & use(k)
                    raw = frame.get("raw_" + k, frame[k])
                    avail = KNOWN(raw)
                    verify(
                        row,
                        scheduled=count(dates),
                        observed=count(dates & KNOWN(y)),
                        direct=count(dates & avail),
                        fallback=count(dates & ~avail),
                    )
                    if kind == "labels":
                        basic(row, dates & common, frame[k], ys[row["truth"]])
                    else:
                        basic(row, dates, frame[k] if row["view"] == "full" else raw, y)
            sizes["extra_" + kind if path == a.info else kind] += 1
    for row in read(a.scores / "pairing.csv"):
        frame = lookup[int(row["lead"])]
        x, z = row["first"], row["second"]
        m = active(row["era"]) & use(x) & use(z)
        e, f = frame["raw_" + x], frame["raw_" + z]
        joint = m & KNOWN(e) & KNOWN(f)
        verified = joint & KNOWN(y)
        du = e[verified] - y[verified]
        dv = f[verified] - y[verified]
        verify(
            row,
            scheduled=count(m),
            sent_first=count(m & KNOWN(e)),
            sent_second=count(m & KNOWN(f)),
            both=count(joint),
            agree=count(joint & (e == f)),
            differ=count(joint & (e != f)),
            paired=count(verified),
            mae_first=avg(abs(du)),
            mae_second=avg(abs(dv)),
            rmse_first=np.sqrt(avg(du**2)),
            rmse_second=np.sqrt(avg(dv**2)),
        )
        sizes["pairing"] += 1
    for row in read(a.scores / "slots.csv"):
        t = lookup[int(row["lead"])]
        m = active(row["era"])
        select = t["position"] == int(row["position"])
        verify(
            row,
            scheduled=count(m),
            eligible=count(m & t["day" + row["position"]]),
            selected=count(m & select),
            measured=count(m & select & KNOWN(y)),
        )
        basic(row, m & select, t["raw_daily"], y)
        sizes["slots"] += 1
    for row in read(a.scores / "changes.csv"):
        a0, a1 = [lookup[int(row[k])] for k in ("prior", "lead")]
        k = row["method"]
        m = active(row["era"]) & use(k)
        x, z = [t["raw_" + k] for t in (a0, a1)]
        p = KNOWN(x)
        q = KNOWN(z)
        both = m & p & q
        v = "combined" if k == "blend" else k
        changed = p != q
        if v in ("combined", "evening_combined"):
            changed = a0["source_" + v] != a1["source_" + v]
        verify(
            row,
            scheduled=count(m),
            earlier=count(m & p),
            later=count(m & q),
            introduced=count(m & ~p & q),
            lost=count(m & p & ~q),
            source_change=count(m & changed),
            both=count(both),
            document_change_both=count(both & (a0["id_" + v] != a1["id_" + v])),
            issue_change_both=count(both & (changed | (a0["time_" + v] != a1["time_" + v]))),
            origin_change_both=count(both & (changed | (a0["origin_" + v] != a1["origin_" + v]))),
            value_change_both=count(both & (x != z)),
            change=count(m & (a0[k] != a1[k])),
        )
        sizes["changes"] += 1
    for row in read(a.scores / "screen.csv"):
        t = lookup[int(row["lead"])]
        k, v = row["check"], row["reference"]
        m = active(row["era"]) & use(k)
        a1, a0 = KNOWN(t["raw_" + k]), KNOWN(t["raw_" + v])
        verify(
            row,
            scheduled=count(m),
            introduced=count(m & a1 & ~a0),
            lost=count(m & ~a1 & a0),
            change=count(m & (t[k] != t[v])),
        )
        sizes["screen"] += 1
    for row in read(a.scores / "paths.csv"):
        e = lookup[int(row["prior"])]
        l1 = lookup[int(row["lead"])]
        m = (
            active(row["era"])
            & (e["source_combined"] == row["start"])
            & (l1["source_combined"] == row["end"])
        )
        keep = m & KNOWN(y)
        verify(
            row,
            scheduled=count(m),
            paired=count(keep),
            changed=count(m & (e["combined"] != l1["combined"])),
            loss_sum=abs(l1["combined"][keep] - y[keep]).sum()
            - abs(e["combined"][keep] - y[keep]).sum(),
        )
        sizes["paths"] += 1
    for row in read(a.info / "relative.csv"):
        h = active(row["era"]) & KNOWN(y)
        deltas = []
        for key in ("prior", "lead"):
            obs = lookup[int(row[key])]
            first, second = (obs[row[k]][h] for k in ("method", "baseline"))
            deltas.append(np.mean(abs(first - y[h])) - np.mean(abs(second - y[h])))
        verify(
            row, paired=count(h), earlier=deltas[0], later=deltas[1], delta=deltas[1] - deltas[0]
        )
        sizes["relative"] += 1
    return sizes


def mechanism(y, e, later, tag, sample, extra):
    f0 = e["raw_" + tag]
    f1 = later["raw_" + tag]
    seen = "current" if extra else "persistence"
    step = "date_current" if extra else "obs_step"
    z0 = e[seen]
    z1 = later[seen]
    s0 = e[step]
    s1 = later[step]
    good = KNOWN(f0) & KNOWN(f1) & (later["origin_" + tag] != e["origin_" + tag])
    if extra:
        good &= YEARS >= 2023
    elif "raw_persistence" in e:
        good &= KNOWN(e["raw_persistence"]) & KNOWN(later["raw_persistence"])
    if sample == "new_date":
        good &= s0 != s1
    if sample == "different":
        good &= f0 != f1
    if sample == "unchanged":
        good &= f0 == f1
    levels = f0 + (z1 - z0)
    increments = f1 - (z1 - z0)
    scaled = z1 + (s1 / s0) * (f0 - z0)
    loss = lambda x: abs(x - y)
    terms = {
        k: loss(v)
        for k, v in dict(
            old=f0,
            new=f1,
            old_obs=z0,
            new_obs=z1,
            level=levels,
            increment=increments,
            scaled=scaled,
        ).items()
    }
    total = terms["new"] - terms["old"]
    contrast = terms["level"] - terms["increment"]
    terms.update(by_level=(total + contrast) / 2, by_increment=(total - contrast) / 2)
    return good, terms, f1 != f0, s0 != s1


def check_identity(row, link, y, extra):
    x, z = link[int(row["prior"])], link[int(row["lead"])]
    good, t, changed, new_day = mechanism(y, x, z, row["method"], row["sample"], extra)
    dates = active(row["era"]) & good
    v = dates & KNOWN(y)
    new = t["new"][v]
    d = new - t["old"][v]
    need(np.all(d == t["by_level"][v] + t["by_increment"][v]), "Attribution")
    verify(
        row,
        eligible=count(dates),
        paired=count(v),
        change=count(v & changed),
        new_date=count(v & new_day),
        mae_change=avg(d),
        **{("" if k.startswith("by") else "mae_") + k: avg(value[v]) for k, value in t.items()},
    )


def losses(row, lookup, y, extra):
    method, pair = row["first"], row["second"]
    name, group = row["study"], row["sample"]
    later = lookup[int(row["lead"])]
    older = lookup[int(row["prior"])] if row["prior"] else later
    base = (YEARS >= 2023) if extra else use(method) & use(pair)
    if name.endswith("_matched"):
        valid, t, _, _ = mechanism(y, older, later, name[:-8], group, extra)
        return (valid, t[method], None) if pair == "allocation" else (valid, t[method], t[pair])
    p = later[method]
    q = older[pair]
    if extra:
        if name == "copy":
            base &= KNOWN(later["own_observation"]) & KNOWN(later["direct_report"])
        if name == "delay":
            changed = later["lagmore_" + pair[4:]]
            if group == "advanced":
                base &= changed
            elif group == "unchanged_date":
                base &= ~changed
        if name == "relative":
            t0 = abs(older[method] - y) - abs(older[pair] - y)
            t1 = abs(later[method] - y) - abs(later[pair] - y)
            return base, t1 - t0, None
        if name == "time":
            return base, abs(p - y), abs(q - y)
        base &= KNOWN(p) & KNOWN(q)
    else:
        if name == "products":
            base &= KNOWN(later["raw_" + method]) & KNOWN(later["raw_" + pair])
        if name == "inputs" and group in ("issued", "absent"):
            base &= KNOWN(later["raw_daily"]) == (group == "issued")
        if name == "rule" and group == "issued":
            base &= KNOWN(later["raw_" + method])
        if name == "at_later":
            q = later[pair]
        if name == "service":
            match = later["source_combined"] == older["source_combined"]
            origin = later["origin_combined"] == older["origin_combined"]
            same = later["id_combined"] == older["id_combined"]
            base &= {
                "source": ~match,
                "origin": match & ~origin,
                "copy": match & origin & ~same,
                "retained": match & origin & same,
                "fallback": later["source_combined"] == "obs",
            }[group]
        if group in ("different", "unchanged"):
            changed = p != (older[method] if name == "at_later" else q)
            base &= changed if group == "different" else ~changed
    return base, abs(p - y), abs(q - y)


@lru_cache(None)
def bootstrap(era, width):
    member = active(era)
    index = YEARS[member]
    lengths = []
    picks = []
    for yr in sorted(set(index)):
        n = count(index == yr)
        lengths.extend([width] * (n // width) + ([n % width] if n % width else []))
        rng = np.random.Generator(np.random.PCG64([121401 if width == 28 else 121402, int(yr)]))
        k = (n + width - 1) // width
        choices = rng.choice(k, size=(10000, k), replace=True)
        picks.extend([(choices == j).sum(axis=1) for j in range(k)])
    membership = np.repeat(np.eye(len(lengths)), lengths, axis=1)
    return membership, np.array(picks, dtype=float).T


def resampled(era, pairs):
    for width in (28, 56):
        if width == 56 and era != FOCAL:
            need(
                all(
                    all(not r[k + "56"] for k in ("blocks", "occupied", "valid", "low", "high"))
                    for r, _ in pairs
                ),
                "Extra interval",
            )
            continue
        matrix, picks = bootstrap(era, width)
        for start in range(0, len(pairs), 64):
            batch = pairs[start : start + 64]
            v = np.stack([vec for _, vec in batch]).T
            denominator = matrix @ KNOWN(v).astype(float)
            numerator = matrix @ np.nan_to_num(v)
            multiplier = picks @ denominator
            simulated = picks @ numerator
            for i, (r, _) in enumerate(batch):
                m = multiplier[:, i] > 0
                occupied = denominator[:, i] > 0
                interval = (None, None)
                col = numerator[occupied, i] / denominator[occupied, i]
                if len(col) > 1 and max(col) - min(col) > 1e-12:
                    interval = np.percentile(
                        simulated[m, i] / multiplier[m, i], (2.5, 97.5), method="linear"
                    )
                keys = ("blocks", "occupied", "valid", "low", "high")
                values = (len(matrix), count(occupied), count(m), *interval)
                verify(r, **{k + str(width): v for k, v in zip(keys, values, strict=True)})


def omissions(row, values):
    idx = active(FOCAL)
    m = KNOWN(values)
    year = YEARS[idx]
    days = DATES[idx]
    reduced = [avg(values[m & (year != j)]) for j in (2023, 2024, 2025)]
    reduced = [x for x in reduced if np.isfinite(x)]
    verify(
        row, omit_year_min=min(reduced, default=np.nan), omit_year_max=max(reduced, default=np.nan)
    )
    if count(m) < 2:
        need(not row["drop_date"] and not row["drop_estimate"], "Degenerate deletion")
    else:
        loss = abs(values - np.nanmean(values))
        index = next(i for i in np.flatnonzero(loss >= np.nanmax(loss) - 1e-12))
        need(row["drop_date"] == days[index], "Most influential target")
        verify(row, drop_estimate=avg(values[m & (days != days[index])]))


def check_pairs(folder, lookup, y, extra):
    seen = set()
    batches = defaultdict(list)
    for row in read(folder / "contrasts.csv"):
        identity = tuple(
            row[k] for k in ("era", "study", "lead", "prior", "sample", "first", "second")
        )
        need(identity not in seen, identity)
        seen.add(identity)
        era = row["era"]
        scope = active(era)
        member, x, z = losses(row, lookup, y, extra)
        effect = x if z is None else x - z
        use = member & scope & KNOWN(effect)
        try:
            v = effect[use]
            verify(
                row,
                eligible=count(member & scope),
                paired=len(v),
                lower=count(v < 0),
                higher=count(v > 0),
                same=count(v == 0),
                delta=avg(v),
                mae_first=avg(x[use]) if z is not None else None,
                mae_second=avg(z[use]) if z is not None else None,
            )
            d = np.where(member[scope], effect[scope], np.nan)
            if era == FOCAL:
                omissions(row, d)
            batches[era].append((row, d))
        except ValueError as error:
            raise ValueError(identity) from error
    for label, batch in batches.items():
        resampled(label, batch)
    return len(seen), sum(len(batch) for key, batch in batches.items() if key == FOCAL)


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def run(a):
    observed, lookup = evidence(a)
    y = observed["dsd"]
    counts = check_points(a, observed, lookup)
    for i, folder in enumerate((a.scores, a.info)):
        record = json.loads((folder / ("information.json" if i else "scores.json")).read_bytes())
        for key, receipt in record["tables"].items():
            table = folder / (key + ".csv")
            need(
                digest(table) == receipt["sha256"]
                and sum(1 for _ in read(table)) == receipt["rows"],
                key,
            )
        for row in read(folder / "allocation.csv"):
            check_identity(row, lookup, y, i)
            counts["allocation"] += 1
        total, plus = check_pairs(folder, lookup, y, i)
        counts["paired"] += total
        counts["paired56"] += plus
        need(total == (1385 if i else 13416), ("Contrast count", total))
    report = dict(
        main=digest(a.scores / "scores.json"),
        extra=digest(a.info / "information.json"),
        verified=dict(counts),
    )
    with a.out.open("x", encoding="ascii", newline="\n") as f:
        json.dump(report, f, sort_keys=True, indent=2)
        f.write("\n")
    print(report)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("grid", "fit", "scores", "info", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    run(p.parse_args())
