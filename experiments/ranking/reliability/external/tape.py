import numpy as np

from pathlib import Path
import itertools, json, hashlib, time

names = ["latest", "mean", "ridge", "trees"]


def tape(rows, p):
    keys = {(r["lane"], int(r["pos"]) - d) for r in rows for d in range(3)}
    ids = []
    lookup = {}
    for key in sorted(keys):
        if ids and (key[0] != ids[-1][0] or key[1] != ids[-1][1] + 1):
            ids.extend([None, None])
        lookup[key] = len(ids)
        ids.append(key)
    q = np.array([lookup[r["lane"], int(r["pos"])] for r in rows])
    leads = np.array([int(r["lead"]) for r in rows])
    hh = sorted(set(leads))
    y = np.array([float(r["y"]) for r in rows])
    loss = abs(p - y[None, :, None])
    v = np.zeros((len(ids), 8, len(hh) + 1, 4))
    for i, h in enumerate(hh):
        t = np.where(leads == h)[0]
        assert len(set(q[t])) == len(t)
        v[q[t], :7, i + 1] = loss[:, t].transpose(1, 0, 2)
    v[:, :, 0] = v[:, :, 1:].sum(2)
    ok = np.array([i is not None for i in ids])
    return ids, ok, q, leads, hh, y, v, loss
