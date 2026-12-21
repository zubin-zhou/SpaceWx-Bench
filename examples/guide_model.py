"""Two adapter hooks for the D7 and R1 walkthrough. Use a copy for your model."""


def climatology(train):
    """Fit one weighted frequency from the training partition."""
    import numpy as np

    rate = float(np.average(train.y, weights=train.weight))
    return lambda batch: np.full(len(batch), rate)


def candidates(task):
    """The D7 runner fits each factory and compares validation Brier losses."""
    if task != "D7":
        raise ValueError("This walkthrough supports D7 and R1. See examples/example.py for all tasks.")
    from spacewx.selection import ridge

    models = {"climatology": climatology}
    for penalty in (0.001, 0.1, 1.0):
        models[f"ridge_{penalty}"] = lambda train, k=penalty: ridge(train, k, True)
    return models


def fit(task, train, validation):
    """R1 scores an eligible bulletin option. The scorer handles file loss and Base."""
    if task != "R1":
        raise ValueError("This walkthrough supports D7 and R1. See examples/example.py for all tasks.")

    def predict(option):
        native = float(option["native"])
        warns = float(option["bulletin_kp"]) >= 5
        return 0.75 * native + 0.25 * float(warns)

    return predict
