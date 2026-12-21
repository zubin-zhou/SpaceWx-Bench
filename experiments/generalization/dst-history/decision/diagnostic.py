"""Post hoc diagnostic, independent of the registered selector and its validation.
Keep the original frozen quarterly choices. Only for the diagnostic, condition
on at least one direct T forecast in the test quarter. Not a selection rule.
"""
import argparse
import csv
import json
import math
from pathlib import Path


def analyze(directory):
    with (directory / "quarterly.csv").open(encoding="utf8", newline="") as f:
        data = list(csv.DictReader(f))
    keys = {(x["era"], int(x["year"]), int(x["quarter"])) for x in data}
    spans = {"early": (1976, 1984), "historical": (1998, 2009), "recent": (2024, 2025)}
    if len(data) != 92 or keys != {(k, y, q) for k, (start, end) in spans.items()
                                  for y in range(start, end + 1) for q in range(1, 5)}:
        raise ValueError("Require all 92 original test quarters")
    if any(not 0 <= int(x["paired"]) <= int(x["n"]) or int(x["n"]) <= 0 for x in data):
        raise ValueError("Invalid test coverage")
    results = {}
    for era in spans:
        all_rows = [r for r in data if r["era"] == era]
        keep = [r for r in all_rows if int(r["paired"]) > 0]
        excluded = [r["year"] + "Q" + r["quarter"] for r in all_rows if not int(r["paired"])]
        n = sum(int(r["n"]) for r in keep)
        if not n:
            raise ValueError("Empty test era")
        def pooled(policy):
            value = math.sqrt(math.fsum(int(r["n"]) * float(r[policy + "_rmse"]) ** 2
                                        for r in keep) / n)
            if not math.isfinite(value):
                raise ValueError("Invalid score")
            return value
        common, service = pooled("common"), pooled("service")
        results[era] = dict(excluded=excluded, quarters=len(keep), issues=n,
                            differing=sum(r["common"] != r["service"] for r in keep),
                            common_rmse=common, service_rmse=service,
                            gap_nt=service - common)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory with quarterly.csv")
    args = parser.parse_args()
    print(json.dumps(analyze(args.directory), indent=2, allow_nan=False))
