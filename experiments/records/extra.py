"""Secondary checks. No modification of the first outputs."""

from pathlib import Path
import argparse
import mechanisms
import solar_history
from records import HERE, load, check, sha, manifest, credit
from ledger import evidence, outcomes

EXTRA = "cd3e943dc9a22bda5df79ca07434eb44dc1a3df010156f939cc03da7e3b3e0a1"


def additions(forecasts, choices, first, out):
    pin = load(HERE / "mechanism.json")
    check(sha((HERE / "mechanism.json").read_bytes()) == EXTRA, "follow-up plan")
    for f, h in pin["files"].items():
        check(sha((HERE / f).read_bytes()) == h, "main study " + f)
    check(manifest(first) == pin["first_tables"], "primary results changed")
    check(
        manifest(choices) == load(HERE / "choices.json")["outputs"],
        "selector integrity",
    )
    out.mkdir(parents=True, exist_ok=False)
    credit(out)
    mechanisms.run(evidence(forecasts), outcomes(), choices, first, out)
    solar_history.run(first, out)
    return manifest(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ["issued", "choices", "first", "out"]:
        p.add_argument(k, type=Path)
    o = p.parse_args()
    print(len(additions(o.issued, o.choices, o.first, o.out)))
