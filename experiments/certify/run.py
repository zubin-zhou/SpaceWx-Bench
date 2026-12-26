"""Single offline entry point. Use --help on any subcommand."""

import argparse, csv
from pathlib import Path
from replay_ids import REPLAYS, HELP
from interface import prepare, example, report, replay, validate, need, load


def main(joint=True):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for cmd in ["demo", "prepare", "example", "compare", "replay"]:
        p = subs.add_parser(cmd)
        p.add_argument("task", type=str.upper, choices=[*load, *REPLAYS, "T1", "T2", "T3"], help=HELP)
        p.add_argument("--out", required=True, type=Path, help="new output directory")
        if cmd in ["compare", "demo"]:
            p.add_argument("--per-lead", action="store_true", help="KP only, fit separate 5% allowances")
        if cmd in ["example", "compare"]:
            p.add_argument("--data", required=True, type=Path, help="prepared folder")
        if cmd == "compare":
            p.add_argument("--predictions", type=Path, help="first id,p CSV")
            group = p.add_mutually_exclusive_group()
            group.add_argument("--against", type=Path, help="second id,p CSV")
            group.add_argument("--reference", help="named built-in opponent")
        if cmd == "replay":
            p.add_argument("--report", type=Path, required=True)
    a = parser.parse_args()
    cmd, t, out = a.action, a.task, a.out
    if t in REPLAYS:
        t = REPLAYS[t].protocol
    matched = t == "T2"
    t = {"T1": "KP", "T2": "D5", "T3": "D6"}.get(t, t)
    if matched and cmd in ("compare", "demo"):
        print("R3 uses entrant-matched flare fits. D5 reproduces the broader fits.")
    if getattr(a, "per_lead", False):
        if t != "KP":
            parser.error("--per-lead applies to KP only")
        joint = False
    if cmd in ("demo", "compare"):
        print(t, "5% files, at most two runs",
              {"KP": ("joint-5" if joint else "shared-1 per lead") + ", 12h notice, continuous events, any timely hit",
               "D5": "5% negative days, any eligible update",
               "D6": "negative MAE, no alert threshold"}[t], flush=True)
    try:
        need(not out.exists(), "choose a new output directory")
        if cmd == "replay":
            import json
            print(t, "replaying", json.loads((a.report / "witnesses.json").read_bytes())["protocol"])
            return replay(t, a.report, out)
        if cmd == "prepare":
            return prepare(t, out)
        if cmd == "demo":
            data = out / "data"
            ids = prepare(t, data)
            example(t, data, out / "predictions")
            paths = [out / "predictions" / (n + ".csv") for n in ["entry", "other"]]
            for p in paths:
                validate(t, ids, p)
            report(t, paths, out / "report", joint=joint, matched=matched)
            replay(t, out / "report", out / "replay")
            return
        ids = prepare(t, a.data, verify=True)
        if cmd == "example":
            return example(t, a.data, out)
        need(
            a.predictions or not (a.against or a.reference),
            "supply --predictions first",
        )
        paths = [p for p in [a.predictions, a.against] if p]
        for p in paths:
            validate(t, ids, p)
        report(t, paths, out, a.reference, joint=joint, matched=matched)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
