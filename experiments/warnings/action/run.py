"""Offline study replay. Use a new output directory. See README.md."""

import argparse
import json
import os
import platform
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
for v in (
    "MKL_NUM_THREADS",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "BLIS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[v] = "1"
import challenge
import choose
import collector
import cost
import fit
import impact
import links
import numpy
import sensitivity
import ten
import third
import threadpoolctl
import verify_channels
import verify_effect
import verify_fit
import verify_prices
import verify_selection
from common import audit_inputs, digest, need, save, sha, write


def verify_inputs(data):
    audit_inputs(data)
    for name, code in (
        ("CLOCKS.md", "f9db5e18866ef97931719d6df3a457739086b52826b56688d6cc26c70f08e752"),
        ("CONTROLS.md", "c2b49e6988ac3d0a691e23d07a24a63288e375447b9a8f0db672a62ef2b8e6f5"),
        ("THIRD.md", "023ba8a3513048f1c41f15cdb0678accec65e68790644abc4638e72fbb6546a4"),
        ("ERRATUM.md", "f5dd5630be7583fa94cdf0aea639602237662c789ff33d60566399d3473d2db2"),
        ("LINKS.md", "a339c90d5d7a7d1d50a5973b35693dceadb5ceabf50d887f02c9ec7f657a53c6"),
    ):
        need(digest(HERE / name) == code, name)
    need(
        digest(data / "duration.json")
        == "27ce5ac1d7bb0b8471bb57ca3b96a8877a1b85f2d42e06750bebe8396123904c",
        "Witness inventory",
    )
    if (HERE / "data.json").exists():
        for f, code in json.loads((HERE / "data.json").read_bytes()).items():
            need(Path(f).name == f and digest(data / f) == code, "Input " + f)


def run(data, out):
    verify_inputs(data)
    out.mkdir(parents=True, exist_ok=False)
    forecasts = out / "forecasts"
    select = out / "choices"
    results = out / "results"
    fit.train(data, forecasts)
    choose.choose(data, forecasts, select)
    print("Choices frozen", digest(select / "frozen.json"), flush=True)
    cost.loss(data, select, results)
    cost.service(data, forecasts, select, results)
    tab = impact.panels(data, forecasts)
    impact.service(data, forecasts, tab, results)
    impact.sensitivity(tab, results)
    ten.evaluate(data, forecasts, results)
    ten.linear(data, tab, results)
    links.roster(tab, results)
    links.clock_effect(data, forecasts, results)
    collector.coverage(data, tab, results)
    collector.channels(data, results)
    collector.clock_changes(forecasts, results)
    third.compare(data, results)
    print("Costs, block bands and clocks computed", flush=True)
    audit = {}
    audit["forecast"], err = verify_fit.verify_fit(data, forecasts)
    audit["geomagnetic"] = verify_selection.geomagnetic(data, select, results)
    audit["selection"] = verify_selection.decision(data, forecasts, select, results)
    view = verify_effect.ready(data, forecasts)
    audit["switch"] = verify_effect.check_curves(view, results)
    audit["joint_witnesses"] = verify_effect.check_ten(data, view, results)
    audit["direct_digests"] = verify_effect.confirmations(data, view, results)
    audit["channels"] = verify_channels.check(data, results)
    audit["dynamic_program"] = sensitivity.anonymous(view, results)
    audit["paired_positions"] = sensitivity.geomag(data, results) + sensitivity.radio(
        view, results, write
    )
    print("Independent calculations complete", flush=True)
    audit["paired_positions"] += verify_prices.check(data, view, results)
    audit["challenge"] = challenge.run(data, forecasts, out / "participant")
    save(out / "checks.json", audit)
    hashes = {
        p.relative_to(out).as_posix(): digest(p) for p in sorted(out.rglob("*")) if p.is_file()
    }
    sig = sha(json.dumps(hashes, sort_keys=True).encode())
    receipt = dict(files=hashes, signature=sig)
    save(out / "complete.json", receipt)
    save(
        out / "environment.json",
        dict(
            platform=platform.platform(),
            python=sys.version,
            numpy=numpy.__version__,
            threads=threadpoolctl.__version__,
            max_svd_diff=err,
        ),
    )
    if (HERE / "expected.json").exists():
        expected = json.loads((HERE / "expected.json").read_bytes())
        need(
            receipt == expected,
            ("Numerical drift", [j for j, v in hashes.items() if expected["files"].get(j) != v]),
        )
    print("Verified", len(hashes), "artifacts", sig, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    need(
        sys.version_info[:2] == (3, 11)
        and numpy.__version__ == "2.2.6"
        and threadpoolctl.__version__ == "3.6.0",
        "Pinned runtime",
    )
    with threadpoolctl.threadpool_limits(limits=1):
        run(a.data, a.out)
