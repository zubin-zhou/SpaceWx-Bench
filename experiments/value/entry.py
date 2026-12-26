"""Minimal model adapter for seven tasks and three reliability schedules."""

def fit(task, train, validation):
    # Return a function taking one eligible input option. These are examples only.
    if task == "R1":
        return lambda r: .75 * float(r["native"]) + .25 * (float(r["bulletin_kp"]) >= 5)
    if task == "R3":
        def forecast(r):
            v = [float(r[key]) for key in ("value_0","value_1","value_2","value_3") if r[key]]
            return sum(v) / len(v) if v else .05
        return forecast
    if task != "R2":
        raise ValueError("Expected R1, R2 or R3")
    return lambda r: .75 * float(r["current"]) + .25 * float(r["forecast"])


def candidates(task):
    """One factory per validation candidate. The scorer fits each fold independently."""
    from spacewx.selection import ridge
    return {f"ridge_{s}": lambda train,s=s: ridge(train,s,task in {"D4","D5","D7"})
            for s in (.001,.1,1.)}
