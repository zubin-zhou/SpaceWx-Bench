"""D2 post-score stratification with primary public losses and finer tree sums."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from locked import HERE, PLAN, locked, must, save, verify, write
from uncertainty import bands, weights

TREE = "9dfc9f4f57157881a0aa37895b0c1e124350232d5bf6ffc204ab969483b32f1f"
TARGETS = ("entry", "occupancy")
MODELS = ("tree", "linear", "attention")
STATES = ("quiet", "entry", "occupied_no_entry")
CODES = ("both_gap", "old_gap", "new_gap", "complete")
GROUPS = {"all":[0,1,2,3], "any_gap":[0,1,2], **{s:[k] for k,s in enumerate(CODES)}}
PERIODS = {
    "1975-2025":slice(51), "1975-1996":slice(22), "1997-2025":slice(22,51),
    "1997-2009":slice(22,35), "2010-2022":slice(35,48), "2023-2025":slice(48,51),
    "2026-prefix":slice(51,52),
}


def materials(root, path):
    with np.load(locked(root, "panel/losses.npz"), allow_pickle=False) as x:
        def totals(name):
            return x[name][:,:4]+x[name][:,4:8]
        n, events = totals("subset_n"), totals("subset_events")
        loss = totals("subset_sq")[:,:,:3,6:8,2:]
        np.testing.assert_array_equal(n.sum(1), x["n"].sum(1))
        np.testing.assert_array_equal(events.sum(1), x["events"].sum(1))
        np.testing.assert_allclose(loss.sum(1), x["squares"][:,:,:3,6:8,2:].sum(1),
                                   atol=1e-8, rtol=0)
    c = np.load(verify(path, TREE), allow_pickle=False)
    must(c.shape == (52,14,4,2,3,5) and np.isfinite(c).all() and
         np.all(c[...,1:] >= 0) and np.all(c[...,1:] <= c[...,:1]), "Cell bounds")
    table = c.sum((1,3))
    np.testing.assert_array_equal(n, table[...,0].sum(2))
    np.testing.assert_array_equal(events[:,:,0], table[:,:,1,0])
    np.testing.assert_array_equal(events[:,:,1], table[:,:,1:,0].sum(2))
    np.testing.assert_allclose(loss[:,:,0], table[...,1:].sum(2).reshape(52,4,2,2), rtol=0, atol=1e-8)
    with np.load(locked(root, "diagnostics/diagnostics.npz"), allow_pickle=False) as data:
        b = c.sum(2)
        e, u = b[:,:,:,1,0], b[:,:,:,2,0]
        np.testing.assert_array_equal(np.stack([b[...,0].sum(-1), e, e+u, u], axis=-1),
                                      data["samples"][:,:,0,1])
        np.testing.assert_allclose((b[...,1:3]-b[...,3:]).sum(3),
                                   data["sums"][:,:,0,1,:,0][:,:,:,[0,3]], rtol=0, atol=1e-8)
        donor = data["loss"][:,:,:,0,2:]
        dem = data["D"][:,:,2:]
        hidden = data["hidden"]
        np.testing.assert_array_equal(hidden[:,:,0,0], c[22:,...,0].sum((2,3,4)))
        np.testing.assert_allclose(dem, c[22:,...,1:3].sum((2,3,4)), atol=1e-8, rtol=0)
        np.testing.assert_allclose(donor[:,:,0], c[22:,...,3:].sum((2,3,4)), atol=1e-8, rtol=0)
    return n, events, loss, c, (donor, dem, hidden)


def report(n, events, loss):
    periods = {**PERIODS, **{str(i+1975):slice(i,i+1) for i in range(51)}}
    for period, selection in periods.items():
        reference = slice(51) if selection.start != 51 else slice(51,52)
        net = loss[reference].sum((0,1))
        den = int(n[reference].sum())
        total = net[:,0]-net[:,1]
        for label, gr in GROUPS.items():
            size = int(n[selection][:,gr].sum())
            positive = events[selection][:,gr].sum((0,1))
            risk = loss[selection][:,gr].sum((0,1))
            for a, m in enumerate(MODELS):
                for j, task in enumerate(TARGETS):
                    u, v = risk[a,:,j]
                    yield dict(period=period, learner=m, sample=label, event=task, n=size,
                               positives=int(positive[j]), prevalence=float(positive[j]/size) if size else "",
                               loss_D=float(u/size) if size else "", loss_W=float(v/size) if size else "",
                               diff_1000=float((u-v)*1000/size) if size else "",
                               sum_D_minus_W=float(u-v), contribution_1000=float((u-v)*1000/den),
                               net_share=float((u-v)/total[a,j]) if abs(total[a,j]) > 1e-12 else "")


def contributions(c):
    for group, sel in PERIODS.items():
        den = c[sel,...,0].sum()
        for key, code in GROUPS.items():
            data = c[sel].sum((0,1))[code].sum(0)
            for recent in (0,1):
                for j, label in enumerate(STATES):
                    size, d0, d1, w0, w1 = data[recent,j]
                    for name, u, v in zip(TARGETS, (d0,d1), (w0,w1), strict=True):
                        yield dict(period=group, sample=key, recent_D=recent, outcome=label, event=name,
                                   n=int(size), point_1000=float(1000*(u-v)/size) if size else "",
                                   contribution_1000=float(1000*(u-v)/den))


def resamples(n, loss, c):
    annual = (loss[:51,:,:,0]-loss[:51,:,:,1])*1000
    vals = [("all", [0,1,2,3]), ("complete",[3]), ("any_gap",[0,1,2])]

    def annual_changes(w):
        columns = {}
        for label, code in vals:
            den = w@n[:51,code].sum(1)
            numer = w@annual[:,code].sum(1).reshape(51,6)
            must(np.min(den) > 0, "No common annual support")
            columns[label] = numer/den[:,None]
        columns["gap_minus_complete"] = columns["any_gap"]-columns["complete"]
        return np.hstack(list(columns.values()))

    ids = [f"{key}_{m}_{j}" for key in ("all","complete","any_gap","gap_minus_complete")
           for m in MODELS for j in TARGETS]
    obs = annual_changes(np.ones((1,51)))[0]
    boot = annual_changes(weights([51], 141324))
    output = list(bands("annual", ids, obs, boot, 1, unit="year"))
    leave = annual_changes(1-np.eye(51))
    deleted = [dict(contrast=name, omitted=y+1975, estimate=float(leave[y,k]))
               for k,name in enumerate(ids) for y in range(51)]

    # Short end blocks remain distinct, and each year's first three days have no targets.
    day = c[:51].sum((3,4))
    for width in (28,56):
        v = day.reshape(51, -1, width//28, 4, 5).sum(2)
        rows = v.reshape(-1,4,5)
        rng = weights([v.shape[1]]*51, 141463)
        def events(w):
            series = {}
            for s, code in vals[1:]:
                data = w@rows[:,code].sum(1)
                gap = 1000*(data[:,1:3]-data[:,3:])/data[:,0:1]
                series[s] = np.column_stack([gap, gap[:,1]-gap[:,0]])
            series["gap_minus_complete"] = series["any_gap"]-series["complete"]
            return np.hstack(list(series.values()))
        keys = [f"{key}_tree_{task}" for key in ("complete","any_gap","gap_minus_complete")
                for task in (*TARGETS,"difference")]
        output.extend(bands("calendar", keys, events(np.ones((1,len(rows))))[0], events(rng), width))
    return output, deleted


def decompose(name, task, learner, counts, effects):
    # Rows are two distributions, columns are strata. Effects are unnormalized sums x 1000.
    ok = np.min(counts) > 0
    identity = dict(change=name, event=task, learner=learner, cells=counts.shape[1],
                    supported=int(ok), first_n=int(counts[0].sum()), second_n=int(counts[1].sum()))
    if not ok:
        return dict(identity, first="", second="", change_1000="", mix_first="", mix_second="",
                    composition="", within="", at_first_mix="", at_second_mix="")
    levels = effects/counts
    mixture = counts/counts.sum(1,keepdims=True)
    cross = mixture@levels.T
    mix = cross[1]-cross[0]
    within = cross[:,1]-cross[:,0]
    delta = cross[1,1]-cross[0,0]
    np.testing.assert_allclose(mix+within[::-1], delta, atol=1e-10, rtol=0)
    return dict(identity, first=float(cross[0,0]), second=float(cross[1,1]), change_1000=float(delta),
                mix_first=float(mix[0]), mix_second=float(mix[1]), composition=float(mix.mean()),
                within=float(within.mean()), at_first_mix=float(within[0]), at_second_mix=float(within[1]))


def mix(n, loss, c):
    dates = (slice(22), slice(22,51))
    for category, labels in (("era_binary",["complete","any_gap"]),("era_four",CODES)):
        counts = np.array([[n[s][:,GROUPS[g]].sum() for g in labels] for s in dates])
        for k, name in enumerate(MODELS):
            for j, tag in enumerate(TARGETS):
                a = (loss[:,:,k,0,j]-loss[:,:,k,1,j])*1000
                numer = np.array([[a[s][:,GROUPS[g]].sum() for g in labels] for s in dates])
                yield decompose(category,tag,name,counts,numer)
    x = c[:51].sum((0,1,3))
    for j, tag in enumerate(TARGETS):
        pairs = np.stack([x[3], x[:3].sum(0)])
        yield decompose("gap_by_event", tag, "tree", pairs[:,:,0],
                        (pairs[:,:,1+j]-pairs[:,:,3+j])*1000)


def common_support(n, loss, c):
    def balance(info, counts, risk):
        a = counts.reshape(-1,2)
        b = risk.reshape(-1,2)
        ok = (a > 0).all(1)
        totals = a.sum(0)
        used, sums = a[ok].sum(0), b[ok].sum(0)
        pooled = sums/used
        weights = a[ok].sum(1)
        standardized = weights@(b[ok]/a[ok])/weights.sum()
        return dict(info, cells=len(a), common=int(ok.sum()), n_complete=int(totals[0]),
                    n_gap=int(totals[1]), used_complete=int(used[0]), used_gap=int(used[1]),
                    raw=float(pooled[1]-pooled[0]), complete=float(standardized[0]),
                    gap=float(standardized[1]), adjusted=float(standardized[1]-standardized[0]))

    for label in ("1975-2025","1975-1996","1997-2025"):
        sel = PERIODS[label]
        a = np.stack([n[sel,3],n[sel,:3].sum(1)],axis=1)
        for j,task in enumerate(TARGETS):
            for k,m in enumerate(MODELS):
                y = (loss[sel,:,k,0,j]-loss[sel,:,k,1,j])*1000
                y = np.stack([y[:,3],y[:,:3].sum(1)],axis=1)
                yield balance(dict(period=label,learner=m,event=task,match="year"), a,y)
            data = c[sel].sum(1)
            by = np.stack([data[:,3], data[:,:3].sum(1)], axis=-2)
            for match, val in [("year_outcome",by.sum(1)), ("year_outcome_recent",by)]:
                info = dict(period=label,learner="tree",event=task,match=match)
                yield balance(info, val[...,0], (val[...,1+j]-val[...,3+j])*1000)


def masks(donor, dem, hidden):
    periods = {"1997-2009":slice(0,13), "2010-2022":slice(13,26), "2023-2025":slice(26,29),
               "1997-2025":slice(29), "2026-prefix":slice(29,30)}
    for label, sel in periods.items():
        counts = hidden[sel].sum((0,1))
        n = int(counts[0,0])
        must(np.all(counts[:,0]==n) and counts[0,2] == 0, "Mask support")
        gap = (dem[sel].sum((0,1))[None,:]-donor[sel].sum((0,1)))*1000/n
        for j, task in enumerate(TARGETS):
            actual = gap[0,j]
            for key, start, stop in [("observed",0,1),("average",1,23)] + [
                    (str(i+1974),i,i+1) for i in range(1,23)]:
                values = gap[start:stop,j]
                yield dict(period=label,event=task,donor=key,n=n,
                           cases_changed=float(counts[start:stop,3].mean()),
                           original=float(actual), diff_1000=float(values.mean()),
                           change=float(values.mean()-actual), flipped=int((values*actual<0).sum()),
                           donors=len(values), low=float(values.min()), high=float(values.max()))


def run(root, tree, out):
    n, events, loss, c, experiments = materials(root, tree)
    out.mkdir(exist_ok=False, parents=True)
    intervals, removed = resamples(n, loss, c)
    counts = {}
    for filename, rows in [("risks", report(n,events,loss)), ("case_mix", contributions(c)),
                           ("intervals",intervals), ("deleted",removed), ("mix",mix(n,loss,c)),
                           ("matched",common_support(n,loss,c)), ("masks",masks(*experiments))]:
        counts[filename] = write(out/(filename+".csv"), rows)
    save(out/"storm.json", dict(plan=PLAN, tree=TREE, years=51, targets=int(n[:51].sum()),
                                prefix=int(n[-1].sum()), tables=counts))
    print("D2", counts)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--refresh-data", type=Path, default=HERE.parent/"refresh/data")
    p.add_argument("--tree", type=Path, default=HERE/"data/tree.npy")
    a = p.parse_args()
    run(a.refresh_data, a.tree, a.out)
