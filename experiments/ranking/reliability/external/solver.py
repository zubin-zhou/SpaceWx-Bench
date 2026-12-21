import numpy as np


def dp(v, K):
    n, _, h, m = v.shape
    z = v.reshape(n, 8, h * m)
    a = np.full((K + 1, 4, h * m), -np.inf)
    a[0, 0] = 0
    masks = []
    for t in range(n):
        b = np.full_like(a, -np.inf)
        pick = np.zeros_like(a, dtype=np.bool_)
        for s in range(4):
            e = s & 1
            l = a[: K + 1 - e, s // 2] + z[t, s]
            r = a[: K + 1 - e, s // 2 + 2] + z[t, s + 4]
            pick[e:, s] = r > l
            b[e:, s] = np.maximum(l, r)
        masks.append(pick)
        a = b

    def sol(k):
        last = a[: k + 1].reshape(-1, h * m)
        r = last.argmax(axis=0)
        val = last[r, np.arange(h * m)].reshape(h, m)
        out = []
        for j in range(h * m):
            i, s = divmod(int(r[j]), 4)
            used = []
            for t in range(n - 1, -1, -1):
                e = s & 1
                if e:
                    used.append(t)
                s = s // 2 + 2 * int(masks[t][i, s, j])
                i -= e
            assert not i and not s
            out.append(used[::-1])
        return val, out

    return sol
