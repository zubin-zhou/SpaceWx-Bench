"""Audit Table 5B and the shared notices with the Python standard library.

Optionally use the benchmark checkout and the locally rebuilt private inputs
to replay Appendix D false alerts and the fixed scenarios in Appendix E.4.
"""
from pathlib import Path
import argparse
import csv
import sys

HERE = Path(__file__).resolve().parent


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check(test, label):
    if not test:
        raise ValueError(label)


def by_onset(path, model=None):
    rows = [r for r in read(HERE / path) if model is None or r["model"] == model]
    data = {r["onset"]: r for r in rows}
    check(len(data) == len(rows) == 104, "Duplicate or missing event")
    return data


def table():
    peak = by_onset("coverage/episodes.csv")
    models = [by_onset("storms.csv", m) for m in ("bulletin", "history")]
    check(all(r.keys() == peak.keys() for r in models), "Event calendar mismatch")
    groups = {"3-9 h": [], "12+ h": [], "5 <= Kp < 6": [], "6 <= Kp < 7": [], "7 <= Kp": []}
    changes = []
    for t, event in peak.items():
        a, b = [r[t] for r in models]
        check(a["length_bins"] == b["length_bins"], "Event length")
        k = int(event["peak_thirds"])
        check(k >= 15, "Peak below threshold")
        groups["3-9 h" if int(a["length_bins"]) <= 3 else "12+ h"].append(t)
        groups["5 <= Kp < 6" if k < 18 else "6 <= Kp < 7" if k < 21 else "7 <= Kp"].append(t)
        u, v = int(a["notice_h"]), int(b["notice_h"])
        if u and v:
            changes.append(v-u)
            if u != v:
                print("Shared event with changed notice", t, u, v)
    check(sorted(changes) == [-21, -3] + [0]*24, "First notice")
    print("Group / storms / Bulletin and History intervals / Bulletin and History coverage")
    result = []
    for label, times in groups.items():
        totals = [sum(int(r[t]["timely_bins"]) for t in times) for r in models]
        hits = [sum(int(r[t]["notice_h"]) >= 12 for t in times) for r in models]
        result.append((len(times), *totals, *hits))
        print(label, result[-1])
    check(result == [(88,33,42,20,30), (16,30,21,9,8), (73,21,30,15,22),
                     (21,10,12,6,9), (10,32,21,8,7)], "Table 5B")


def replays(args):
    import numpy as np
    sys.path.insert(0, str(args.repo.resolve() / "analysis/warnings"))
    import matched as m
    from wx_metrics import detect, day_boot
    z, _, _, _, panels, _ = m.load(path=args.archive, study=args.study)
    models = ["Bulletin", "History"]
    v = panels[0]
    cuts = [m.recount.calibrate(m.score_options(v,z[name],z["fallback"])[:,0].reshape(2,-1),
                                v.ties,np.flatnonzero(v.y == 0)) for name in models]
    truth = {r["target_utc"]: int(r["gfz"]) for r in m.read("KP","verify")}
    file_lists = read(HERE / "joint_files.csv")
    checks = {}
    burden = np.zeros(2, int)
    bootstrap = np.zeros(3000)
    for p, (_, bank) in zip(panels[1:], list(m.bridge.bank())[1:]):
        y = np.array([truth[t] for t in p.t])
        flags = np.stack([m.decisions(p,m.score_options(p,z[s],z["fallback"]),cut)
                          for s,cut in zip(models,cuts)])
        issue, slots = [bank[x].astype("U16").astype("datetime64[m]").astype(int)
                        for x in ["issue","slots"]]
        def score(a):
            return [detect(p.t,y,b.reshape(2,-1)) for b in a]
        starts = []
        for out in score(flags[:,:,0]):
            q = out.false > 0
            starts.append(q & ~np.r_[False, q[:-1]])
        burden += np.sum(starts, axis=1)
        change = starts[1].astype(int) - starts[0].astype(int)
        bootstrap += day_boot(p.t,3000,20261219+int(p.year))(change[:,None])[:,0]
        for count in ("2", "4"):
            remove = [list(p.files).index(r["file"]) for r in file_lists
                      if r["runs"] == count and r["year"] == p.year]
            eligible = (p.ids >= 0) & ~np.isin(p.ids,remove)
            valid = eligible.any(1)
            col = np.where(valid,eligible.argmax(1),p.ids.shape[1])
            live = flags[:,np.arange(len(issue)),col]
            original = score(live)
            for hours in (3,12):
                off = np.logical_or.reduce([(issue >= slots[i]) & (issue < slots[i]+60*hours)
                                            for i in remove])
                f = live.copy()
                f[1,off & valid] = f[0,off & valid]
                dual = off & ~valid
                f[:,dual] = False
                both = dual.reshape(2,-1).all(0)
                joint = score(f)
                for a,b in zip(original,joint):
                    check(np.array_equal(a.hours,b.hours) and np.array_equal(a.false,b.false),
                          "Changed notice or false hours")
                new = np.array([dual.sum(),both.sum(),(both & (y == 1)).sum(),
                                *[e.hit.sum() for e in joint],*[e.false.sum() for e in joint]])
                checks[count,hours] = checks.get((count,hours),0) + new
    ci = np.quantile(bootstrap,[.025,.975])
    print("False runs and interval for change",burden,ci)
    check(list(burden) == [189,178] and list(ci) == [-47,25], "False runs")
    expected = {("2",3):[82,37,4,28,29,1032,981], ("2",12):[332,148,16,28,29,1032,981],
                ("4",3):[55,20,4,28,26,1053,1014], ("4",12):[228,80,15,28,26,1053,1014]}
    print("Run cap and hours / no output calls, targets, storm bins / hits / false hours")
    for key, row in checks.items():
        print(key,row)
        check(list(row) == expected[key], "Fixed interruption scenario")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path, help="Path to the benchmark checkout")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--study",type=Path,help="Study folder from the proxy trial")
    group.add_argument("--archive",type=Path,help="Local sealed probability archive, if available")
    args = p.parse_args()
    if bool(args.repo) != bool(args.study or args.archive):
        p.error("For service replay supply --repo and either --study or --archive")
    table()
    if args.repo:
        replays(args)


