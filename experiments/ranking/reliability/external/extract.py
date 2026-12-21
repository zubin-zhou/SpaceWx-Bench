from pathlib import Path
import hashlib, csv, gzip, email.utils, re, json


def main():
    records = json.loads((Path(__file__).parent/'sources/nhc.json').read_bytes())
    info = {k:(time,h) for k,time,h in records}
    keys = [r[0] for r in records]
    assert len(keys) == len(set(keys))
    meta = []
    with open("tracks.csv", "w", newline="") as g:
        w = csv.writer(g)
        w.writerow(["file", "date", "lead", "wind", "state", "n"])
        for key in keys:
            p = Path(key)
            b = p.name[0] == "b"
            assert key[:5] + ("a" if b else "b") + key[6:] in keys, key
            last,digest=info[key]
            assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
            assert last <= "2026-12-17T16:21:33+00:00"
            meta.append([key, last, hashlib.sha256(p.read_bytes()).hexdigest()])
            r = {}
            for line in gzip.open(p, "rb"):
                if (b"BEST" if b else b"OFCL") not in line:
                    continue
                z = [v.strip() for v in line.decode("latin1").split(",")]
                if z[4] != ("BEST" if b else "OFCL"):
                    continue
                if b and z[3] not in ["", "0", "00"]:
                    continue
                if not b and z[3] != "03":
                    continue
                if not z[8].isdigit() or int(z[8]) < 1:
                    continue
                if int(z[5]) not in ([0] if b else [0, 12, 24, 36, 48]):
                    continue
                if int(z[2][-2:]) % 6:
                    continue
                assert (
                    z[0].lower() + z[1] + key[:4] == p.name[1:9] and len(z[2]) == 10
                ), key
                t = (key, z[2], int(z[5]), int(z[8]), z[10] if b else "")
                r[t] = r.get(t, 0) + 1
            for t, n in sorted(r.items()):
                w.writerow(t + (n,))
    Path("nhc.json").write_text(json.dumps(meta, indent=1))
    print("verified", len(meta))


if __name__ == "__main__":
    main()
