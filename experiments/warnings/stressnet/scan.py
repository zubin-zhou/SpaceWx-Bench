"""Post-hoc joint sensitivity scan, independent of the polynomial compiler."""

from joint import *
import subprocess


def compress(d, vector):
    # Each input dependence fits in four consecutive report positions.
    lut = np.zeros((d.n, 16), np.int64)
    indices = np.arange(16)
    for j, ids in enumerate(d.links):
        end = max(ids, default=0)
        check(not ids or end - min(ids) < 4, "Window longer than four reports")
        code = sum((((indices >> (end - i)) & 1) << b) for b, i in enumerate(ids))
        lut[end] += vector[d.start[j] + code]
    return lut


def audit(folder, output, executable, bank):
    output.mkdir(parents=True)
    rows = []
    for t in ["2025", "2026"]:
        panels = {k: Panel(k, t, bank) for k in ORDER}
        alt = {k: Panel(k, t, bank, "alternative") for k in ORDER}
        keys = lambda r: (r["mode"], r["strategy"], r["budget"])
        configs = {
            k: {
                keys(r): r
                for r in read_rows(folder, k, "ranges")
                if r["period"] == t
                and r["percent"] == "5"
                and r["runs"] == "2"
                and r["mode"] != "calendar_gaps"
            }
            for k in ORDER
        }
        for key in configs["KP"]:
            mode, strategy, budget = key
            ds = alt if mode == "own_fallback" else panels
            d = ds["KP"]
            cap = d.n * 5 // 100
            inputs = []
            tolerances = []
            raws = []
            scale = []
            for k in ORDER:
                u = ds[k]
                check(u.names == d.names, "Universe")
                c, n = picked(configs[k][key])
                raw = u.response(n) - len(n) * u.response(c)
                raws.append(raw)
                scale.append(len(n) * SCALE)
                tolerances.append(len(n) * len(u.y) + 10)
                inputs.append(compress(u, raw))
            table = np.stack(inputs, axis=2)
            seq = [
                d.n,
                cap,
                *tolerances,
                *[int(i in d.cuts) for i in range(d.n)],
                *table.ravel().tolist(),
            ]
            ret = subprocess.run(
                [str(executable.resolve())],
                input=" ".join(map(str, seq)) + "\n",
                text=True,
                capture_output=True,
                check=True,
            )
            for rule, line in zip(["eligible", "physical"], ret.stdout.splitlines(), strict=True):
                a = list(map(int, line.split()))
                i, L, j, M = a[-4:]
                lost = list(range(i, i + L)) + list(range(j, j + M))
                check(
                    len(lost) == a[13] and runs(lost, d.cuts if rule == "physical" else ()) <= 2,
                    "Witness",
                )
                result = dict(
                    period=t,
                    mode=mode,
                    strategy=strategy,
                    budget=budget,
                    order=rule,
                    total=sum(a[:8]),
                    joint=a[7],
                    certain=a[11],
                    possible=a[12],
                    minimum=a[13] or "",
                    indices=" ".join(map(str, lost)),
                )
                for q, k in enumerate(ORDER):
                    value = int(raws[q][ds[k].indices(lost)].sum())
                    before = int(raws[q][ds[k].start].sum())
                    check(not lost or value * before < 0, "Recheck simultaneous flips")
                    result[k + "_near"] = a[8 + q]
                    result[k + "_margin"] = value / scale[q] if lost else ""
                for pattern, count in enumerate(a[:8]):
                    result["pattern_" + str(pattern)] = count
                rows.append(result)
            print(t, *key, a[7], flush=True)
    write(output / "simultaneous.csv", rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--bank", type=Path, default=HERE / "bank")
    a = p.parse_args()
    audit(a.run, a.out, a.exe, a.bank)
