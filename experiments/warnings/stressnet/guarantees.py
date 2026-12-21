"""Separate absolute worst losses. Never interpret their difference as a paired endpoint."""

from replay import *
from losses import SCALE


def main(out):
    out.mkdir(parents=True)
    rows = []
    for k in TASKS:
        for t in periods(k)[1:]:
            d = Panel(k, t, HERE / "bank")
            cap = d.n * 5 // 100
            solved = {}
            for s in STRATEGIES:
                for budget in BUDGETS:
                    pair = picked(pick(k, t, s, budget))
                    for name, models in zip(["classic", "neural"], pair):
                        if models not in solved:
                            raw = d.response(models)
                            p = d.compile(raw)
                            worst, mask = bounds(negative(p), [cap], (2,))[cap, 2]
                            d.replay(raw, mask, -worst)
                            solved[models] = (
                                p.gain / (SCALE * len(models)),
                                -worst / (SCALE * len(models)),
                                mask,
                            )
                        orig, loss, mask = solved[models]
                        rows.append(
                            dict(
                                task=k,
                                period=t,
                                strategy=s,
                                budget=budget,
                                family=name,
                                models="|".join(models),
                                nominal=orig,
                                worst=loss,
                                indices=" ".join(map(str, mask)),
                            )
                        )
    write(out / "guarantees.csv", rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    main(p.parse_args().out)
