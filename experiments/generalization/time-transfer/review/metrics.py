"""Evaluate all single-hour restoration choices in each verification window."""
import numpy as np

from audit_files import LIMITS, METHODS, RULES, TOL, check, matrix, weights

# R-S, R-M, S-M. Negative favors the first entry.
I = [0,0,1]
J = [1,2,2]


def winner(lo, hi):
    """An entry must beat both alternatives at every completion."""
    r = (hi[...,0] < -TOL) & (hi[...,1] < -TOL)
    s = (lo[...,0] > TOL) & (hi[...,2] < -TOL)
    m = (lo[...,1] > TOL) & (lo[...,2] > TOL)
    check(np.all(r.astype(int) + s + m <= 1), "Contradictory certificate")
    return r.astype(int)+2*s+3*m


def compare_to_truth(selected, actual):
    valid = (selected > 0).all(axis=-1) & (actual > 0).all()
    return valid & (selected != actual).any(axis=-1), ~valid


def conditional(gaps, group, ix, live):
    """Renormalize naive complete-case comparisons after each possible reveal."""
    _, which = np.unique(group,return_inverse=True)
    labels = which[ix]
    count = np.zeros(len(gaps), dtype=np.int64)
    total = np.zeros_like(gaps)
    extra = np.zeros_like(gaps[ix])
    new_group = np.zeros(ix.shape, bool)
    for k in range(int(which.max())+1):
        in_group = which == k
        excluded = live & (labels == k)
        n = in_group.sum() - excluded.sum(axis=1)
        original = gaps[in_group].sum(axis=0)
        left = original - np.einsum("ij,ijkl->ikl", excluded, gaps[ix])
        left[n == 0] = 0.
        mean = left / np.maximum(n[:,None,None], 1)
        count += n > 0
        total += mean
        i,j = np.nonzero(excluded)
        extra[i,j] = (gaps[ix[i,j]]-mean[i]) / (n[i]+1)[:,None,None]
        new_group[i,j] = n[i] == 0
    base = total/np.maximum(count[:,None,None],1)
    after = (total[:,None]+extra) / np.maximum((count[:,None]+new_group)[:,:,None,None], 1)
    return base, after


def selections(plan, active, informative):
    n = active.sum(axis=1)
    check(np.array_equal(plan[:,1], n), "Window size")
    ix = np.arange(active.shape[1])[None,:]
    supported = ((plan[:,2,None] >> ix) & 1).astype(bool)
    check(np.array_equal(supported, np.where(informative.any(axis=1,keepdims=True), informative, active)),
          "Changed informative set")
    rules = {rule: plan[:,j+3,None] == ix for j,rule in enumerate(RULES)}
    check(all(x.sum() == len(plan) and not (x & ~active).any() for x in rules.values()), "Invalid pick")
    rules.update(uniform=active, informative=supported)
    return rules


def possible_ranges(p, y, group, metric):
    """True gaps, centered contributions and radii of each hidden term."""
    x, z = p[:,:,I], p[:,:,J]
    if metric == "mse":
        gap = (x-z)*(x+z-2*y[:,None,None])
        mid = (x-z)*(x+z-sum(LIMITS))
        radius = (LIMITS[1]-LIMITS[0])*np.abs(x-z)
    else:
        gap = np.abs(x-y[:,None,None])-np.abs(z-y[:,None,None])
        mid = np.zeros_like(gap)
        radius = np.abs(x-z)
    mass = weights(group)[:,None,None]
    check(np.all(np.abs(gap-mid) <= radius + 1.e-8), "Revealed label outside range")
    return gap, (gap*mass).sum(axis=0), mass*(mid-gap), mass*radius


def metrics(t, g, p, y, days, plan, metric):
    check(np.array_equal(plan[:,0],t), "Incorrect UTC key")
    ix, active = matrix(t, days)
    gaps, revealed, move, amp = possible_ranges(p,y,g,metric)
    informed = active & (amp.sum(axis=(1,2))[ix] > 0)
    selectors = selections(plan,active,informed)
    best = winner(revealed,revealed)
    before, after = conditional(gaps,g,ix,active)
    wrong, unscored = compare_to_truth(winner(before,before),best)
    wrong_after, unscored_after = compare_to_truth(winner(after,after),best)
    now = revealed + np.einsum("ij,ijkl->ikl",active,move[ix])
    radius = np.einsum("ij,ijkl->ikl",active,amp[ix])
    cert = winner(now-radius,now+radius)
    update = now[:,None]-move[ix]
    remaining = np.maximum(0.,radius[:,None]-amp[ix])
    new = winner(update-remaining,update+remaining)
    check(not ((cert != 0) & (cert != best)).any(), "False initial certificate")
    check(not ((new[active] != 0) & (new[active] != best)).any(), "False certificate after a review")
    check(not (((new != cert[:,None]) & (cert[:,None] > 0))[active]).any(), "Lost a certificate")
    check((np.abs(revealed-update[active]) <= remaining[active]+1.e-7).all(), "Actual gap excluded")
    resolved = (cert > 0).all(axis=1)
    gain = (new > 0).all(axis=2) & ~resolved[:,None] & active
    initial = 2.*radius.sum(axis=(1,2))
    saved = 2.*amp.sum(axis=(1,2))[ix]
    best_gain = np.where(active,saved,0.).max(axis=1)
    check(np.allclose(np.where(selectors["width"],saved,0.).sum(axis=1),best_gain,
                      rtol=2.e-12, atol=1.e-12), "Width optimum")
    check((best_gain <= initial+1.e-8).all(), "More saved than initially uncertain")
    totals = dict(windows=len(t), concealed=int(active.sum()), any_information=int(informed.any(axis=1).sum()),
                  known_strict=int((best > 0).all())*len(t),
                  constant_before=int((cert[:,0]>0).sum()), last_before=int((cert[:,1]>0).sum()),
                  both_before=int(resolved.sum()), can_gain=int(gain.any(axis=1).sum()),
                  naive_wrong=int(wrong.sum()), naive_unscored=int(unscored.sum()), width_before=float(initial.sum()))
    results = []
    for method in METHODS:
        selected = selectors[method]
        divisor = selected.sum(1)
        def total(v):
            return float((np.where(selected,v,0.).sum(axis=1)/divisor).sum())
        results.append(dict(method=method, **totals, gained=total(gain), removed=total(saved),
                            constant_after=total(new[...,0]>0), last_after=total(new[...,1]>0),
                            naive_wrong_after=total(wrong_after), naive_unscored_after=total(unscored_after)))
    return results, (gaps, revealed, before, ix, active, selectors)
