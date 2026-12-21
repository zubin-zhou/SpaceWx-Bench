# When a historical query changes

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The [SIDC forecast table](https://vo-tap.oma.be/tableinfo/sidc_f107_forecast.epn_core) is provided by the Royal Observatory of Belgium. Source of the comparison text is [SIDC, RWC Belgium, Royal Observatory of Belgium](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/). These numeric contrasts are for scientific use under the [source terms](SOURCES.md).

## A bounded reproducibility failure

We repeated the same historical TAP query on 15 December 2026 UTC. Export 1 entered the frozen intake. Export 2 was used only for verification. These times record downloads. Neither is a publication time.

| Retrieval UTC | SHA-256 |
|---|---|
| 15:32:03 | `34b3ac60594d27b7696aeb26166651fb1c5eac9ea6d1215c98ef6d2198d76b18` |
| 16:55:51 | `1064f728a3036c003bc35a075c6bbfee27b8dec1148709122719cda4b61949d4` |

Both exports contain the same 27,624 unique granule keys spanning 9,208 forecast dates. After joining on the key, eight rows on four dates differ. Five differences affect issue timestamps and three affect predicted flux. On 27 February 2003, the archived daily text contains two groups of dated forecasts. The first and second queries each produced one vector. Values are in sfu.

| Source | 27 February | 28 February | 1 March |
|---|---:|---:|---:|
| First printed group | 110 | 114 | 118 |
| Second printed group | 112 | 117 | 125 |
| Query 1 | 112 | 117 | 118 |
| Query 2 | 110 | 114 | 125 |

Every single value in the two exports occurs in the text under its target date. Neither triple occurs as a printed group. A check on individual values could therefore pass even when the vector is wrong for either group. This is an example of lost association in an archive. It does not explain the database mechanism, identify an edition that reached a client, or measure how common this behavior will be. The printed report already failed the unique-vector rule. Both main Belgian panels use the dated bulletin and its own observation. The table only supports a retrospective agreement screen.

## Reproduction

`archives.json` gives the URL, ADQL and row cap for `pre/sidc_202609.csv`, plus the dated text queries. The table documents a possible default time of 12:30. Inferring a delivery path from that time would be unsafe. `table-proof.zip` contains the two orders as permutations of the sorted keys, a key digest, the sparse pre/post differences, 30 frozen rows on ten dates set aside for reconstruction, and the source credit. It has no independent receipt log.

1. `python -IBS quick.py fresh` checks the archived numeric witness and the five primary panels with no network.
2. An optional fresh retrieval fails on changed logical content by default. With `--restore-tap`, restoration requires the *entire* original set of distinct keys and the expected header. Only the 30 archived lines can be restored. On any remaining change the reconstructed first SHA-256 must fail and the analysis must stop. The script prints the incoming digest and how many rows were replaced. A match is recovery of the old export. It is not evidence that the server is unchanged.
3. After reconstruction `python -IBS table_versions.py raw` checks both response hashes against one complete intake plus the stored differences. It also reads the 2003 source text directly. `python -IBS rebuild.py raw new-output` additionally checks the canonical archive and event identities, reproduces the full input bundle, and tests rejection of an unrecognized schema, a duplicate and an unlisted change.

Preserve any divergent downloads under their own identities before investigation. New snapshots must not be silently substituted, relabeled as historical observations or used to retune the screens.
