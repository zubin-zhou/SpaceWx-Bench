"""Build the registered 24/48/72 h D3 comparison inputs from public v1.1.0 data."""

from argparse import ArgumentParser
import csv
from decimal import Decimal, localcontext
from hashlib import sha256
import json
from pathlib import Path
import sys

import pandas as pd


LEADS = (24, 48, 72)
FIELDS = ("issue_utc", "target_utc", "orbit", "lead_hours", "truth_kms", "source_ar_kms")
EXPECTED = {"solo": ((443, 381), (443, 379), (443, 375)),
            "psp": ((268, 224), (264, 208), (261, 200))}
MISSIONS = ("solo", "psp")
KIT_REGISTRY_SHA256 = "d2a70b64d3cc59f2b371c4ef42af1bdddba33fa15a2039509c9927a7183bf9da"
LEGACY_D3_PAIRS_SHA256 = "b2c815c54784152099f59cd6098b59573845ee7bfee2fb565c8873aa08e1ce64"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_kit(kit):
    registry = kit / "SHA256SUMS"
    if digest(registry) != KIT_REGISTRY_SHA256:
        raise ValueError("Expected the unmodified public v1.1.0 kit")
    for line in registry.read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        if digest(kit / name) != expected:
            raise ValueError(f"Registered release file changed: {name}")


def verify_sources(data, core, read_input):
    expected = json.loads((core / "results/receipts.json").read_bytes())["files"]
    vectors = json.loads((core / "vector_hashes.json").read_bytes())
    for role, registered in expected.items():
        payload, receipt = read_input(data, role)
        if receipt["sha256"] == registered["sha256"]:
            continue
        if role in vectors:
            table = json.loads(payload)["result"].split("$$SOE")[1].split("$$EOE")[0]
            if sha256(table.encode()).hexdigest() == vectors[role]:
                continue
        raise ValueError(f"Archive content differs from the registered release: {role}")


def utc(time):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ")


def forecast_rows(observation, roster, orbit_ends, partition, lead):
    selected = roster[(roster.split == partition) & (roster.state == "ready")]
    horizon = pd.Timedelta(hours=lead)
    hour = pd.Timedelta(hours=1)
    for row in selected.itertuples(index=False):
        issue = pd.Timestamp(row.issue)
        target = issue + horizon
        if target + hour <= orbit_ends[row.orbit]:
            speed = observation.get(target)
            if speed is not None and not pd.notna(speed):
                speed = None
            yield issue, target, row.orbit, Decimal(str(row.last)), Decimal(str(speed)) if speed is not None else None


def fit_ar(rows):
    """Exact arithmetic for one standardized ridge covariate and orbit weights."""
    known = [row for row in rows if row[-1] is not None]
    counts = {}
    for _, _, orbit, _, _ in known:
        counts[orbit] = counts.get(orbit, 0) + 1
    data = [(last, target, Decimal(1) / (counts[orbit] * len(counts)))
            for _, _, orbit, last, target in known]
    mean_x = sum(weight * last for last, _, weight in data)
    mean_y = sum(weight * truth for _, truth, weight in data)
    variance = sum(weight * (last - mean_x) ** 2 for last, _, weight in data)
    covariance = sum(weight * (last - mean_x) * (truth - mean_y) for last, truth, weight in data)
    if variance <= 0:
        raise ValueError("Insufficient source-only AR training support")
    slope = covariance / (variance * Decimal("1.01"))
    return lambda last: mean_y + slope * (last - mean_x)


def make(args):
    kit = args.kit.resolve()
    verify_kit(kit)
    core = kit / "c5" / "core"
    sys.path.insert(0, str(core))
    from build import CUT, prepare, read_input
    from forecast import make as make_default_roster

    verify_sources(args.data, core, read_input)
    panel = args.run / "c5" / "base" / "daily_pairs.csv"
    if digest(panel) != LEGACY_D3_PAIRS_SHA256:
        raise ValueError("Expected the canonical public v1.1.0 D3 replay reference")
    with panel.open(encoding="utf-8", newline="") as handle:
        original = {(row["mission"], row["issue"].replace("+00:00", "Z")): row for row in csv.DictReader(handle)}
    histories = {}
    for mission in MISSIONS:
        hourly, metadata = prepare(args.data, mission)
        roster, _ = make_default_roster(args.data, mission)
        histories[mission] = (hourly.vr, roster, {orbit["id"]: orbit["end"] for orbit in metadata["orbits"]})

    outputs = {}
    for mission, source in (("solo", "psp"), ("psp", "solo")):
        rows = []
        with (kit / "origins" / f"c5-{mission}.csv").open(encoding="utf-8", newline="") as handle:
            template = {(row["issue_utc"], row["target_utc"]) for row in csv.DictReader(handle)}
        with localcontext() as ctx:
            ctx.prec = 50
            for lead, count in zip(LEADS, EXPECTED[mission]):
                train = list(forecast_rows(*histories[source], "train", lead))
                if any(target + pd.Timedelta(hours=1) > CUT for _, target, *_ in train):
                    raise ValueError("Source-only training crossed its registered cutoff")
                fit = fit_ar(train)
                test = list(forecast_rows(*histories[mission], "test", lead))
                if (len(test), sum(row[-1] is not None for row in test)) != count:
                    raise ValueError(f"Unexpected orbit or target-hour coverage for {mission} +{lead}h")
                if lead == 24 and {(utc(row[0]), utc(row[1])) for row in test} != template:
                    raise ValueError("The +24 h roster differs from the public release")
                for issue, target, orbit, last, truth in test:
                    old = original[(mission, utc(issue))]
                    if old["orbit"] != orbit:
                        raise ValueError("Original test orbit differs")
                    ar = fit(last)
                    if lead == 24:
                        old_truth = Decimal(old["truth"]) if old["truth"] else None
                        fixed_ar = Decimal(old["ar"])
                        if truth != old_truth or abs(ar - fixed_ar) > Decimal("1e-9"):
                            raise ValueError("The +24 h verify/reference check failed")
                        ar = fixed_ar
                    rows.append((utc(issue), utc(target), orbit, lead, "" if truth is None else str(truth), f"{ar:.10f}"))
        outputs[mission] = sorted(rows)
    args.out.mkdir(exist_ok=False, parents=True)
    for mission, rows in outputs.items():
        path = args.out / f"d3-{mission}.csv"
        with path.open("x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(FIELDS)
            writer.writerows(rows)
        with (args.out / f"d3-{mission}-origins.csv").open("x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(("issue_utc", "target_utc", "prediction"))
            writer.writerows((issue, target, "") for issue, target, *_ in rows)
        print(f"{path.name} {len(rows)} {digest(path)}")


def main():
    cli = ArgumentParser(description=__doc__)
    for flag in ("kit", "run", "data", "out"):
        cli.add_argument(f"--{flag}", type=Path, required=True)
    args = cli.parse_args()
    try:
        make(args)
    except (ValueError, OSError, KeyError, csv.Error) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
