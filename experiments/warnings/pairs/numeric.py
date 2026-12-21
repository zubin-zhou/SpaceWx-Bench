"""Compare model outputs with a full-precision reference across math libraries."""

import numpy as np
from run import HERE, issue, Panel, encode
import zlib, hashlib


def arrays(year, clock):
    names, slots, cases = issue("KP", year, clock)
    x = np.asarray(
        [v for *_, models in cases for name in sorted(models) for v in models[name]], dtype="<f8"
    )
    y = hashlib.sha256(encode([names, slots, [r[:-1] for r in cases]])).digest()
    return x, y


def evaluate(write=False):
    result = []
    for year in ("2025", "2026"):
        for clock in ("header", "modified", "wmo"):
            x, calendar = arrays(year, clock)
            file = HERE / "results" / (year + "-" + clock + ".zip")
            import zipfile

            if write:
                with zipfile.ZipFile(file, "x") as z:
                    z.writestr(
                        zipfile.ZipInfo("predictions.f64", (2026, 12, 13, 0, 0, 0)),
                        calendar + x.tobytes(),
                        compress_type=8,
                        compresslevel=9,
                    )
            with zipfile.ZipFile(file) as z:
                b = z.read("predictions.f64")
            ref = np.frombuffer(b[32:], dtype="<f8")
            assert b[:32] == calendar and ref.shape == x.shape
            err = float(np.max(np.abs(x - ref)))
            assert err < 1e-12, (year, clock, err)
            result.append((len(x), err))
    print(
        "Predictions",
        sum(a for a, b in result),
        "maximum change",
        max(b for a, b in result),
        flush=True,
    )
