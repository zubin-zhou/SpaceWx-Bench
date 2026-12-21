"""Fixed UTC calendar, source locks and input views for the D2 observations study."""

import argparse
import hashlib
import io
import json
from pathlib import Path
from datetime import datetime, timedelta

import numpy as np

HERE = Path(__file__).resolve().parent
PLAN = "b0058133b43d2f49324a45a9b89ea6480a9b8f48760379addd2f70354fc6fdb7"
YEARS = "249172671cb598b6c96defc61a403c46bcfe85e421dd37ff040aafd522a5bf63"
EPOCH = datetime(1963, 1, 1)
GROUPS = ("Dst", "Kp", "entry", "occupancy")
PAIR = ((72, 48), (48, 24), (72, 24))
LEADS = (72, 48, 24)
SEEDS = (11, 37, 71)


def offered():
    result = {}
    available = np.zeros((3, 5), bool)
    for h in LEADS:
        x = available.copy()
        x[LEADS.index(h), :] = True
        result[f"h{h}"] = x
    for old, new in PAIR:
        for name, cols in [("D", [0]), ("W", [1, 2, 3, 4]), ("B", list(range(5)))]:
            x = result[f"h{old}"].copy()
            x[LEADS.index(new), cols] = True
            result[f"h{old}_{new}{name}"] = x
    result["all"] = np.ones_like(available)
    return result


# Each input is channel first, oldest to latest within a channel.
VIEWS = {k: np.repeat(z.T, 24, axis=1) for k, z in offered().items()}
NAMES = tuple(VIEWS)


def check(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(file):
    return digest(file.read_bytes())


def array_id(values, dt="<f8"):
    temp = np.array(values, order="C", dtype=dt, copy=True)
    if temp.dtype.kind == "f":
        temp[np.isnan(temp)] = np.nan
    return digest(temp.tobytes())


def json_id(x):
    return digest(
        json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    )


def read(file):
    return json.loads(file.read_bytes())


def save(file, obj):
    with file.open("x", encoding="ascii", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2)
        f.write("\n")


def arguments(msg):
    p = argparse.ArgumentParser(description=msg)
    for key in ("early", "middle", "late", "extra", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--first", type=int, default=1975)
    p.add_argument("--last", type=int, default=2026)
    return p


def hour(y, m=1, d=1):
    return (datetime(y, m, d) - EPOCH).days * 24


def stamp(h):
    return (EPOCH + timedelta(hours=int(h))).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_stop(y):
    return hour(2026, 10) if y == 2026 else hour(y + 1)


def grid(y):
    check(1975 <= y <= 2026, "Test year")
    cutoff = hour(y - 1, 12, 5)
    fit = np.arange(hour(y - 11) + 72, cutoff - 4, 3, dtype=np.int64)
    test = np.arange(hour(y) + 72, test_stop(y), 3, dtype=np.int64)
    check(
        fit[-1] + 4 < cutoff <= fit[-1] + 7
        and cutoff < test[0] - 72
        and test[-1] + 3 == test_stop(y),
        "Fold clock",
    )
    return fit, test, cutoff


def source(a, y):
    root = (
        a.early if y < 1985 else a.middle if y < 2010 else a.extra if y in (2010, 2026) else a.late
    )
    return root / ("omni2_2026_Jan-Sep.dat" if y == 2026 else f"omni2_{y}.dat")


def archive(a):
    check(sha(HERE / "years.json") == YEARS and sha(HERE / "protocol.md") == PLAN, "Study lock")
    check(1975 <= a.first <= a.last <= 2026, "Range")
    locks = read(HERE / "years.json")
    values = []
    for y in range(1963, a.last + 1):
        raw = source(a, y).read_bytes()
        check(digest(raw) == locks[str(y)], f"Source {y}")
        mat = np.loadtxt(io.BytesIO(raw), usecols=[0, 1, 2, 40, 24, 23, 16, 8, 38])
        h = np.arange(test_stop(y) - hour(y))
        check(
            mat.shape == (len(h), 9)
            and (mat[:, 0] == y).all()
            and (mat[:, 1] == 1 + h // 24).all()
            and (mat[:, 2] == h % 24).all(),
            f"Hour keys {y}",
        )
        values.append(mat[:, 3:])
    mat = np.vstack(values)
    x = mat[:, :5].copy()
    x[x == np.array((99999.0, 9999.0, 999.9, 999.9, 999.9))] = np.nan
    raw = mat[:, 5]
    k = np.rint(0.3 * raw)
    check(np.isfinite(x[:, 0]).all() and not np.isinf(x).any(), "Dst availability")
    check(
        (k >= 0).all()
        and (k <= 27).all()
        and np.array_equal(raw, np.rint(k * 10 / 3))
        and not np.ptp(raw.reshape(-1, 3), axis=1).any(),
        "Kp grid",
    )
    return x, k / 3


def history(x, v):
    check(v[0] >= 97 and v[-1] - 26 < len(x), "History outside archive")
    # 72 h ending two hours before the 24 h issue. No observations in a later bin.
    view = np.lib.stride_tricks.sliding_window_view(x, 72, axis=0)
    return np.ascontiguousarray(view[v - 97])


def labels(x, k, v):
    check(v[-1] + 3 <= len(k) and v[-1] < len(x) and v.min() >= 48, "Incomplete verification")
    active = (x[:, 0] <= -50).astype(np.int64)
    count = np.r_[0, np.cumsum(active)]
    starts = active[24:] * (count[24:-1] == count[:-25])
    total = np.r_[np.zeros(25, np.int64), starts.cumsum()]
    any_active = (count[v] - count[v - 24]) > 0
    new = total[v] - total[v - 24]
    check((new <= any_active).all() and (new >= 0).all(), "Event nesting")
    return np.column_stack((x[v, 0], k[v], new, any_active))


def complete(a):
    return np.isfinite(a).reshape(len(a), 5, 3, 24).all(axis=(1, 3))


def identity(a, b, x, y, z, cutoff, year):
    return dict(
        procedure=PLAN,
        archives=YEARS,
        year=year,
        cut=stamp(cutoff),
        train_start=stamp(a[0] - 72),
        train_release=stamp(a[-1] + 4),
        first_issue=stamp(b[0] - 72),
        last_issue=stamp(b[-1] - 24),
        first_v=stamp(b[0]),
        last_v=stamp(b[-1]),
        n_fit=len(a),
        n_test=len(b),
        fit_keys=array_id(a, "<i8"),
        test_keys=array_id(b, "<i8"),
        fit_inputs=array_id(x),
        train_labels=array_id(y),
        test_inputs=array_id(z),
        complete_windows=complete(z).sum(axis=0).tolist(),
        test_views={key: array_id(z[:, mask]) for key, mask in VIEWS.items()},
        columns={key: int(mask.sum()) for key, mask in VIEWS.items()},
    )


def arrays(raw, year):
    x, k = raw
    train, test, cut = grid(year)
    pre = history(x[:cut], train)
    y = labels(x[:cut], k[:cut], train)
    future = history(x[: test[-1] - 25], test)
    return pre, y, future, identity(train, test, pre, y, future, cut, year)


def receipt(out, files):
    return {p.relative_to(out).as_posix(): sha(p) for p in files}


def verify(out, manifest):
    for k, d in manifest.items():
        p = (out / k).resolve()
        check(p.is_relative_to(out.resolve()) and sha(p) == d, "Invalid result " + k)


def evaluate(a):
    raw = archive(a)
    ans = {}
    for y in range(a.first, a.last + 1):
        _, _, _, desc = arrays(raw, y)
        ans[y] = desc
    save(a.out, ans)
    print(
        "Folds", len(ans), "targets", sum(d["n_test"] for d in ans.values()), "identity", sha(a.out)
    )


if __name__ == "__main__":
    evaluate(arguments(__doc__).parse_args())
