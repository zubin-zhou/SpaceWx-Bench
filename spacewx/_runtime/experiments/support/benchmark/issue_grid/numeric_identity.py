"""Validate the historical references across BLAS implementations.

All data, time keys, masks and non-Ridge methods use their original SHA-256.
The additional hashes cover fixed-point text for specific model outputs only.
This module never returns rounded predictions and never validates user models.
"""
from hashlib import sha256
import json
import math
import os
from pathlib import Path


def _tokens(data, fields):
    lines = data.split(b"\n")
    header = lines[0].decode("ascii").split(",")
    indices = [header.index(name) for name in fields]
    result = [lines[0]]
    for line in lines[1:]:
        if not line:
            result.append(line)
            continue
        cells = line.split(b",")
        if len(cells) != len(header):
            raise ValueError("Changed reference schema")
        if fields == ["field_nt", "strong_nt", "strict_nt", "filled_nt"]:
            # Even when some field lags are missing, the recorded persistence
            # must be byte-exact. The strong fallback can copy that value.
            if cells[header.index("strong_nt")] not in (
                cells[header.index("field_nt")], cells[header.index("persistence_nt")]
            ):
                raise ValueError("Incorrect strong fallback")
            if cells[header.index("strict_nt")] not in (b"", cells[header.index("filled_nt")]):
                raise ValueError("Changed strict reference")
        for i in indices:
            if cells[i]:
                value = float(cells[i])
                if not math.isfinite(value) or cells[i] != str(value).encode("ascii"):
                    raise ValueError("Malformed reference forecast")
                cells[i] = format(value, ".8f").encode("ascii")
        result.append(b",".join(cells))
    return b"\n".join(result)


def match(data, expected):
    """Return 'exact', 'ridge_8dp' or None. The original data are immutable."""
    if sha256(data).hexdigest() == expected:
        return "exact"
    if os.environ.get("SPACEWX_STRICT_BYTES") == "1":
        return None
    book = json.loads(Path(__file__).with_name("numerical-lock.json").read_bytes())
    entry = book.get(expected)
    if not entry or not entry.get("forecast_columns"):
        return None
    try:
        projection = _tokens(data, entry["forecast_columns"])
    except (ValueError, IndexError, OverflowError):
        return None
    if sha256(projection).hexdigest() == entry["projection_sha256"]:
        return "ridge_8dp"
    return None


def check_vector(predictions, byte_hash, expected):
    """Check 491 regression predictions, before the calendar expansion."""
    if byte_hash == expected:
        return "exact"
    if os.environ.get("SPACEWX_STRICT_BYTES") == "1":
        return None
    lock = json.loads(Path(__file__).with_name("numerical-lock.json").read_bytes())
    if lock.get(expected, {}).get("reference") != "D1/original-batch":
        return None
    values = [float(x) for x in predictions]
    if len(values) != 491 or not all(map(math.isfinite, values)):
        return None
    digest = sha256("".join(format(x, ".8f")+"\n" for x in values).encode()).hexdigest()
    if digest == lock[expected]["projection_sha256"]:
        return "ridge_8dp"
    return None
