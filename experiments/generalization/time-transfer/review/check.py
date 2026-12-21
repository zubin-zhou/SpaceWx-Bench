"""Independent endpoint and schedule verification, with no imports of the selector or scorer."""
from itertools import combinations
import math
import numpy as np

from audit_files import (DESIGN, LENGTHS, LIMITS, LOSSES, METHODS, PANELS, RULES, TOL,
                         check, cli, data, load_choices, read, save, sha, stamp)
from check_inputs import rebuild
from check_scores import differences, linear_margins
from data import hour


def compare(row, **values):
    for k, v in values.items():
        if isinstance(v,(float,np.floating)):
            check(math.isclose(float(row[k]),v,rel_tol=1.e-12,abs_tol=1.e-8), f"Field {k}: {row[k]} vs {v}")
        else:
            check(row[k] == ("" if v is None else str(v)), "Field " + k)


def masses(g):
    w = np.empty(len(g),float)
    for q in set(g):
        w[g == q] = 1./np.count_nonzero(g == q)
    return w/w.sum()


def support(t,g,p,days,plan):
    """Enumerate the exact one-step candidate list in calendar order."""
    n = len(t)
    end = np.searchsorted(t,t+days*24)
    sizes = end-np.arange(n)
    start = np.cumsum(sizes)-sizes
    windows = np.repeat(np.arange(n),sizes)
    position = np.arange(len(windows))-start[windows]
    ids = windows+position
    check((t[ids]<t[windows]+days*24).all() and np.array_equal(t, plan[:,0])
          and np.array_equal(sizes, plan[:,1]), "Window clock")
    w = masses(g)
    delta = [np.abs(p[:,:,i]-p[:,:,j]) for i,j in combinations(range(3),2)]
    spread = sum(delta)
    # Pairwise square differences sum to 9 times population variance for k=3.
    value = {"width":w*spread.sum(1), "unweighted":spread.sum(1),
             "constant":w*spread[:,0], "last":w*spread[:,1],
             "variance":w*sum(x**2 for x in delta).sum(1)/9.}
    probabilities = {}
    for i,name in enumerate(RULES):
        scores = value[name][ids]
        top = np.maximum.reduceat(scores,start)[windows]
        candidates = np.where(top-scores <= 1.e-12*top,position,days+1)
        selection = np.minimum.reduceat(candidates,start)
        check(np.array_equal(selection,plan[:,i+3]), "Selection changed for "+name)
        probabilities[name] = (position == selection[windows]).astype(float)
    eligible = value["width"][ids] > 0
    n_options = np.add.reduceat(eligible.astype(int),start)
    good = eligible | (n_options[windows] == 0)
    bits = np.add.reduceat(good.astype(np.int64) << position,start)
    check(np.array_equal(bits,plan[:,2]), "Informative selection set")
    probabilities["uniform"] = 1./sizes[windows]
    probabilities["informative"] = good/np.maximum(1,np.add.reduceat(good.astype(int),start)[windows])
    check(all(np.allclose(np.add.reduceat(v,start),1.,rtol=0,atol=1.e-12) for v in probabilities.values()),
          "Candidate probabilities")
    return start, windows, ids, probabilities


def pairwise(loss):
    return loss[...,None] - loss[...,None,:]


def high_loss(p,y,metric):
    """Worst gap against every rival. Use direct loss at both endpoints."""
    if metric == "mse":
        actual = (p-y[:,None,None])**2
        adverse = np.maximum(pairwise((p-LIMITS[0])**2),pairwise((p-LIMITS[1])**2))
    else:
        actual = np.abs(p-y[:,None,None])
        adverse = np.abs(pairwise(p))
    return actual, adverse


def rank(upper):
    """Label -1 means unresolved or a possible tie."""
    definite = (upper < -TOL).sum(axis=-1) == 2
    return np.where(definite.any(axis=-1), definite.argmax(axis=-1), -1)


def errors(values, truth):
    order = rank(pairwise(values))
    skip = (order<0).any(axis=-1) | (truth<0).any()
    return (~skip) & (order != truth).any(axis=-1), skip


def observed_only(values, g, starts, windows, ids):
    # Form per-model sums directly on the survivors. Each group present after
    # the reveal gets its usual equal share even if it previously disappeared.
    labels, codes = np.unique(g,return_inverse=True)
    groups = np.eye(len(labels))[codes]
    totals = groups[:,:,None,None] * values[:,None,:,:]
    n = groups.sum(0)[None,:]-np.add.reduceat(groups[ids],starts,axis=0)
    s = totals.sum(0)[None,:,:,:]-np.add.reduceat(totals[ids],starts,axis=0)
    s[n==0] = 0.
    avg = s/np.maximum(n,1)[:,:,None,None]
    den = (n>0).sum(axis=1)
    combined = avg.sum(axis=1)
    naive = combined/np.maximum(den,1)[:,None,None]
    key = windows,codes[ids]
    new = (s[key]+values[ids])/(n[key]+1)[:,None,None]
    count = den[windows] + (n[key] == 0)
    reviewed = (combined[windows]-avg[key]+new)/count[:,None,None]
    return naive, reviewed


def enumerate_results(t,g,p,y,metric,selection):
    starts, windows, ids, prob = selection
    w = masses(g)
    loss, adverse = high_loss(p,y,metric)
    actual = pairwise(loss)
    weights = w[:,None,None,None]
    gap = (weights*actual).sum(axis=0)
    best = rank(gap)
    change = weights*(adverse-actual)
    check((change >= -1.e-8).all(), "Unbounded true gap")
    upper = gap+np.add.reduceat(change[ids],starts,axis=0)
    after = upper[windows]-change[ids]
    initial = rank(upper)
    final = rank(after)
    check(np.all((final==best)|(final<0)) and np.all((initial==best)|(initial<0)), "Untrue winner")
    both = (initial>=0).all(axis=1)
    gained = (~both[windows]) & (final>=0).all(axis=1)
    by_hour = change.sum(axis=(1,2,3))
    width = np.add.reduceat(by_hour[ids],starts)
    # Directly substitute endpoint labels throughout every 97th window.
    probes = 0
    for i in range(0,len(t),97):
        hidden = ids[windows==i]
        for j,k in combinations(range(3),2):
            a,b = p[:,:,j],p[:,:,k]
            for sign in (-1.,1.):
                edge = np.where(sign*(a-b)>0,LIMITS[0],LIMITS[1]) if metric == "mse" else (b if sign > 0 else a)
                z = np.tile(y[:,None],(1,2))
                z[hidden] = edge[hidden]
                power = 2 if metric == "mse" else 1
                direct = np.sum(w[:,None]*sign*(np.abs(a-z)**power-np.abs(b-z)**power),axis=0)
                ref = upper[i,:,j,k] if sign>0 else upper[i,:,k,j]
                check(np.max(np.abs(direct-ref)) < 1.e-7, "Substituted endpoints")
                probes += 2
    before, restored = observed_only(loss,g,starts,windows,ids)
    wrong, na = errors(before,best)
    wrong_review, na_review = errors(restored,best)
    counts = dict(windows=len(t), concealed=len(ids), any_information=int((width>0).sum()),
                  known_strict=int((best>=0).all())*len(t), constant_before=int((initial[:,0]>=0).sum()),
                  last_before=int((initial[:,1]>=0).sum()), both_before=int(both.sum()),
                  can_gain=int(np.maximum.reduceat(gained,starts).sum()),
                  naive_wrong=int(wrong.sum()),naive_unscored=int(na.sum()),width_before=float(width.sum()))
    results = {}
    for name,reveal in prob.items():
        measure = lambda x: float(reveal @ np.asarray(x,float))
        results[name] = dict(**counts,gained=measure(gained),removed=measure(by_hour[ids]),
            constant_after=measure(final[:,0]>=0), last_after=measure(final[:,1]>=0),
            naive_wrong_after=measure(wrong_review),naive_unscored_after=measure(na_review))
    return results, probes, gap, pairwise(before)


def mistake_check(rows, panel, days, t,g,p,y, selection, gap, naive):
    _, windows, ids, probability = selection
    w = masses(g)
    solved, wrong = 0,0
    for pair, i, j in (("control",0,1),("models",1,2)):
        actual = gap[:,i,j]
        if min(abs(actual)) <= TOL:
            continue
        bad = np.flatnonzero((np.sign(naive[:,:,i,j])!=np.sign(actual)).any(axis=1)
                             & (np.abs(naive[:,:,i,j])>TOL).all(axis=1))
        for start in bad:
            targets = ids[windows==start]
            label = lambda v: "".join("A" if x<0 else "B" for x in v)
            old = label(naive[start,:,i,j])
            excluded, joint = [], []
            for h in targets:
                hidden = y.copy()
                hidden[targets] = np.nan
                hidden[h] = y[h]
                span, offset, slopes = differences(hidden,p[:,:,i],p[:,:,j],w,LIMITS)
                independent = all((lo < -TOL if letter == "A" else hi > TOL)
                                  for (lo,hi),letter in zip(span,old))
                checked = linear_margins(offset,slopes)
                check(checked[label(actual)] > TOL, "Known pair ruled out")
                excluded.append(checked[old] <= TOL)
                joint.append(independent and excluded[-1])
                solved += len(checked)
            for name in METHODS:
                row = rows.pop((panel,pair,days,stamp(t[start]),name))
                probs = probability[name][windows==start]
                compare(row, candidates=len(targets), possible=int(any(excluded)),true_pair=label(actual),
                        wrong_pair=old,removed=float(probs@excluded),joint_only=float(probs@joint))
            wrong += 1
    return wrong,solved


def natural_check(row, g,p,y):
    w = masses(g)
    ids = np.flatnonzero(~np.isfinite(y))
    a = np.zeros(len(ids))
    for j,k in combinations(range(3),2):
        a += 2.*w[ids]*np.abs(p[ids,:,j]-p[ids,:,k]).sum(axis=1)
    ranked = sorted(a,reverse=True)
    share = lambda n:math.fsum(ranked[:n])/math.fsum(a) if math.fsum(a) else None
    compare(row, scheduled=len(y), unknown=len(a), informative=int((a>0).sum()),
            mse_width=math.fsum(a)*875, mae_width=math.fsum(a), one_fraction=share(1),five_fraction=share(5))


def check_totals(a):
    rows = read(a.out/"by-phase.csv")
    totals = read(a.out/"summary.csv")
    check(len(totals)==420, "Summary size")
    keys = set()
    for line in totals:
        k = tuple(line[n] for n in ("phase_set","loss","panel","days","method"))
        check(k not in keys, "Duplicate summary")
        keys.add(k)
        group = [v for v in rows if (v["phase"]=="00")==(k[0]=="midnight") and v["loss"]==k[1]
                 and k[2] in ("all",v["panel"]) and k[3] in ("all",v["days"]) and v["method"]==k[4]]
        check(group,"Missing summary group")
        fields = list(group[0])[5:]
        counts = {field:math.fsum(float(v[field]) for v in group) for field in fields}
        width = counts["width_before"]
        compare(line, **counts,removed_fraction=counts["removed"]/width if width else None,
                pp_gained=counts["gained"]*100/counts["windows"])
    local = read(a.out/"mistakes-local.csv")
    grouped = read(a.out/"mistakes.csv")
    key = lambda r:tuple(r[k] for k in ("panel","contrast","days","method"))
    expected = {key(r) for r in local} | {("all","all","all",k) for k in METHODS}
    check(len(grouped) == len(expected) and {key(r) for r in grouped} == expected, "Mistake groups")
    for r in grouped:
        group = [v for v in local if v["method"] == r["method"] and (r["panel"]=="all" or key(r)==key(v))]
        total = lambda k:math.fsum(float(v[k]) for v in group)
        compare(r,wrong=len(group),candidates=total("candidates"),can_remove=total("possible"),
                removed=total("removed"),joint_only=total("joint_only"))


def main(a):
    receipt = data(a.out/"scoring.json")
    check(receipt["plan"] == DESIGN and receipt["choices"] == sha(a.out/"choice-seal.json"),
          "Scoring inputs changed")
    for key,h in receipt["files"].items():
        check(sha(a.out/key)==h, "Changed "+key)
    all_rows = read(a.out/"by-phase.csv")
    report = {(r["panel"],r["phase"],int(r["days"]),r["loss"],r["method"]):r for r in all_rows}
    natural = {(r["panel"],r["phase"]):r for r in read(a.out/"natural.csv")}
    mistakes = {(r["panel"],r["contrast"],int(r["days"]),r["first"],r["method"]):r
                for r in read(a.out/"mistakes-local.csv")}
    check(len(report)==len(all_rows)==2688 and len(natural)==100 and len(mistakes)==210,"Tables")
    plans = load_choices(a)
    import hashlib
    raw = b"".join(k.encode("ascii")+bytes([0])+plans[k].astype("<i8").tobytes()
                   for k in sorted(plans))
    identity = hashlib.sha256(raw).hexdigest()
    check(identity == data(a.out/"choice-seal.json")["integer_sha256"], "Choice digest")
    windows = candidates = probes = solved = wrong = 0
    for panel in PANELS:
        rows,y,_ = rebuild(a.cache/"transfer",a.panel,panel)
        t = np.array([hour(r["target_utc"]) for r in rows])
        group = np.array([r["group"] if panel!="pvo" else "one" for r in rows])
        predictions = np.array([[[float(r[k] or r[f]) for k in ("relaxed","strict","median")]
                                 for f in ("constant","last")] for r in rows])
        for ph in range(-1,24):
            h = f"{ph:02d}" if ph>=0 else "pooled"
            keep = t%24 == ph if ph>=0 else np.ones(len(t),bool)
            natural_check(natural.pop((panel,h)),group[keep],predictions[keep],y[keep])
            if ph < 0:
                continue
            use = keep & np.isfinite(y)
            u,g,p,v = t[use],group[use],predictions[use],y[use]
            for days in LENGTHS:
                sel = support(u,g,p,days,plans.pop(f"{panel}_{h}_{days}"))
                windows += len(u)
                candidates += len(sel[2])
                for loss in LOSSES:
                    out, n, known, naive = enumerate_results(u,g,p,v,loss,sel)
                    for method in METHODS:
                        compare(report.pop((panel,h,days,loss,method)), **out[method])
                    probes += n
                    if ph == 0 and loss == "mse":
                        bad, lp = mistake_check(mistakes,panel,days,u,g,p,v,sel,known,naive)
                        solved += lp
                        wrong += bad
        print("Independent checks",panel,flush=True)
    check(not any((report, natural, mistakes, plans)) and wrong == 30, "Unverified comparisons")
    check(windows == data(a.out/"choice-seal.json")["windows"], "Window coverage")
    check_totals(a)
    result = dict(status="passed", plan=DESIGN, midnight=3308, all_windows=windows,
                  candidate_reveals_per_loss=candidates, losses=list(LOSSES),
                  integer_sha256=identity, checked_phases=96, natural_schedules=100, wrong=wrong,
                  direct_endpoint_probes=probes, pair_margins=solved, outputs=receipt["files"])
    save(a.out/"verification.json", result)
    print("Passed", windows,"windows and",candidates,"candidate restores per loss.")


if __name__ == "__main__":
    main(cli(__doc__))
