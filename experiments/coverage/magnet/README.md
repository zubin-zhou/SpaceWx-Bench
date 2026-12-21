# Independent MagNet coverage replay

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The registered external check uses `train_a` observations through 1999 and the official `test_a` block after the June 2001 fit cutoff. On 25,266 eligible and verifiable issues, the strict-input method issued on 20,526. The paired comparison, full-roster fallback and reference coverage shift are reported separately. The observation timestamp is the clock proxy for archived solar-wind inputs. [Protocol](protocol.md) · [Verified source and version evidence](RTSW-provenance.md) · [Registered result](scores.json)

For the current Python 3.11 environment see [complementary experiments](../../support/reproduce/STUDIES.md). Use `--only magnet` for the two public downloads, local refit, primary and sensitivity score checks. No calendar run is needed in this mode.

For the original workflow use Python 3.10, install the pinned direct requirements and download `public.zip` and `private.zip` from the MagNet V1 record into the ignored `.replay/magnet` directory. Leave the original archive names intact. `prepare_panel.py` checks both published MD5 values, the pinned training-label member and the registration documents. [MagNet V1 archives](https://zenodo.org/records/8197443) · [MagNet article](https://doi.org/10.1029/2023SW003514)

From the repository root, run in a fresh environment:

```sh
python -m pip install -r experiments/magnet/requirements.txt
python -B experiments/magnet/prepare_panel.py .replay/magnet/public.zip .replay/magnet/private.zip experiments/magnet/training-label-provenance.json .replay/magnet/panel
python -B experiments/magnet/evaluate.py predict .replay/magnet/panel
python -B experiments/magnet/evaluate.py score .replay/magnet/panel
python -B experiments/magnet/check_kdd_coverage.py .replay/magnet/panel/paired.csv --key issue_utc --truth dst --reference reference --method strict
```

The prediction stage reads training labels and unlabeled test features, then freezes the prediction digest. The scoring stage checks that digest before reading held-out outcomes. The primary comparison uses 27-day resampling blocks. The prespecified sensitivity excludes the block containing the already inspected archive header. [Overlap sensitivity protocol](overlap_addendum.md) · [Dst window protocol](window_binding.md)

The public overlap addendum points to the accompanying source note. The original addendum had SHA-256 `364e5b04708976106a3eea3bff25d7a908241b56da2baab5804e827026d1e0c6`. The link substitution leaves the prespecified calendar, groups and metrics intact. The checked public file has SHA-256 `aed666a3d26377456c17c8be942b1d6c71f5368dd4a24af21c9c85332ef6ba5e`. Its digest is recorded in `prepare_panel.py`.
