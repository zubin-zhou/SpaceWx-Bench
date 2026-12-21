"""Small exhaustive checks for the rational decision threshold and calendar masks."""

from fractions import Fraction
from itertools import combinations
from robust import np, need, weights
from response import Problem, curve
from tradeoff import threshold
from types import SimpleNamespace


def exhaustive():
    from study import two_runs

    for n in range(3, 10):
        for cuts in [[], [1], [1, n - 1], [2]]:
            cal = SimpleNamespace(n=n, cuts=cuts)
            for k in range(2, n + 1):
                candidates = [
                    two_runs(cal, k, j, a, b)
                    for j in range(1, k)
                    for a in range(n - k + 1)
                    for b in range(a, n - k + 1)
                ]
                got = [ids for ids in candidates if ids is not None]
                expected = {
                    ids
                    for ids in combinations(range(n), k)
                    if sum(i - 1 not in ids or i in cuts for i in ids) == 2
                }
                need(set(got) == expected and len(got) == len(expected), "two-run bijection")
    print("exact two-run support including gaps passed")
    rng = np.random.default_rng(1507)
    files = tuple(str(i) for i in range(9))
    cal = SimpleNamespace(cap=5, cuts=[4])
    cal.optimum = lambda p, high=False: curve(cal, p, high, caps=[5])[5]
    feasible = [
        ids
        for k in range(6)
        for ids in combinations(range(len(files)), k)
        if sum(i - 1 not in ids or i in cal.cuts for i in ids) <= 2
    ]

    def random_score(b):
        return Problem(
            files,
            b,
            {
                (i, j): int(rng.integers(-4, 5))
                for i in range(9)
                for j in range(i + 1, min(i + 3, 9))
            },
        )

    for j in range(48):
        benefit, cost = random_score(j % 21), random_score(j % 17 - 10)
        status, x, ids = threshold(cal, benefit, cost)
        values = [(benefit.value(z), cost.value(z)) for z in feasible]
        test = min((Fraction(h, c) for h, c in values if c > 0), default=None)
        if min(h for h, c in values) <= 0:
            test = Fraction(0)
        need(x == test and tuple(sorted(ids)) in feasible, "break-even threshold")
        if status == "tie":
            need(benefit.value(ids) == test * cost.value(ids), "rational witness")
        for k, (v, ids) in curve(cal, benefit).items():
            need(v == min(benefit.value(z) for z in feasible if len(z) <= k), "small budget")
    tr = SimpleNamespace(
        slots=np.array(["2023-01-01T00:30:00Z", "2023-01-01T12:30:00Z", "2023-01-02T00:30:00Z"]),
        ids=np.array([[2, 1, 0, -1], [1, 0, -1, -1], [2, 1, 0, -1], [-1, -1, -1, -1]]),
    )
    w = weights(tr, 8, 2)
    need(
        np.array_equal(w[0], w[2])
        and w[0].tolist() == [0.75, 0.125, 0.125, 0, 0]
        and w[1, 4] == 0.125
        and w[3, 4] == 1,
        "shared phases",
    )
    print("48 exhaustive ratio checks and phase test passed")


if __name__ == "__main__":
    exhaustive()
