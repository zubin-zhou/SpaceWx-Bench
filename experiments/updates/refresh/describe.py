"""Read all five sufficient-statistic files and expose their named axes as JSON."""

from argparse import ArgumentParser
from pathlib import Path
import numpy as np
from windows import HERE, GROUPS, PAIR, read, save, check, sha


def metadata(data):
    panel = read(data / "panel/summary.json")
    diagnostics = read(data / "diagnostics/diagnostics.json")
    axes = dict(
        year=list(range(1975, 2027)),
        later=list(range(1997, 2027)),
        block=list(range(14)),
        target=list(GROUPS),
        event=["entry", "occupancy"],
        view=panel["names"],
        estimator=panel["models"],
        control=["mean_" + x for x in GROUPS] + [f"persist_Dst_{x}" for x in (72, 48, 24)],
        subset=[format(i, "03b") for i in range(8)] + ["midnight", "no_exclusion", "exclusion"],
        excluded=list(range(24)),
        sample=["all", "midnight"],
        leads=[list(v) for v in PAIR],
        recent=[False, True],
        accounting=diagnostics["events"],
        counts=["n", "entry", "occupancy", "occupancy_minus_entry"],
        projection=["violations", "entry_change", "occupancy_change"],
        hidden=diagnostics["coverage"],
        repair=["direct", "old_if_entire_window_missing"],
        mask=["actual", *range(1975, 1997)],
        intervention=read(data / "resilience/resilience.json")["methods"],
        transfer=read(data / "transfer/segments.json")["methods"],
        compared=read(data / "families/families.json")["methods"],
        gate=[45, 1, 60],
        extra_hours=[0, 3],
        feed=["O", "OI", "MI", "M"],
        family=read(data / "families/families.json")["models"],
        test_a=[2001, 2002, 2003, 2004],
        test_b=[2011, 2012, 2013],
        test_c=[2019, 2020],
    )
    files = {
        "panel/losses.npz": dict(
            n="year block",
            events="year block event",
            squares="year block estimator view target",
            controls="year block control",
            subset_n="year subset",
            subset_events="year subset event",
            subset_sq="year subset estimator view target",
            subset_controls="year subset control",
            excluded="year excluded",
        ),
        "diagnostics/diagnostics.npz": dict(
            sums="year block sample leads recent estimator accounting",
            samples="year block sample leads recent counts",
            order="year estimator view projection",
            loss="later block mask repair target",
            hidden="later block mask hidden",
            D="later block target",
        ),
        "resilience/resilience.npz": dict(
            n="later block",
            complete="later block mask",
            empty="later block mask",
            loss="later block mask intervention target",
        ),
        "transfer/segments.npz": {},
        "families/families.npz": {},
    }
    for prefix in ("test_a", "test_b", "test_c"):
        n = prefix + " block"
        f = n + " gate extra_hours feed"
        for name, cols in dict(
            n=n, events=n + " event", loss=f + " transfer target", observed=f, complete=f, empty=f
        ).items():
            files["transfer/segments.npz"][prefix + "_" + name] = cols
        paired = files["families/families.npz"]
        paired[prefix + "_n"] = n
        paired[prefix + "_loss"] = f + " family compared target"
    definitions = {}
    for name, fields in files.items():
        with np.load(data / name, allow_pickle=False) as values:
            check(len(values.files) == len(fields) and set(values.files) == set(fields), name)
            schema = {}
            for field, cols in fields.items():
                dims = cols.split()
                a = values[field]
                check(a.shape == tuple(len(axes[k]) for k in dims), name + " " + field)
                check(np.isfinite(a).all() and a.dtype.str in ("<i8", "<f8"), "Numeric arrays")
                schema[field] = dict(axes=dims, shape=list(a.shape), dtype=a.dtype.str)
            definitions[name] = dict(arrays=schema, sha256=sha(data / name))
    return dict(axes=axes, files=definitions)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    spec = metadata(HERE / "data")
    if a.out:
        save(a.out, spec)
    else:
        check(spec == read(HERE / "arrays.json"), "Array dictionary")
    print("Verified", sum(len(v["arrays"]) for v in spec["files"].values()), "arrays")
