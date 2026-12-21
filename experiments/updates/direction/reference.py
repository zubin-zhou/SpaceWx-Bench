"""Independent, post-hoc audit of fixed directional decisions on the SpaceWx-Bench replay.

Run from an existing numerical replay. Inputs are checked and never modified.
The test calendar is public. No new measurements, tuning or training on DSD outcomes.
"""
import argparse
import csv
from datetime import date, timedelta
from hashlib import sha256
import io
from pathlib import Path
from zipfile import ZipFile

import numpy as np

INPUTS = {
    "joint/inputs.zip": "dc1584058b0de9c8348a4919071e4834327824bc9e4a19c741a57a42b31191e7",
    "study/expanded.csv": "1eec8dba1ff82281cb9741dd96bb3f6b720a83e0cc3f1d4fb3653530cb8bcea7",
    "study/expanded_gaps.csv": "3261fe7aa63321f3af2a1497d34b06850dba2066680596e98d7bdd46b06b6714",
    "study/calibration/decisions.csv": "1648456b665256fbdd7f1c0e4f54a0530310db552c41ae4c4d68315312fd39cc",
}
H = (21, 45, 69)
DAY = timedelta(days=1)
N = 1004
TEST = [date(2024, 1, 1) + i * DAY for i in range(N)]
SCALE = 10**10


def require(test, text):
    if not test:
        raise ValueError(text)


def rows(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf8"))))


def write(out, name, records):
    with (out / name).open("x", newline="", encoding="utf8") as fp:
        w = csv.DictWriter(fp, fieldnames=list(records[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(records)


def documents(z):
    info = {q["doc"]: q for q in rows(z.read("documents.csv"))
            if q["kind"] == "RSGA" and q["status"] == "ready"}
    obs, forecasts = {}, {}
    for r in rows(z.read("report.csv")):
        if r["doc"] not in info or r["status"] != "ready":
            continue
        m = info[r["doc"]]
        t = date.fromisoformat(r["date"])
        released = max(m["issued_utc"][:17] + "59Z", m["archive_utc"])
        require(m["origin"] == r["date"] and t not in obs, "Report identity")
        require(str(t) + "T20:00:00Z" < released == m["eligible_utc"] == r["release"]
                <= "2026-12-13T15:09:54Z", "Release clock")
        obs[t] = (released, int(r["flux"]), r["doc"])
    for r in rows(z.read("values.csv")):
        if r["doc"] not in info or int(r["flux"] or 0) <= 0:
            continue
        key = (r["doc"], date.fromisoformat(r["date"]))
        require(key not in forecasts, "Duplicate")
        forecasts[key] = int(r["flux"])
    return obs, forecasts


def forecast(h, obs, forecasts, log):
    """Generate all decisions without using the DSD truth table."""
    k = (h + 3) // 24
    def view(t):
        d = t - k * DAY
        clock = str(d) + "T23:00:00Z"
        def known(day):
            return day in obs and obs[day][0] <= clock
        if known(d) and (obs[d][2], t) in forecasts:
            x = obs[d][1]
            f = forecasts[obs[d][2], t]
            lag = d - k * DAY
            trend = x - obs[lag][1] if known(lag) else 0
            state = int(np.sign((f-x) * trend))
            return clock, x, f, state, 1, trend
        x = next((obs[d-j*DAY][1] for j in range(1, 8) if known(d-j*DAY)), 100)
        return clock, x, x, 0, 0, 0

    events = sorted((v[0], t) for t, v in obs.items() if date(2023, 1, 1) <= t <= TEST[-1])
    scores = {g: np.zeros(5, dtype=np.int64) for g in (0, -1, 1)}
    counts = dict.fromkeys(scores, 0)
    cursor, records, initial = 0, [], None
    for t in TEST:
        clock, x, f, state, pair, trend = view(t)
        while cursor < len(events) and events[cursor][0] < clock:
            stamp, old = events[cursor]
            cursor += 1
            before, xo, fo, group, had, _ = view(old)
            require(before < str(old) + "T20:00:00Z" < stamp < clock, "Late feedback")
            if had:
                error4 = np.abs(4*(xo-obs[old][1]) + np.arange(5)*(fo-xo))
                for g in {0, group}:  # 0 is the global pool
                    scores[g] += error4
                    counts[g] += 1
        require(min(counts.values()) > 0, "Empty group in this historical replay")
        now = {g: min((2, 1, 3, 0, 4), key=a.__getitem__) for g, a in scores.items()}
        if initial is None:
            initial = now.copy()
            print(h, "first cutoff", clock, "quarter weights by state", initial)
        c = x + now[0]*(f-x)/4
        d = x + now[state]*(f-x)/4
        frozen = x + initial[state]*(f-x)/4
        fixed = f if state == 1 else x if state == -1 else (x+f)/2
        # The log is used only to check the independently generated decisions.
        r = log[str(t), h]
        require(clock == r["decision"] and r["release"] <= clock, "Decision")
        expected = [x, f, state, pair, 2*x+trend, counts[0], counts[state],
                    now[0], now[state], 4*c, 4*d]
        keys = "x f state pair trend2 C_n D_n C_quarters D_quarters C_value4 D_value4"
        require(expected == [int(r[q]) for q in keys.split()], "Decision mismatch")
        records.append((x, (x+f)/2, c, d, fixed, frozen, state, pair))
    return dict(zip("x half C D fixed frozen state pair".split(), np.array(records).T))


def resample(matrix, keys, old):
    """Common year-stratified block multiplicities. The family sizes are nested."""
    result = []
    for clock in ("target", "decision"):
        for width in (28, 56):
            def group(t, h):
                if clock == "decision":
                    t = t - (h+3)//24 * DAY
                return (t.year, (t.timetuple().tm_yday-1)//width)
            ids = {h: [group(t, h) for t in TEST] for h in H}
            labels = sorted(set().union(*ids.values()))
            B = np.zeros((len(labels), len(keys)), np.int64)
            totals = np.zeros_like(B)
            for col, key in enumerate(keys):
                block = [labels.index(i) for i in ids[int(key[:2])]]
                np.add.at(B[:, col], block, 1)
                np.add.at(totals[:, col], block, matrix[:, col])
            rng = np.random.default_rng(151201)
            sizes = [sum(y == u for y, _ in labels) for u in sorted({i[0] for i in labels})]
            draws = np.hstack([rng.multinomial(b, np.repeat(1/b, b), 10000) for b in sizes])
            require(np.abs(totals).max().item()*len(labels) < 2**63, "Overflow")
            reps = (draws @ totals) / (draws @ B) / SCALE
            mean = matrix.sum(axis=0) / N / SCALE
            sd = reps.std(axis=0, ddof=1)
            varies = sd > 1e-12
            z = np.divide(np.abs(reps-mean), sd, out=np.zeros_like(reps), where=varies)
            for size in (81, 90, 93):
                crit = np.quantile(z[:, :size].max(axis=1), .95)
                for i, key in enumerate(keys[:size]):
                    lo, hi = mean[i]-crit*sd[i], mean[i]+crit*sd[i]
                    metrics = dict(estimate=mean[i], sd=sd[i], critical=crit,
                                   low=lo if varies[i] else "", high=hi if varies[i] else "")
                    if size == 81:
                        ref = old[clock, width, key]
                        for field, v in metrics.items():
                            require((v == "" and ref[field] == "") or
                                    (v != "" and abs(v-float(ref[field])) < 1e-8), key)
                    result.append(dict(family=size, clock=clock, width=width, contrast=key,
                                       **{k: "" if v == "" else f"{v:.9f}" for k,v in metrics.items()}))
    return result


def main(root, out):
    for name, digest in INPUTS.items():
        require(sha256((root/name).read_bytes()).hexdigest() == digest, name)
    log = {(row["target"], int(row["lead"])): row for row in
           rows((root/"study/calibration/decisions.csv").read_bytes())}
    with ZipFile(root/"joint/inputs.zip") as z:
        obs, forecasts = documents(z)
        pred = {h: forecast(h, obs, forecasts, log) for h in H}
        # All rules evaluated on the same fixed panel, outcomes joined only now.
        y = {date.fromisoformat(q["date"]): int(q["flux"]) for q in rows(z.read("daily.csv"))
             if q["primary"] == "1" and q["eligible_utc"] <= "2026-12-13T15:09:54Z"}
        truth = np.array([y[t] for t in TEST])
    panel = rows((root/"study/expanded_gaps.csv").read_bytes())
    require([a["target"] for a in panel] == list(map(str, TEST)), "Target keys")
    gaps = {k: np.array([int(a[k]) for a in panel], np.int64) for k in panel[0] if k != "target"}
    require(len(gaps) == 81, "Original contrasts")
    summary, by_state, extra = [], [], {}
    for h in H:
        p = pred[h]
        require(p["pair"].sum() == 983, "Coverage")
        loss = {k: np.abs(v-truth) for k, v in p.items() if k not in ("pair", "state")}
        for name in ("x", "half", "C"):
            require(np.array_equal(gaps[f"{h}_D-{name}"], (loss["D"]-loss[name])*SCALE), name)
        for name in ("D", "C", "half"):
            gaps[f"{h}_fixed-{name}"] = ((loss["fixed"]-loss[name])*SCALE).astype(np.int64)
        extra[f"{h}_frozen-D"] = ((loss["frozen"]-loss["D"])*SCALE).astype(np.int64)
        for year in ("all", 2024, 2025, 2026):
            mask = np.array([year == "all" or t.year == year for t in TEST])
            summary.append(dict(lead=h, period=year, n=mask.sum(), pairs=int(p["pair"][mask].sum()),
                                fixed_matches_D=int((p["fixed"][mask] == p["D"][mask]).sum()),
                                **{k: f"{v[mask].mean():.9f}" for k, v in loss.items()}))
        for state in (1,-1,0):
            mask = p["state"] == state
            by_state.append(dict(lead=h, state=state, n=mask.sum(),
                                 different=int((p["fixed"][mask] != p["D"][mask]).sum()),
                                 total_error_gap=(loss["fixed"]-loss["D"])[mask].sum(),
                                 contribution=(loss["fixed"]-loss["D"])[mask].sum()/N))
    gaps.update(extra)
    require(len(gaps) == 93, "Expanded contrasts")
    old = {(q["clock"], int(q["width"]), q["contrast"]): q
           for q in rows((root/"study/expanded.csv").read_bytes())}
    intervals = resample(np.column_stack(list(gaps.values())), list(gaps), old)
    out.mkdir(parents=True)
    write(out, "mae.csv", summary)
    write(out, "decomposition.csv", by_state)
    write(out, "bands.csv", intervals)
    print("Checked", len(log), "decisions and", len(old), "original interval records")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path, help="Numerical replay folder containing joint and study")
    parser.add_argument("output", type=Path, help="New destination")
    args = parser.parse_args()
    main(args.replay, args.output)
