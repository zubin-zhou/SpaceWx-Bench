# Six tasks, three ways to use the benchmark

For the first model run [download the starter kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Start.zip) and see the [task guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/START.md). Use **python -m spacewx demo D5 --out trial** in the extracted starter folder. The detailed study below retains its own commands.

[Run the offline model](README.md) · [Paper and replication](../../docs/REPRODUCE.md) · [Task keys and clocks](../support/benchmark/update-tasks.json)

Pick a question before downloading observations. A new submission needs the correct calendar and fields. Historical recomputation can use frozen losses. Refitting a learner can require provider files of an exact vintage. The rows below identify representative routes, not a single interchangeable split.

| Task and quantity | Replay an existing comparison | Supply a forecast | Rebuild or refit |
|---|---|---|---|
| D1 · magnetic field magnitude, nT | [Wind history](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/wind-history/README.md) | [Scalar CSV](../support/reproduce/CALENDAR.md#submit-a-forecast) | [Fold training](../support/examples/fit/README.md) on the corresponding Wind dates. Images require separate provenance. |
| D2 · storm probabilities, Dst and Kp | [Paired event losses](RESULTS.md#two-definitions-of-a-storm) | [Annual input views](../updates/refresh/README.md) or [Kp with D4](README.md) | Version constraints and [seven services](../updates/models/README.md). Original hourly OMNI2 required. |
| D3 · spacecraft wind speed, km/s | [Mission transfer](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/time-transfer/README.md) | [Both directions](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/access/README.md) | [Scalar folds](../support/examples/fit/README.md). Retain coverage masks and destination-specific verification. |
| D4 · three-hour Kp and daily maxima | [Bulletin clocks](../kp/protocol.md) | [D4 submission](../support/reproduce/bulletins.py) or [D2+D4](README.md) | [Report versions](../kp/availability.md). Issued products require reconstruction, not model fitting. |
| D5 · X1+ proxy probabilities | [Flare protocol](../generalization/flare/protocol.md) | [D5 submission](../support/reproduce/bulletins.py) | [Curation](../generalization/flare/curation.md). Retain ambiguous event labels. No provider refit. |
| D6 · F10.7 solar flux, sfu | [Decision grid](RESULTS.md#shared-bulletins) | [New forecast ledger](../records/TOOL.md) | [Archives and rights](../records/RIGHTS.md). This supplement uses a fixed direction rule, no fitted parameters. |

For D4 and D5 start with [deadline commands](../support/reproduce/UPDATES.md) and use the appropriate task and product. Never convert different physical units to one pooled league table.

## Credit and scope

Retain the project name, licences, source notices, versions and credit files. MIT covers original code. Provider data retain their own terms. See [D2 providers](../updates/refresh/sources.md), [Kp and products](../../docs/UPDATE-SOURCES.md) and record archive conditions.

Credit NASA/GSFC SPDF OMNI and contributors, WDC for Geomagnetism Kyoto and contributing observatories. Do not redistribute raw Dst. The classifier uses an assumed lag on retrospective data. Credit NOAA SWPC, NCEI and IEM for forecast records and timing evidence. GFZ Helmholtz Centre for Geosciences, GFZ Data Services, Matzka et al., [Kp and derived indices](https://doi.org/10.5880/Kp.0001), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We convert Kp to thirds and derive the threshold event.

Credit SIDC, RWC Belgium, Royal Observatory of Belgium, [bulletins](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/) and [ROB Virtual Observatory Data Center](https://vo-tap.oma.be/tableinfo/sidc_f107_forecast.epn_core). Scientific use subject to provider conditions. Commercial use requires prior express permission. Retain the solar and underlying source terms in the kit. The nested record archive contains BMRS data © Elexon Limited copyright and database right 2026. Retain this notice, the [BMRS licence](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/) and the same onward requirement with every copy and adaptation. No endorsement or operational use is implied.
