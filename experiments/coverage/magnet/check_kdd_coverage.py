"""Independently recompute coverage, gaps and fallback from a frozen prediction table."""

import argparse
import csv
import json
import math
from pathlib import Path


def finite_value(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def rmse(records, column):
    if not records:
        raise ValueError("The comparison set is empty")
    return math.sqrt(math.fsum((record[column] - record[0]) ** 2 for record in records) / len(records))


def check(records):
    verified = [record for record in records if record[0] is not None]
    ref_verified = [record for record in verified if record[1] is not None]
    paired = [record for record in ref_verified if record[2] is not None]
    policy = [(truth, ref, method if method is not None else ref)
              for truth, ref, method in ref_verified]
    reference_full = rmse(ref_verified, 1)
    reference_paired = rmse(paired, 1)
    method_paired = rmse(paired, 2)
    fallback = rmse(policy, 2)
    paired_gap = method_paired - reference_paired
    reference_shift = reference_paired - reference_full
    unmatched_gap = method_paired - reference_full
    assert math.isclose(unmatched_gap, paired_gap + reference_shift, rel_tol=0, abs_tol=1e-12)
    fallback_gap = fallback - reference_full
    proportional_mse_gap = (len(paired) / len(ref_verified)) * (method_paired ** 2 - reference_paired ** 2)
    assert math.isclose(fallback ** 2 - reference_full ** 2, proportional_mse_gap, rel_tol=1e-12, abs_tol=1e-12)
    return {
        "eligible": len(records),
        "method_issued": sum(record[2] is not None for record in records),
        "reference_issued": sum(record[1] is not None for record in records),
        "truth": len(verified),
        "reference_verified": len(ref_verified),
        "matched": len(paired),
        "fallback_on_reference_verified": len(ref_verified) - len(paired),
        "reference_rmse_on_reference_verified": reference_full,
        "reference_rmse_on_matched": reference_paired,
        "method_rmse_on_matched": method_paired,
        "method_minus_reference_rmse_on_matched": paired_gap,
        "unmatched_method_minus_reference_rmse": unmatched_gap,
        "coverage_reference_rmse_shift": reference_shift,
        "fallback_policy_rmse_on_reference_verified": fallback,
        "fallback_policy_minus_reference_rmse": fallback_gap,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--key", nargs="+", required=True)
    parser.add_argument("--truth", required=True)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--method", required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    seen = set()
    records = []
    with args.csv_path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            key = tuple(row[column] for column in args.key)
            if not all(key) or key in seen:
                raise ValueError(f"Ambiguous row key: {key}")
            seen.add(key)
            records.append(tuple(finite_value(row[column]) for column in (args.truth, args.reference, args.method)))
    payload = json.dumps(check(records), indent=2) + "\n"
    if args.out:
        args.out.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
