"""Rebuild the seven analyses from pinned research caches with weights or a full refit.
No network operations. Keep the working directory private because it contains inputs.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from acquire import save, read, sha, need


def command_plan(out, a):
    fit = out / "fits"
    core = fit / "main"
    added = fit / "stress"
    paired = fit / "paired"
    data = out / "data"
    clocks = out / "clocks.json"
    cached = out / "magnet-hours"
    history = out / "masked"
    simulation = out / "extra-forecasts"
    trees = out / "tree-transfer"
    linear = out / "linear-transfer"
    network = out / "attention-transfer"
    checks = out / "audit"
    folders = {k: (getattr(a, k) or a.cache) for k in ("early", "middle", "late", "extra")}
    magnet = a.magnet or a.cache
    raw = [v for key, r in folders.items() for v in ("--" + key, r.resolve())]
    devices = ["--device", a.device] + (["--pci", a.pci] if a.pci else [])
    earlier = ["--data", data / "panel", "--tabular", core]
    head = ["--network", core, "--tabular", core]
    archive = ["--fitted", added, "--data", data / "panel"]
    action = [*earlier, "--network", core, "--paired", paired, "--hours", cached]
    audit = ["--clocks", clocks]

    def job(label, file, *args, target, torch=False):
        return (label, file, [*args, "--out", target], torch)

    yield job("calendar", "windows", *raw, target=clocks)
    yield job("inputs", "audit_data", *raw, *audit, target=checks / "data.json")
    if a.weights:
        yield job("restore", "restore", *raw, "--weights", a.weights, target=fit)
    else:
        yield job("trees", "tabular", *raw, target=core / "fitted")
        for seed in (11, 37, 71):
            yield job(
                f"base{seed}",
                "attention",
                *raw,
                *devices,
                "--seed",
                str(seed),
                target=core / f"trained{seed}",
                torch=True,
            )
        yield job("stress", "learn_mask", *raw, target=added)
        for learner in ("linear", "attention"):
            neural = learner == "attention"
            yield job(
                "paired-" + learner,
                "train_paired",
                *raw,
                "--fitted",
                added,
                "--learner",
                learner,
                *(devices if neural else []),
                target=paired,
                torch=neural,
            )

    yield job("panel", "aggregate", *raw, *head, target=data / "panel")
    yield ("decisions", "acquire", ["fit", data / "panel", data / "policy"], False)
    yield job("historical", "masks", *raw, "--tabular", core, target=history)
    yield job(
        "events",
        "diagnose",
        *raw,
        *earlier,
        "--network",
        core,
        "--masked",
        history,
        target=data / "diagnostics",
    )
    yield job("intervention", "shock", "infer", *raw, *archive, target=simulation)
    yield job(
        "intervention-scores",
        "shock",
        "score",
        *raw,
        *archive,
        "--forecasts",
        simulation,
        "--masked",
        history,
        "--tabular",
        core,
        target=data / "resilience",
    )
    yield job(
        "transfer", "relay", *raw, *archive, "--tabular", core, "--magnet", magnet, target=trees
    )
    yield job("transfer-scores", "segments", *raw, "--forecasts", trees, target=data / "transfer")
    yield job("hours", "apply_paired", "cache", *raw, "--magnet", magnet, target=cached)
    yield job("apply-linear", "apply_paired", "linear", *raw, *action, target=linear)
    if a.weights:
        yield job(
            "apply-attention",
            "apply_frozen",
            *raw,
            "--weights",
            a.weights,
            "--hours",
            cached,
            "--fits",
            fit,
            target=network,
        )
    else:
        yield job(
            "apply-attention",
            "apply_paired",
            "attention",
            *raw,
            *action,
            *devices,
            target=network,
            torch=True,
        )
    yield job(
        "families",
        "ensemble",
        *raw,
        "--forecasts",
        trees,
        "--linear",
        linear,
        "--neural",
        network,
        target=data / "families",
    )
    if a.audit:
        for name in ("tabular", "attention"):
            yield job(
                "check-" + name,
                "audit_weights",
                *raw,
                *audit,
                "--root",
                core,
                "--models",
                name,
                target=checks / (name + ".json"),
            )
        yield job(
            "check-scores",
            "audit_results",
            *raw,
            *audit,
            *head,
            "--data",
            data / "panel",
            "--tabular-checks",
            checks / "tabular.json",
            "--network-checks",
            checks / "attention.json",
            target=checks / "panel.json",
        )
        yield job(
            "check-diagnostics",
            "audit_diagnostics",
            *raw,
            *audit,
            *head,
            "--data",
            data / "panel",
            "--masked",
            history,
            "--statistics",
            data / "diagnostics",
            target=checks / "diagnostics.json",
        )
        yield job(
            "check-stress",
            "audit_resilience",
            *raw,
            *audit,
            "--fitted",
            added,
            "--forecasts",
            simulation,
            "--masked",
            history,
            "--tabular",
            core,
            "--results",
            data / "resilience",
            target=checks / "resilience.json",
        )
        yield job(
            "check-transfer",
            "audit_transfer",
            *raw,
            *audit,
            "--magnet",
            magnet,
            "--forecasts",
            trees,
            "--tabular",
            core,
            "--fitted",
            added,
            "--results",
            data / "transfer",
            target=checks / "transfer.json",
        )
        yield job(
            "check-families",
            "audit_families",
            *raw,
            *audit,
            *head,
            "--magnet",
            magnet,
            "--fitted",
            added,
            "--prior",
            data / "transfer",
            "--paired",
            paired,
            "--linear",
            linear,
            "--neural",
            network,
            "--results",
            data / "families",
            target=checks / "families.json",
        )


def plan_id(steps):
    return hashlib.sha256(json.dumps(steps, default=str, sort_keys=True).encode("utf8")).hexdigest()


def start(a):
    out = a.out.resolve()
    need(a.fit or (a.device == "cpu" and not a.pci and not a.torch_bin), "Weight replay uses CPU")
    need(a.device == "cuda" or a.pci is None, "PCI check")
    need(out != ROOT and not out.is_relative_to(ROOT / "data"), "Write to a new folder")
    jobs = list(command_plan(out, a))
    out.mkdir(exist_ok=a.resume, parents=True)
    for tag in ("audit", "receipts", "logs"):
        (out / tag).mkdir(exist_ok=a.resume)
    inputs = {
        p.name: sha(p)
        for p in ROOT.iterdir()
        if p.is_file() and p.suffix in (".py", ".json", ".md")
    }
    identity = dict(
        version=inputs, mode="fit" if a.fit else "parameters", steps=plan_id(jobs), device=a.device
    )
    if (out / "study.json").exists():
        need(a.resume and read(out / "study.json") == identity, "Different study or code")
    else:
        save(out / "study.json", identity)
    for i, (label, name, args, torch) in enumerate(jobs, 1):
        state = out / "receipts" / (label + ".json")
        if a.resume and state.exists():
            info = read(state)
            need(
                info["study"] == sha(out / "study.json")
                and info["name"] == name
                and info["status"] == 0,
                "Different stage",
            )
            print("Already done", label, flush=True)
            continue
        clock = time.monotonic()
        program = a.torch_bin if torch and a.torch_bin else sys.executable
        print(f"[{i}/{len(jobs)}]", label, flush=True)
        log = out / "logs" / (label + ".log")
        env = dict(
            os.environ,
            OMP_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            NUMEXPR_NUM_THREADS="1",
            PYTHONDONTWRITEBYTECODE="1",
        )
        with log.open("ab") as f:
            code = subprocess.run(
                [str(program), "-B", str(ROOT / (name + ".py")), *map(str, args)],
                stdout=f,
                stderr=subprocess.STDOUT,
                env=env,
            ).returncode
        if code:
            print(log.read_bytes()[-1900:].decode("utf8", "replace"), file=sys.stderr)
            raise RuntimeError(f"Failed {label}, see {log}")
        save(
            state,
            dict(
                study=sha(out / "study.json"),
                status=code,
                name=name,
                elapsed=round(time.monotonic() - clock, 2),
                utc=datetime.now(timezone.utc).isoformat(),
                log=sha(log),
            ),
        )
    from replay import execute

    execute(out / "summary", freeze=False, alternate=out / "data")
    from fidelity import compare

    compare(ROOT / "data", out / "data", out / "fidelity.json", pretrained=a.weights is not None)
    print("Study complete", out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--cache", type=Path, required=True)
    for k in ("early", "middle", "late", "extra", "magnet"):
        p.add_argument("--" + k, type=Path)
    q = p.add_mutually_exclusive_group(required=True)
    q.add_argument("--fit", action="store_true")
    q.add_argument("--weights", type=Path)
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--pci")
    p.add_argument(
        "--torch-bin",
        type=Path,
        help="Optional second interpreter for network fitting and inference",
    )
    p.add_argument("--audit", action="store_true", help="Also repeat all original-level checks")
    p.add_argument(
        "--resume", action="store_true", help="Continue a trusted run at the first incomplete stage"
    )
    start(p.parse_args())
