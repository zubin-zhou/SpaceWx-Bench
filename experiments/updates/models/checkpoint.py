"""Smoke test all 12 members for an annual file, with invented inputs."""

import numpy as np, torch, sys, tempfile, json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent))
from predict import inputs, forecast, t


def check(weights):
    torch.set_num_threads(1)
    y = int(weights.stem)
    results = []
    with tempfile.TemporaryDirectory() as work:
        target = datetime(y, 1, 4)
        for v in "ODWBG":
            f = Path(work) / (v + ".csv")
            inputs(f, target, v, True)
            x = inputs(f, target, v)
            for name in t.METHODS:
                values = forecast(weights, y, name, v, x)[0]
                if not np.isfinite(values).all() or np.any(
                    (values[2:] < 0) | (values[2:] > 1)
                ):
                    raise ValueError("forecast")
                results.append(values.tolist())
            f.write_text(f.read_text() + "extra\n")
            try:
                inputs(f, target, v)
            except ValueError:
                continue
            raise RuntimeError("unexpected row was accepted")
    print(json.dumps(results))


if __name__ == "__main__":
    check(Path(sys.argv[1]))
