"""Fetch historical D3 spacecraft inputs. Existing inputs must pass the original checks."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from frozen_vectors import extract, BASE

HERE = Path(__file__).resolve().parent


def checksum(b):
    return hashlib.sha256(b).hexdigest()


def fetch(out, pair, vector_hash, live):
    role, reg = pair
    url = reg["url"]
    fn = out / Path(reg["file"]).name
    if urlparse(url).hostname not in {"spdf.gsfc.nasa.gov", "ssd.jpl.nasa.gov"} or not url.startswith("https://"):
        raise ValueError("Invalid domain")
    source = url
    try:
        if fn.exists():
            raw = fn.read_bytes()
            source = "existing file"
        elif role in vector_hash and not live:
            raw = extract(fn.name, vector_hash[role])
            source = BASE + fn.name
        else:
            with urlopen(url, timeout=60) as resp:
                raw = resp.read(4_000_000)
        sha = checksum(raw)
        verdict = "exact" if sha == reg["sha256"] else "changed"
        if verdict == "changed" and role in vector_hash:
            content = json.loads(raw)["result"].split("$$SOE")[1].split("$$EOE")[0]
            if checksum(content.encode("ascii")) == vector_hash[role]:
                verdict = "identical_vector_table"
        if verdict != "changed":
            if not fn.exists():
                with fn.open("xb") as f:
                    f.write(raw)
            note = dict(reg, sha256=sha, bytes=len(raw), original_sha256=reg["sha256"],
                        receipt_type=verdict, obtained_from=source)
            note.pop("retrieved_utc", None)
            (out / (role+"_receipt.json")).write_bytes((json.dumps(note, indent=2)+"\n").encode())
        return role, dict(status=verdict, sha256=sha, bytes=len(raw), obtained_from=source)
    except (OSError, ValueError, IndexError, KeyError) as error:
        return role, dict(status="failed", error=str(error), obtained_from=source)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=HERE/"public_input")
    p.add_argument("--live-horizons", action="store_true",
                   help="Ask JPL for missing ephemerides directly. Require identical historical vectors.")
    args = p.parse_args()
    out = args.data
    out.mkdir(exist_ok=True, parents=True)
    refs = json.loads((HERE/"results/receipts.json").read_bytes())["files"]
    expected = json.loads((HERE/"vector_hashes.json").read_bytes())

    def one(pair):
        return fetch(out, pair, expected, args.live_horizons)

    # Do not submit simultaneous live queries to Horizons.
    audit = dict(one((k, v)) for k, v in refs.items() if k in expected)
    with ThreadPoolExecutor(max_workers=3) as pool:
        audit.update(pool.map(one, [(k, v) for k, v in refs.items() if k not in expected]))
    (out/"fetch.json").write_bytes((json.dumps(audit, indent=2)+"\n").encode())
    print({k:v["status"] for k, v in audit.items()})
    if any(v["status"] in ("failed", "changed") for v in audit.values()):
        raise SystemExit("Unverified spacecraft inputs. Inspect fetch.json for the affected files.")


if __name__ == "__main__":
    main()
