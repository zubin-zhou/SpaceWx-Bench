"""Ordered availability under simultaneous caps on lost versions and runs.

Set PYTHONPATH to ../linked or place this directory next to linked.
All loss coefficients are integers. Return all witnesses and check them.
"""
import sys
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
HERE = Path(__file__).resolve().parent
if not (HERE/'shared.py').is_file():
    sys.path.insert(0, str(HERE.parent/'linked'))
from shared import Problem, chain, combine, solve, need


def runs(lost, cuts=()):
    gone = set(lost)
    need(len(gone)==len(lost), 'duplicate loss')
    return sum(i-1 not in gone or i in cuts for i in gone)


def constrained(p, caps, limits=(1,2,3,4), cuts=(), max_bytes=500_000_000):
    """Map (cap, run limit) to (minimum, increasing lost indices).

    A cut before i starts a new run even when i-1 was lost. No zero padding
    across a calendar gap. A history dependency may still cross a cut.
    """
    need(caps and limits and all(type(k) is int and 0<=k<=p.n for k in caps)
         and all(type(b) is int and 0<=b for b in limits), 'caps')
    cuts=set(cuts)
    need(all(type(j) is int and 0<j<p.n for j in cuts), 'cuts')
    w=max(1,p.width)
    K=max(caps)
    B=min(K,max(limits))
    need(w<=16 and sum(map(abs,p.terms.values())) < 2**59, 'span or integer range')
    states=2**w
    half=states//2
    need(states*((K+1)*(B+1)*(p.n+64)+8*p.n)<=max_bytes, 'state size')
    floor=-(2**61)
    damage=np.zeros((p.n, states),dtype=np.int64)
    digits=np.arange(states)
    for term,c in p.terms.items():
        i=term[-1]
        mask=sum(1<<(i-j-1) for j in term[:-1])
        damage[i,(digits & mask)==mask]+=c
    # Upper bounds (not quotas): unused budgets are allowed from state 0.
    f=np.full((states,K+1,B+1),floor,dtype=np.int64)
    f[0]=0
    g=np.empty_like(f)
    trace=np.zeros((p.n,)+f.shape,dtype=bool)
    for i,d in enumerate(damage):
        np.maximum(f[:half],f[half:],out=g[::2])
        trace[i,::2]=f[half:]>f[:half]
        # The parent low bit determines whether this file starts a run.
        # Charge the run BEFORE collapsing the two possible high bits (w=1).
        loss=np.full((states,K,B+1),floor,dtype=np.int64)
        if i in cuts:
            loss[:,:,1:]=f[:,:K,:B]
        else:
            loss[::2,:,1:]=f[::2,:K,:B]
            loss[1::2]=f[1::2,:K]
        loss+=d[:,None,None]
        g[1::2,0]=floor
        np.maximum(loss[:half],loss[half:],out=g[1::2,1:])
        trace[i,1::2,1:]=loss[half:]>loss[:half]
        f,g=g,f
    results={}
    for k in caps:
        for b in limits:
            kk,bb=k,min(B,b)
            z=int(f[:,kk,bb].argmax())
            value=p.gain-int(f[z,kk,bb])
            gone=[]
            for i in range(p.n-1,-1,-1):
                parent=(z//2)+half*int(trace[i,z,kk,bb])
                if z%2:
                    gone.append(i)
                    kk-=1
                    bb-=int(i in cuts or parent%2==0)
                z=parent
            gone=tuple(reversed(gone))
            need(z==0 and kk>=0 and bb>=0 and len(gone)<=k and runs(gone,cuts)<=b
                 and value==p.value(gone), 'invalid witness')
            results[k,b]=value,gone
    return results


def stamp(text):
    value=datetime.fromisoformat(text.replace('Z','+00:00'))
    need(value.tzinfo is not None, 'time zone required')
    return value.astimezone(timezone.utc)


def audit(reports, uses, cap, max_runs, threshold=0):
    """Small public API. Each release is (ID, schedule, available_from).
    Each use is (unique key, decision, ordered [(ID, gain)], terminal_gain).
    Scores and threshold are integer totals on a user-chosen common scale.
    The caller is responsible for eligible options, lead weights and labels.
    """
    need(reports and uses and type(threshold) is int,'empty or unscaled')
    index={}
    schedule=[]
    ready=[]
    for name,slot,when in reports:
        need(type(name) is str and name and name not in index,'duplicate ID')
        index[name]=len(index)
        schedule.append(stamp(slot))
        ready.append(stamp(when))
    need(schedule==sorted(schedule) and len(set(schedule))==len(schedule),'one ordered stream')
    inp=[]
    keys=set()
    for key,issue,options,backup in uses:
        need(key and key not in keys,'duplicate decision')
        keys.add(key)
        ids=[]
        gains=[]
        when=stamp(issue)
        for name,gain in options:
            need(name in index,'unknown version')
            j=index[name]
            need(max(schedule[j],ready[j])<=when,'unavailable input')
            ids.append(j)
            gains.append(gain)
        inp.append((ids,gains,backup))
    p=chain(tuple(index),inp)
    low,mask=constrained(p,[cap],[max_runs])[cap,max_runs]
    return {'nominal':p.gain,'minimum':low,'passed':low>threshold,
            'lost':[p.reports[i] for i in mask], 'runs':runs(mask)}
