# Offline AIA channel comparison

[Section 4.3 and Appendix F.4](../paper/SpaceWx-Bench-KDD-2027-preview.pdf#page=5) ask whether using only one channel of a frozen solar encoder hides useful information. We used definitive [SDO/AIA synoptic images](https://jsoc1.stanford.edu/data/aia/synoptic/README.html). Every selected file was processed after the forecast deadline. The comparison measures sensitivity to channel choice on a historical sample. It does not measure performance at issue time.

## Run the offline comparison

Download the [AIA ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-AIA.zip), extract it and enter AIA/. Run `python audit.py` for a standard-library check of the manifest and the reported arithmetic. This does not rerun the experiment.

For a full refit, use Python 3.10 or 3.11 and one GPU. Budget about 110 GB of private storage. Read the [SDO rules](https://sdo.gsfc.nasa.gov/data/rules.php) and [model terms](https://huggingface.co/joseph-gallego/SDOFMv2). Install the appropriate PyTorch and torchvision build for your GPU. Save the [base checkpoint](https://huggingface.co/joseph-gallego/SDOFMv2/resolve/3fddfbb1f4aa921b563ee79e97e1d5ba5b7a808b/sdofmv2-mae-aia-base.ckpt) as `weights/aia.ckpt`.

~~~sh
python -m pip install -r requirements-source.txt
python download.py
python preprocess.py
python encode.py weights
python run.py results --cuda
~~~

The download reads 18,072 FITS files from JSOC. It verifies SHA-256 for every file, including files already in raw/. Rerun the same command to resume a partial download. Preprocessing and feature extraction use the frozen list of accepted frames. They do not repeat the search over missing or rejected slots. Keep the generated files private. Use clean tile and feature directories for an independent run.

Use --cuda for the A10 reference or omit it for the original Hygon K100_AI reference. Each uses rtol 1e-7 and atol 1e-8. All selected penalties must match. We also require agreement with the paper within 0.0001 sfu, the same decisions at 0.05 and identical raw and Holm probabilities for nine versus one band at the 28-day block length. On the A10, two secondary raw probabilities under fixed penalties differed from the Hygon results by two bootstrap steps (2/4,001). The runner reports these differences. Other devices may fail strict numerical checks.

The CPU runner verifies the input hashes, frame records and processing dates before fitting. It selects ridge penalties on validation data, recomputes the predictions and checks the main contrasts against reference values. Look for `results/verified.txt`. The folders `separate`, `joint` and `fixed` contain the selected penalties, forecasts and scores. In each scores.json, change is the comparator MAE minus nine-band MAE. A positive change favors nine bands. For the error increases reported in Appendix F.4, negate the change and reverse and negate the interval endpoints.

## Which dates enter the comparison?

We used the D6 dates in the [Images kit](../kits/SpaceWx-Bench-Images.zip) to define the search calendar. SUVI pixel values play no role in this comparison. Starting at 22:02 UTC, we tried two-minute slots through 22:40 in order. We required all nine bands at the same nominal slot. The first slot supplied 1,987 sets and subsequent checks recovered another 21, including retries at the initial slot.

| Split | Candidate dates | Complete sets |
|---|---:|---:|
| Train | 389 | 387 |
| Validation | 662 | 659 |
| Test | 970 | 962 |

We required a zero quality flag, positive exposure below 60 seconds, more than 95% finite pixels per band, nonconstant transformed images and an exposure ending before 22:45 UTC. We allowed at most 120 seconds between observation times. The maximum observed spread was 18.793 seconds. The 22:45 cut applies to observation time only.

After requiring a current flux measurement, the 21-, 45- and 69-hour fits used 378, 377 and 376 training rows and 649, 649 and 650 validation rows. Of the 981 common dates in the radio flux replay, 946 had eligible SUVI inputs and current flux. Of these, 939 had complete AIA sets. We scored only those 939 dates at all three leads. Table 26 includes fallbacks on the original 981 dates. Scores from those two samples cannot be compared directly.

## How were forecasts fitted?

We used the frozen [SDOFMv2 AIA encoder](https://huggingface.co/joseph-gallego/SDOFMv2) with a single frame. Its checkpoint SHA-256 is `e19f4cc8c626d766a3cc4c8f457e945a7026714a365d5ed31c1fae649f1505ef`. Input order in angstroms was 131, 1600, 1700, 171, 193, 211, 304, 335, 94. We kept 193 alone, 94/131/193 together or all nine bands. The same 193 image appears in all three conditions.

1. Average each 2 by 2 cell of the 1024 by 1024 image, replace missing values with zero, clip negative intensities to zero, divide by exposure time and apply log1p. Standardize each band using training images alone. Set unused bands to zero after standardization.
2. Average the 1,024 final patch tokens, excluding the class token. Keep the 768 features fixed. Fit the same scalar and image corrections as in the [single-band checks](REPLAY-MAP.md#supplementary-results) on the matched sample.
3. For each lead, regress the residual of the linear forecast from 27 days of flux history on standardized history alone or on history and image features. Scale each block to unit mean squared norm on training rows. Select the ridge penalty by validation mean absolute error (MAE) over powers of ten from 0.0001 to 100, with the squared error averaged over training rows.

## What changes with the penalty?

MAE is in solar flux units. Each lead receives equal weight. The first table uses a separate validation choice for every input set and lead.

| Inputs | 21 h | 45 h | 69 h | Mean |
|---|---:|---:|---:|---:|
| Direct27 | 6.83120 | 9.80700 | 12.73828 | 9.79216 |
| Scalar correction | 6.81670 | 9.77625 | 12.68333 | 9.75876 |
| History and one band | 6.81190 | 9.76132 | 12.65869 | 9.74397 |
| History and three bands | 6.81874 | 9.77648 | 12.69254 | 9.76259 |
| History and nine bands | 6.89471 | 9.77863 | 12.69263 | 9.78866 |

The primary nine-minus-one difference was +0.0447 [0.0122, 0.0764]. The difference from the scalar correction was +0.0299 [−0.0101, 0.0700]. We paired absolute errors by issue date, averaged across leads and drew 4,000 circular block samples of 28 calendar days, keeping gaps. Intervals are pointwise 95% percentiles. Holm adjustment across six pooled contrasts gave p = 0.030 for nine versus one. The other comparators were three bands, the scalar correction, Direct27, simple image summaries and the previous 28 days of image corrections.

Two exploratory checks used shared penalties. With the sum of the three validation MAEs minimized separately at each lead, the penalties were 0.1, 1 and 1. At 21 hours the one-band penalty fell from 1 to 0.1 and its MAE rose to 7.23299. Its three-lead mean rose to 9.88433. The nine-band forecast stayed fixed. With all penalties fixed at 1, the nine-minus-one difference was +0.0202 [−0.0018, 0.0431]. Channel rankings therefore depend on the fitted regression. These tests do not establish that zero filling is harmless or that end-to-end training would give the same result.

## Verification scope

The kit supplies the scalar histories, Direct27 residuals, evaluation dates and frame hashes. Generate all image summaries and embeddings locally. Table 26 uses a separate single-band SUVI experiment in the [Checks kit](../kits/SpaceWx-Bench-Checks.zip).
