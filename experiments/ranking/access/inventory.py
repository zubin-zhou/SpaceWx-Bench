"""Read-only preflight for a full W fit. No download, date extension or substitution."""

from pathlib import Path
import argparse, hashlib, json


def preflight(cache, year):
    ids = Path(__file__).resolve().parents[1] / "refresh" / "years.json"
    if (
        hashlib.sha256(ids.read_bytes()).hexdigest()
        != "249172671cb598b6c96defc61a403c46bcfe85e421dd37ff040aafd522a5bf63"
    ):
        raise ValueError("Source lock")
    expected = json.loads(ids.read_bytes())
    failures = 0
    for y in range(year - 12, year + 1):
        f = cache / f"omni2_{y}.dat"
        ok = (
            "missing"
            if not f.is_file()
            else "match"
            if hashlib.sha256(f.read_bytes()).hexdigest() == expected[str(y)]
            else "different"
        )
        failures += int(ok != "match")
        print(ok, f.name, expected[str(y)])
    print(13 - failures, "of 13 verified")
    return failures


if __name__ == "__main__":
    q = argparse.ArgumentParser(description=__doc__)
    q.add_argument("cache", type=Path)
    q.add_argument("--year", type=int, choices=range(1975, 2026), default=2024)
    args = q.parse_args()
    raise SystemExit(int(preflight(args.cache, args.year) > 0))
