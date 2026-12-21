"""Build additive loss summaries for event nesting and delayed coverage checks."""

import numpy as np
from pathlib import Path
from aggregate import deterministic, average
from windows import (
    HERE,
    archive,
    arguments,
    arrays,
    grid,
    labels,
    history,
    hour,
    NAMES,
    PAIR,
    LEADS,
    check,
    sha,
    array_id,
    read,
    save,
    verify,
)

PLAN = "46bf0141d5ede8af270def66dd6c9a37089744a6b8595029c3559f2e1e05ce86"
EVENTS = ("E_E", "E_O", "O_E", "O_O", "direct_E", "direct_O", "after_E", "after_O")
COVERAGE = ("n", "new_W_missing", "new_hidden", "issues_hidden", "no_W_remains")


def event_sums(z, truth, pred, v, y, state):
    i = y - 1975
    block = (v - hour(y)) // (28 * 24)
    t = truth[:, None, None, 2:]
    original = pred[:, :, :, 2:]
    violation = original[:, :, :, 0] > original[:, :, :, 1]
    projection = np.where(violation[:, :, :, None], original.mean(3, keepdims=True), original)
    change = (projection - t) ** 2 - (original - t) ** 2
    check(
        (projection[:, :, :, 0] <= projection[:, :, :, 1]).all() and (change.sum(3) <= 1e-14).all(),
        "Nesting",
    )
    check(np.array_equal(change[~violation], np.zeros_like(change[~violation])), "Untouched")
    state["order"][i, :, :, 0] = violation.sum(0)
    state["order"][i, :, :, 1:] = change.sum(0)
    signs = truth[:, 2:][:, None, :]
    e = signs[:, :, 0]
    o = signs[:, :, 1]
    c = o - e
    check(np.all(c >= 0), "A new entry requires an active hour")
    for pair, (old, new) in enumerate(PAIR):
        recent = z[:, 0, :].reshape(len(v), 3, 24)[:, LEADS.index(new)]
        diagnostic = (recent <= -50).any(axis=1)
        d, w = [NAMES.index(f"h{old}_{new}{key}") for key in "DW"]

        def gap(which, fit, outcome):
            return (which[:, :, d, fit] - outcome) ** 2 - (which[:, :, w, fit] - outcome) ** 2

        def identity(j):
            return -2.0 * (original[:, :, d, j] - original[:, :, w, j]) * c

        vals = np.stack(
            (
                gap(original, 0, e),
                gap(original, 0, o),
                gap(original, 1, e),
                gap(original, 1, o),
                identity(0),
                identity(1),
                gap(projection, 0, e),
                gap(projection, 1, o),
            ),
            axis=-1,
        )
        check(
            np.allclose(vals[:, :, 1] - vals[:, :, 0], vals[:, :, 4], rtol=0, atol=1e-14)
            and np.allclose(vals[:, :, 3] - vals[:, :, 2], vals[:, :, 5], rtol=0, atol=1e-14),
            "Label switch identity",
        )
        for b in np.unique(block):
            for stamp, sel in enumerate((block == b, (block == b) & (v % 24 == 0))):
                for status in (0, 1):
                    ok = sel & (diagnostic == status)
                    key = (i, b, stamp, pair, status)
                    state["sums"][key] = vals[ok].sum(0)
                    state["samples"][key] = [ok.sum(), e[ok].sum(), o[ok].sum(), c[ok].sum()]


def altered(x, forecasts, y, truth, v, tabular, seal, masked, state):
    check(seal["fit"] == sha(tabular / "fitted" / str(y) / "sealed.json"), "Model version")
    file = masked / f"{y}.npz"
    with np.load(file, allow_pickle=False) as bundle:
        pred = bundle["predictions"]
        removed = bundle["additional"]
    check(
        array_id(pred) == seal["predictions"]
        and array_id(removed, "u1") == seal["counts"]
        and len(v) == seal["n"],
        "Intervention identity",
    )
    present = np.isfinite(history(x, v)[:, 1:, -24:]).sum((1, 2))
    check(
        not removed[:, 0].any() and np.all(removed <= present[:, None]), "Negative control or mask"
    )
    old, d, w = [forecasts[:, 0, NAMES.index(k)] for k in ("h48", "h48_24D", "h48_24W")]
    check(np.allclose(pred[:, 0], w, atol=1e-12, rtol=0.0), "Unchanged input")
    all_missing = removed == present[:, None]
    fallback = np.where(all_missing[:, :, None], old[:, None, :], pred)
    loss = (pred - truth[:, None, :]) ** 2
    backup = (fallback - truth[:, None, :]) ** 2
    groups = (v - hour(y)) // (28 * 24)
    for b in np.unique(groups):
        r = groups == b
        pos = (y - 1997, b)
        state["loss"][pos] = np.stack((loss[r].sum(0), backup[r].sum(0)), axis=1)
        state["D"][pos] = ((d[r] - truth[r]) ** 2).sum(0)
        state["hidden"][pos] = np.column_stack(
            (
                np.full(23, r.sum()),
                np.full(23, (96 - present[r]).sum()),
                removed[r].sum(0),
                (removed[r] > 0).sum(0),
                all_missing[r].sum(0),
            )
        )


def run(a):
    check(
        a.first == 1975 and a.last in (2025, 2026) and sha(HERE / "diagnostics.md") == PLAN,
        "Years and design",
    )
    raw = archive(a)
    info = read(a.masked / "sealed.json")
    check(
        info["reference"] == PLAN
        and info["program"] == sha(HERE / "masks.py")
        and info["donors"] == list(range(1975, 1997)),
        "Intervention lock",
    )
    verify(a.masked, info["artifacts"])
    state = {
        "sums": np.zeros((a.last - 1974, 14, 2, 3, 2, 6, 8)),
        "samples": np.zeros((a.last - 1974, 14, 2, 3, 2, 4), dtype="<i8"),
        "order": np.zeros((a.last - 1974, 6, 13, 3)),
        "loss": np.zeros((a.last - 1996, 14, 23, 2, 4)),
        "hidden": np.zeros((a.last - 1996, 14, 23, 5), dtype="<i8"),
        "D": np.zeros((a.last - 1996, 14, 4)),
    }
    seals = {}
    for y in range(1975, a.last + 1):
        cal = arrays(raw, y)[-1]
        pred = average(a.network, a.tabular, y, cal, seals)
        v = grid(y)[1]
        truth = labels(*raw, v)
        z = history(raw[0], v)
        c = truth[:, 3] > truth[:, 2]
        quiet = (z[:, 0, -24:] > -50).all(1)
        check(np.all(raw[0][v[c & quiet] - 25, 0] <= -50), "Unseen disturbance")
        event_sums(z, truth, pred, v, y, state)
        if y >= 1997:
            altered(raw[0], pred, y, truth, v, a.tabular, info["years"][str(y)], a.masked, state)
    check(read(a.data / "seals.json") == seals, "Mismatched models")
    with np.load(a.data / "losses.npz", allow_pickle=False) as f:
        n = f["n"]
        count = state["samples"][:, :, 0, :, :, 0].sum(-1)
        check(np.array_equal(count, np.repeat(n[:, :, None], 3, axis=-1)), "Samples")
        check(np.all(state["hidden"][:, :, :, 0] == n[22:, :, None]), "Mask support")
        for k, idx in [("h48_24D", state["D"]), ("h48_24W", state["loss"][:, :, 0, 0])]:
            check(
                np.allclose(f["squares"][22:, :, 0, NAMES.index(k)], idx, rtol=1e-12, atol=1e-12),
                "Tree scores",
            )
    a.out.mkdir(exist_ok=False, parents=True)
    deterministic(a.out / "diagnostics.npz", state)
    report = dict(
        inputs=sha(a.data / "summary.json"),
        design=PLAN,
        first=a.first,
        last=a.last,
        models=len(seals),
        events=EVENTS,
        coverage=COVERAGE,
        donors=info["donors"],
        arrays={k: array_id(v, v.dtype.str) for k, v in state.items()},
    )
    save(a.out / "diagnostics.json", report)
    print(sha(a.out / "diagnostics.json"), int(n.sum()), int(n[22:].sum()))


if __name__ == "__main__":
    p = arguments(__doc__)
    for k in ("network", "tabular", "masked", "data"):
        p.add_argument("--" + k, type=Path, required=True)
    run(p.parse_args())
