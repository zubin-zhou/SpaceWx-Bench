"""Secondary temporal audit. Separate reconstruction and recurrence."""

from independent import (
    A,
    B,
    DENSE,
    GRID,
    archive,
    loss_arrays,
    limited,
    first,
    benefits,
    columns,
)
from records import HERE, check, load, sha, credit, write, manifest
import argparse
from pathlib import Path
import numpy as np
from datetime import date

TIME = "ef7f5b9ca41d95ead0010251670958dd648eee462984cd7a0fbbd6bf311ddee2"


def panels():
    yield "main", A, B, None
    for y in range(2022, 2026):
        yield str(y), date(y, 1, 1), date(y + 1, 1, 1), None
        yield "omit" + str(y), A, B, y


def radius(facts, ids, h, cap, variant):
    bound = 0
    for d, t, j, path, em, y in facts:
        if j > h or y is not None:
            continue
        prior = path[1][1]
        feasible = []
        for slot, (day, v) in enumerate(path):
            feasible.append(v)
            if (
                day not in ids
                or (cap is not None and slot >= cap)
                or (variant == "T" and slot >= 1)
            ):
                break
        else:
            feasible.append(prior if variant == "insured" else em)
        bound += max(abs(z - prior) for z in feasible)
    return 2 * bound


def temporal(extra, out):
    tag = load(HERE / "time.json")
    check(
        sha((HERE / "time.json").read_bytes()) == TIME
        and sha((HERE / "TIME.md").read_bytes()) == tag["plan"],
        "plan",
    )
    check(manifest(extra) == tag["output"], "mechanism outputs")
    for f, digest in tag["source"].items():
        check(sha((HERE / f).read_bytes()) == digest, f)
    out.mkdir(exist_ok=False, parents=True)
    credit(out)
    contact = columns(extra, "mechanisms", "test last_lead max_run contract")
    data = archive()
    audit = []
    examples = []
    for scope, begin, end, omit in panels():
        ids, facts = data.part(begin, end, DENSE, omit)
        n = len(ids)
        for h in range(2, 14):
            part = [row for row in facts if row[2] <= h]
            count, base, fixed, tr, c = loss_arrays(ids, part)
            t = tr.sum(1)[:, None]
            check(np.array_equal(t[:, 0], c[:, 0]), "singleton")
            matrices = {"T": t, "P": c}
            if h == 13:
                matrices["insured"] = loss_arrays(ids, part, insured=True)[-1]
            specs = [("insured_depth", 14 - h)]
            if h == 13:
                specs += [("cap", q) for q in (*range(1, 13), None)]
            for kind, cap in specs:
                initial = base - fixed
                do_trace = cap == 2 and h in (12, 13)
                for contract, terms in matrices.items():
                    if contract == "insured" and kind != "cap":
                        continue
                    margin = radius(facts, set(ids), h, cap, contract)
                    curve = limited(terms, cap)
                    row = dict(
                        test=kind,
                        last_lead=h,
                        max_run=cap if cap else "none",
                        contract=contract,
                        uses=count,
                        nominal2=initial,
                        first=first(curve, initial),
                        **{"p" + str(p): initial - curve[n * p // 100] for p in GRID},
                    )
                    if scope == "main":
                        ref = contact[kind, str(h), str(row["max_run"]), contract]
                        check(
                            ref
                            == {
                                k: str(v) if v is not None else ""
                                for k, v in row.items()
                            },
                            "pooled mechanics",
                        )
                    audit.append(
                        dict(
                            scope=scope,
                            files=n,
                            scheduled=len(part),
                            radius2=margin,
                            **row,
                        )
                    )
                    if do_trace and contract == "P":
                        k = n // 10
                        rerun, chosen = limited(terms, cap, k, True)
                        mask = {ids[i] for i in chosen}
                        dropped = set(chosen)
                        check(
                            len(mask) <= k
                            and all({j - 2, j - 1, j} - dropped for j in chosen),
                            "cap",
                        )
                        gt, gp, exits = benefits(part, mask)
                        worst_T = initial - limited(t, cap, k)[-1]
                        check(
                            worst_T <= gt
                            and gp == initial - rerun[k] == initial - curve[k],
                            "common loss scenario",
                        )
                        if h == 12:
                            check(exits == 0, "emergency use")
                        examples.append(
                            dict(
                                scope=scope,
                                last_lead=h,
                                n=n,
                                scored=count,
                                scheduled=len(part),
                                k=k,
                                chosen=len(mask),
                                T_low2=worst_T,
                                T_here2=gt,
                                P_here2=gp,
                                exits=exits,
                                T_radius2=radius(facts, set(ids), h, cap, "T"),
                                P_radius2=margin,
                                dates="/".join(map(str, sorted(mask))),
                            )
                        )
    check(len(audit) == 9 * len(contact) and len(examples) == 18, "time checks")
    write(out / "partitions.csv", audit)
    write(out / "same_loss.csv", examples)
    return manifest(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("extra", type=Path)
    p.add_argument("out", type=Path)
    opt = p.parse_args()
    print(temporal(opt.extra, opt.out))
