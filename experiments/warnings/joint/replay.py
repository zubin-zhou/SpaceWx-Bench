"""Check the simultaneous timing results or run the complete follow-up offline."""

import argparse
import json
import os
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    for option in (
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[option] = "1"

import challenge
import panels
from archive import HERE, LOCK, Archive, digest, need, save


def load(path):
    return json.loads(path.read_bytes())


def results(directory):
    return {
        p.relative_to(directory).as_posix(): digest(p)
        for p in sorted(directory.glob("**/*"))
        if p.is_file()
    }


def run(archive, out, full, compare_outputs=True):
    need(
        sys.version_info[:2] == (3, 11) and sys.implementation.name == "cpython", "Use CPython 3.11"
    )
    out.mkdir(parents=True)
    source = Archive(archive)
    # The first stage needs only the Python standard library.
    menu = panels.offers(source, out)
    block = dict(
        design=LOCK,
        certified=panels.check(source, menu, load(HERE / "certificates.json"), out),
        negative=challenge.hostile(),
        enumeration=challenge.exact(),
        causal=challenge.causal(source),
    )
    save(out / "timing.json", block)
    quick = results(out)
    need(len(block["negative"]) == 25 and block["certified"]["joint"] == 32, "Test roster")
    if full:
        import audit_extra
        import audit_fields
        import audit_timing
        import compare
        import controls
        import decisions
        import independent
        import numpy as np
        import sensitivity
        import verifiers

        need(np.__version__ == "2.2.6", "Use the locked NumPy version")
        policy = out / "calibration"
        extra = out / "additional"
        # Separate reader and output lock, without access to the scorer's label dictionary.
        first = decisions.freeze(Archive(archive), policy)
        need(
            first["decisions"]
            == "1648456b665256fbdd7f1c0e4f54a0530310db552c41ae4c4d68315312fd39cc",
            "First prediction receipt",
        )
        second = controls.freeze(Archive(archive), policy, extra)
        need(
            second["controls"]
            == "52f1c116579f7cb87ebcf83e91c4c1ba1f46d452e22a8cf21d9f5aede7a48004",
            "Follow-up prediction receipt",
        )
        forecasts, truth, series = compare.grade(source, policy, out)
        bands = compare.bands(series, out)
        variants = verifiers.study(source, forecasts, truth, out)
        expanded = controls.grade(
            forecasts, compare.load(source, policy)[1], truth, series, extra, out
        )
        other = HERE / "secondary.json"
        robustness = sensitivity.validate(source, menu, load(other), out)

        v = independent.Replica(independent.raw(archive))
        count, err = v.ridge()
        ledger = v.calibration(policy)
        losses = v.scores(out)
        need(
            v.resample(losses, out) == bands
            and audit_extra.extra_controls(v, extra, out, losses) == expanded,
            "Cross-check intervals",
        )
        fields = audit_fields.compare_fields(v, out)
        scenarios = audit_timing.audit(v, HERE / "certificates.json", out)
        limits = audit_extra.disturbances(v, other, out)
        need(
            robustness["days"] == limits["days"] and fields["ranges"] == variants["ranges"],
            "Reconstruction",
        )
        save(
            out / "independent.json",
            dict(
                rows=len(v.views),
                ridge_predictions=count,
                maximum_error=err,
                feedback_counts=ledger,
                primary_bands=bands,
                expanded_bands=expanded,
                fields=fields,
                timing=scenarios,
                two_intervals=limits,
                secondary_design=controls.SECOND,
            ),
        )
    files = results(out)
    if compare_outputs:
        expected = load(HERE / "expected.json")
        need(set(quick) == set(expected["timing"]), "Timing inventory")
        targets = expected["all" if full else "timing"]
        need(set(files) == set(targets), "Output inventory")
        for name, signature in files.items():
            need(targets[name] == signature, "Different output " + name)
    complete = dict(
        mode="full" if full else "timing",
        files=files,
        inputs={k: v[1] for k, v in source.spec.items()},
        checked=bool(compare_outputs),
    )
    save(out / "complete.json", complete)
    print(complete["mode"], len(files), "files", digest(out / "complete.json"))
    return quick, files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--inputs", type=Path, default=HERE / "inputs.zip")
    cli.add_argument("--full", action="store_true")
    args = cli.parse_args()
    run(args.inputs, args.out, args.full)
