"""Compare the MagNet refit to both registered analyses and a second score implementation."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from prepare_panel import LOCKED_PROTOCOLS

HERE = Path(__file__).resolve().parent
ATOL = 1e-7
ORIGINAL_ADDENDUM = "364e5b04708976106a3eea3bff25d7a908241b56da2baab5804e827026d1e0c6"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def compare(value, ref, differences, key):
    if type(value) is not type(ref):
        raise ValueError("Changed type at " + key)
    if isinstance(ref, dict):
        if value.keys() != ref.keys():
            raise ValueError("Changed keys at " + key)
        for k, v in ref.items():
            compare(value[k], v, differences, key + "." + k)
    elif isinstance(ref, list):
        if len(value) != len(ref):
            raise ValueError("Changed shape at " + key)
        for i, v in enumerate(ref):
            compare(value[i], v, differences, key + "." + str(i))
    elif isinstance(ref, float):
        gap = abs(value - ref)
        if not gap <= ATOL:
            raise ValueError(f"Changed metric at {key}, {value} vs {ref}")
        differences.append(gap)
    elif value != ref:
        raise ValueError("Changed field at " + key)


def check(panel, study):
    reference = read(HERE / "scores.json")
    if digest(study / "screen.json") != reference["screen_sha256"]:
        raise ValueError("Unknown original panel")
    now, old = read(panel / "screen.json"), read(study / "screen.json")
    if old["overlap_sensitivity_sha256"] != ORIGINAL_ADDENDUM:
        raise ValueError("Unknown original addendum")
    old["overlap_sensitivity_sha256"] = LOCKED_PROTOCOLS["overlap_addendum.md"]
    old["screened_at_utc"] = now["screened_at_utc"]
    # NPZ compression and ZIP headers can change with the platform.
    old["panel_sha256"] = {p: digest(panel / p) for p in ("train.npz", "test.npz", "truth.npz")}
    if now != old:
        raise ValueError("Changed screen, sample or archive")
    if read(panel / "fit_receipt.json")["predictions_sha256"] != digest(panel / "predictions.npz"):
        raise ValueError("Changed forecasts")
    for key, name in (
        ("fit_receipt", "fit_receipt.json"),
        ("paired_table", "paired.csv"),
        ("screen", "screen.json"),
    ):
        reference[key + "_sha256"] = digest(panel / name)
    differences = []
    compare(read(panel / "scores.json"), reference, differences, "registered")
    compare(
        read(panel / "crosscheck.json"),
        read(study / "simple-crosscheck.json"),
        differences,
        "crosscheck",
    )
    return dict(
        status="passed",
        absolute_tolerance_nt=ATOL,
        numeric_checks=len(differences),
        maximum_difference_nt=max(differences),
        panels=["primary", "excluding_block_33"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--panel", type=Path, required=True)
    p.add_argument("--study", type=Path, required=True)
    a = p.parse_args()
    result = check(a.panel, a.study)
    with (a.panel / "verification.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(result))
