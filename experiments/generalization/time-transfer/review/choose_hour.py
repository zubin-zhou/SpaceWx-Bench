"""Decide which verification to restore before using any hidden outcomes."""
import numpy as np

from audit_files import (DESIGN, PANELS, RULES, LENGTHS, cli, check, matrix, now,
                         choice_digest, observed, panel_inputs, save, sha, weights)
from review_priority import pair_spread


def selection(t, g, p, days):
    """Only clocks, groups and completed forecasts for the eligible targets."""
    w = weights(g)
    spread = np.ptp(p, axis=2)
    gain = pair_spread(p,w)
    check(np.allclose(gain,2.*w*spread.sum(axis=1), rtol=1.e-12,atol=0), "Range identity")
    scores = np.array([gain, w*spread[:,0], w*spread[:,1], spread.sum(axis=1),
                       w*np.var(p,axis=2).sum(axis=1)])
    scores[-1, gain == 0.] = 0.
    check(len(scores) == len(RULES) and np.isfinite(scores).all(), "Invalid priority")
    ids, active = matrix(t,days)
    values = np.where(active[None,:,:],scores[:,ids],-np.inf)
    peak = values.max(axis=2,keepdims=True)
    best = np.argmax(peak-values <= 1.e-12*peak, axis=2)
    informative = (gain[ids] > 0.) & active
    candidates = np.where(informative.any(axis=1,keepdims=True),informative,active)
    # The bit mask fixes the support of the informative uniform draw.
    bits = np.sum(candidates * (1 << np.arange(days,dtype=np.int64)),axis=1)
    return np.column_stack([t,active.sum(axis=1),bits,best.T]).astype("<i8")


def propose(t,g,p,present):
    check(present.dtype == np.bool_ and present.shape == t.shape, "Boolean flags required")
    plans = {}
    for phase in range(24):
        keep = (t%24 == phase) & present
        check(keep.any(), "Empty phase")
        for days in LENGTHS:
            plans[f"{phase:02}_{days}"] = selection(t[keep],g[keep],p[keep],days)
    return plans


def main(args):
    args.out.mkdir(exist_ok=False,parents=True)
    rows, totals = {}, {}
    for name in PANELS:
        t,g,p = panel_inputs(args,name)
        series = observed(args.cache,name)
        # Keep the original eligibility mask. No value enters a choice.
        times = frozenset(series)
        present = np.array([k in times for k in t])
        choices = propose(t,g,p,present)
        # Independently form the same input after poisoning every verification.
        corrupted = dict.fromkeys(series, np.inf)
        clean = np.isin(t, list(corrupted))
        second = propose(t,g,p,clean)
        check(all(np.array_equal(v,second[k]) for k,v in choices.items()), "Choice changed")
        del series, corrupted
        rows.update({name+"_"+k:v for k,v in choices.items()})
        totals[name] = dict(eligible=int(present.sum()), midnight=int(present[t%24==0].sum()))
    n = sum(len(a) for a in rows.values())
    check(sum(v["midnight"] for v in totals.values())*2 == 3308 and len(rows)==192, "Panel count")
    path = args.out/"choices-local.npz"
    with path.open("xb") as f:
        np.savez_compressed(f,**rows)
    save(args.out/"choice-seal.json", dict(plan=DESIGN, forecasts=sha(args.panel/"forecast-seal.json"),
         choices=sha(path), integer_sha256=choice_digest(rows), panels=totals,
         windows=n, midnight=3308, invariant_after_poison=n,
         columns=["first_target_hour","size","informative_support_bits",*RULES], created_utc=now()))
    print("Recorded choices and uniform supports for", n, "windows. No scores computed.")


if __name__ == "__main__":
    main(cli(__doc__))
