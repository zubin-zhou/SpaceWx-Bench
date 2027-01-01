# AlphaSolar-Bench R2 public evaluator

Release candidate `r2-public-eval-20261210`. C1 forecasts native Wind total magnetic field strength 72 hours ahead on 491 origins. C2 forecasts Kyoto Dst 24 hours ahead on 8,055 origins with target hours through December 2025. These are frozen historical archive replays. The manifest supplies the UTC issue, verifying hour, test fold, and coverage strata. Source versions are checked by SHA-256.

## Build the references

Use the pinned `requirements-c1.txt` in a fresh Python 3.9 environment and `requirements-c2.txt` in a fresh Python 3.11 environment. In the commands below, `PYTHON39` and `PYTHON311` stand for those environments' Python executables. Create local `runs/` and run from the unpacked package.

    PYTHON39 -B fetch_public.py --scope public-subset --manifest public_manifest.zip --work public_downloads
    PYTHON39 -B rebuild_public_subset.py --task c1 --manifest public_manifest.zip --candidate toolkit --source public_downloads/exact --expected reports/c1.json --out runs/c1_rebuild.json --reference-out runs/c1_reference.npz
    PYTHON311 -B rebuild_public_subset.py --task c2 --manifest public_manifest.zip --candidate toolkit --source public_downloads/exact --expected reports/c2.json --out runs/c2_rebuild.json --reference-out runs/c2_reference.npz

The evaluator checks each local reference against the registered issue, verifying-label, and baseline-prediction hashes. The exact-reference build has been validated with the pinned dependencies on x64 Windows. The reference packets contain locally reconstructed verifying values. Keep them in the run directory and use official downloads to reproduce them.

## Score a new prediction file

Submit one task per UTF-8 CSV. `target_utc` is the verifying hour's start. Use the registered UTC times with a terminal `Z` and express each forecast in nT.

    issue_utc,target_utc,prediction_nt

    PYTHON39 -B score_submission.py --task c1 --manifest public_manifest.zip --reference runs/c1_reference.npz --submission my_c1_predictions.csv --out runs/my_c1_scores.json

Use `--task c2` and its reference for a C2 file. Add `--require-full` for full-cohort evaluation. By default, a submission may cover a subset of registered origins. Omit missing predictions; each submitted prediction must be finite. The evaluator checks uniqueness, public-roster membership, and the exact verifying hour. The report records eligible and submitted support by year and wind-speed bin, solar rotations, associated Dst episodes, and the number of missing origins. All paired RMSE differences are submission minus baseline on the submission's own registered origins. It also reports the full-cohort registered baseline as a separate reference. Calendar-block intervals follow the R2 procedure. Intervals are left empty when fewer than two calendar blocks are occupied. Paired scores for methods with different supports require rescoring on their intersection.

## Verify the interface

This separate example uses the mean of the six most recent replay-ready hours and reads its features directly from the official downloads. Generate both CSVs, then run the automated acceptance checks.

    PYTHON39 -B examples/lag_window_mean.py --task c1 --manifest public_manifest.zip --candidate toolkit --source public_downloads/exact --out runs/c1_example.csv
    PYTHON311 -B examples/lag_window_mean.py --task c2 --manifest public_manifest.zip --candidate toolkit --source public_downloads/exact --out runs/c2_example.csv
    PYTHON39 -B verify_submissions.py --manifest public_manifest.zip --inputs runs --out smoke

The package includes code, data-source manifests, frozen memberships and aggregate verification reports. The existing complete R2 score replay and its additional model arms use a separate frozen-prediction packet. See `DATA_SOURCES.md` for citations, access details, and release conditions.
