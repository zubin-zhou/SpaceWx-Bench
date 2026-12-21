"""Cross-check the online reference replay and both complete mask runs."""
import argparse
import csv
import hashlib
import json
import platform
from pathlib import Path


def hash_file(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def load(file):
    return json.loads(file.read_bytes())


def verify(condition, reason):
    if not condition:
        raise ValueError(reason)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("first","second","online","out"):
        p.add_argument("--"+field,required=True,type=Path)
    args=p.parse_args()
    checksums = {}
    for name in ["mask_report.json","mask_results.csv"]:
        checksums[name] = hash_file(args.second/name)
        verify(checksums[name]==hash_file(args.first/name),"Independent output mismatch: "+name)
    receipt=load(args.online/"receipt.json")
    verify(receipt["stage"]=="complete" and not receipt.get("errors"),"Public source replay incomplete")
    verify(load(args.online/"replay/checks.json")["passed"],"Main table acceptance")
    report=load(args.second/"mask_report.json")
    csv_rows=list(csv.DictReader((args.second/"mask_results.csv").open(encoding="utf8")))
    verify(len(csv_rows)==40,"Scored model/mask rows")
    for task in ["c1","c2"]:
        result=report["tasks"][task]
        n, k = result["eligible"], result["real_kept"]
        for cells in ("year_cells","matched_cells"):
            verify(sum(c["kept"] for c in result[cells]) == k,"Kept stratum size")
            verify(sum(c["eligible"] for c in result[cells]) == n,"Full stratum size")
        verify(sum(result["activity_counts"].values())==n,"Activity counts")
        for group in result["simulated"].values():
            verify(group["draws"]==4000 and len(group["methods"])==4,"Draw count")
            for method in group["methods"].values():
                verify(abs(sum(method["rank_frequencies"].values())-1)<1e-12,"Ranks")
        scalar=result["actual"][result["registered_anchor"]]
        verify(abs(scalar["actual"]-scalar["full"]-scalar["effect"])<1e-12,"Signed effect")
    result={"status":"verified", "protocol_sha256":report["protocol_sha256"],
            "code_sha256":report["code_sha256"], "kit_manifest_sha256":report["kit_manifest_sha256"],
            "source_receipt_sha256":hash_file(args.online/"receipt.json"),
            "main_table_sha256":hash_file(args.online/"replay/main.csv"),
            "output_sha256":checksums,"complete_methods_per_task":4,"draws_per_task_scheme":4000,
            "total_mask_realizations":32000,"scored_model_by_mask_rows":len(csv_rows),
            "two_independent_output_files_identical":True,
            "data_mode":"first run used the earlier registered references and new official data; second run used the online reconstruction of both references, the newly installed environment and new official data",
            "python":platform.python_version()}
    with args.out.open("x",encoding="utf8",newline="") as stream:
        stream.write(json.dumps(result,indent=2)+"\n")
    print(result["status"],result["total_mask_realizations"])

if __name__ == "__main__":
    main()
