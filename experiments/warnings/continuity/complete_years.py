"""Recover the exact 51 full years for independent raw checks without the 2026 prefix.

This path never substitutes a later input record. It extracts the archived sufficient
statistics through 2025 and checks their original hashes. All 611 rules are retained,
including the ones fitted for 2026 using earlier data.
"""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

CATALOG = Path(__file__).with_name("complete-years.json")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def build(basis, tables, out):
    hashes = json.loads(CATALOG.read_bytes())
    target = out / "forecasts/aggregate"
    scores = out / "outputs/continuity"
    out.mkdir(exist_ok=False, parents=True)
    target.mkdir(parents=True)
    scores.mkdir(parents=True)
    summary = json.loads((basis / "summary.json").read_bytes())
    need(
        summary["first"] == 1975 and summary["last"] == 2026,
        "Expected the complete replay including the partial year",
    )

    def write(folder, name, data):
        p = folder / name
        need(
            sha256(data).hexdigest() == hashes.pop(p.relative_to(out).as_posix()),
            "Unexpected full-year digest for " + name,
        )
        with p.open("xb") as f:
            f.write(data)

    for name in ("blocks.csv", "horizons.csv", "annual_leads.csv", "contrasts.csv", "services.csv"):
        forecasts = name in ("blocks.csv", "horizons.csv")
        b = ((basis if forecasts else tables) / name).read_bytes()
        lines = b.splitlines(keepends=True)
        need(lines[0].split(b",", 1)[0] == (b"year" if forecasts else b"period"), "Year field")
        selected = [v for v in lines if not v.startswith(b"2026,")]
        need(1 < len(selected) < len(lines), "Expected a separate 2026 panel")
        data = b"".join(selected)
        write(target if forecasts else scores, name, data)
        if forecasts:
            need(summary["files"][name] == sha256(b).hexdigest(), "Input mismatch")
            summary["files"][name] = sha256(data).hexdigest()
            summary[Path(name).stem] = len(selected) - 1
    for name in ("policy.json", "weights.csv"):
        write(target, name, (basis / name).read_bytes())
    summary["last"] = 2025
    summary["verifications"].pop("data-2026")
    write(target, "summary.json", (json.dumps(summary, indent=2) + "\n").encode())
    need(not hashes, "Unused historical file")
    print("Verified the archived 1975-2025 rows. No raw 2026 check requested.")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("basis", "tables", "out"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    build(a.basis, a.tables, a.out)
