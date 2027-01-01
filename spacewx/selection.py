"""A small weighted ridge example. No verification values in the fit interface."""

from pathlib import Path
import numpy as np
from .development import PROB, save
from .core import SCALAR, KEYS, check, write, sha, read


def ridge(part, strength, probability):
    x = part.x.astype(float)
    ok = part.mask
    w = part.weight[:, None]
    means = (np.where(ok, x, 0) * w).sum(0) / np.maximum((ok * w).sum(0), 1e-12)
    scale = np.sqrt((np.where(ok, x - means, 0) ** 2 * w).sum(0))
    scale[scale < 1e-9] = 1

    def design(x):
        m = np.isfinite(x)
        return np.column_stack([np.where(m, (x - means) / scale, 0), ~m])

    z = design(x)
    center = w[:, 0] @ z
    z -= center
    base = float(w[:, 0] @ part.y)
    coef = np.linalg.solve(
        z.T @ (w * z) + strength * np.eye(z.shape[1]), (z.T * w[:, 0]) @ (part.y - base)
    )

    def predict(batch):
        y = base + (design(batch.x) - center) @ coef
        return y.clip(0, 1) if probability else y

    return predict


def values(task, model, part):
    v = np.asarray(model(part))
    check(
        v.shape == (len(part),)
        and np.issubdtype(v.dtype, np.number)
        and np.isrealobj(v)
        and np.isfinite(v).all(),
        "One finite scalar per row",
    )
    if task in PROB:
        check(((v >= 0) & (v <= 1)).all(), "Use probabilities in [0,1]")
    if task == "D6":
        check((v >= 0).all(), "Negative flux")
    return v.astype(float)


def select(task, train, val, models):
    """Factory signature (training partition) -> function on an unlabeled partition."""
    from dataclasses import replace

    public = replace(val, y=None, weight=None)
    metrics = {}
    best = None
    for name, factory in models.items():
        model = factory(train)
        err = np.abs(values(task, model, public) - val.y)
        loss = err if task == "D6" else err**2
        # All candidates compete on the same retained validation rows.
        metrics[name] = float(val.weight @ loss)
        if best is None or metrics[name] < metrics[best[0]]:
            best = (name, model)
    check(best is not None, "Supply a model")
    return best[0], best[1], metrics


def develop(ds, out, models=None, *, splits=None):
    """Pick independently per fold. Score only after all predictions are written."""
    out = Path(out)
    out.mkdir(parents=True)
    task = ds.task
    if models is None:
        models = {
            f"ridge_{s}": lambda tr, s=s: ridge(tr, s, task in PROB) for s in (0.001, 0.1, 1.0)
        }
    submissions = {}
    report = []
    for split in (ds.splits() if splits is None else splits):
        name, model, metrics = select(task, split.train, split.val, models)
        rec = dict(
            **split.audit(),
            criterion="MAE" if task == "D6" else "Brier" if task in PROB else "weighted MSE",
            chosen=name,
            validation=metrics,
        )
        save(out / (split.fold + ".json"), rec)
        report.append(rec)
        y = values(task, model, split.test)
        if task in SCALAR:
            key = split.fold if task == "D3" else SCALAR[task][0]
            submissions.setdefault(key, []).extend(
                dict(issue_utc=t, target_utc=u, prediction=float(v))
                for t, u, v in zip(split.test.issue, split.test.target, y, strict=True)
            )
        else:
            submissions[task] = [
                dict(**{k: r[k] for k in KEYS[task]}, prediction=float(v))
                for r, v in zip(read(task, "test"), y, strict=True)
            ]
    pred = out / "predictions"
    for key, rows in submissions.items():
        write(pred / (key + ".csv"), rows)
    save(
        pred / "seal.json",
        dict(task=task, lost=[], files={p.name: sha(p) for p in pred.glob("*.csv")}),
    )
    save(out / "selection.json", report)
    ds.evaluate(pred, out / "scores")
    return report
