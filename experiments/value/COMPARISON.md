Archived study. R2 denotes flare days and R3 denotes radio flux in the original records below. For new commands use the [current registry](../../docs/TASKS.md#commands-and-compatibility).

# What do we need to replay a missing bulletin?

[Section 2.3](../../paper/SpaceWx-Bench-KDD-2027-preview.pdf#page=3) discusses related benchmarks. The table below compares the records available for a specific experiment. Suppose the 00:30 bulletin disappears. Keep the verification calendar unchanged. Which calls lose a primary forecast or an older observation? Which backup does each service use? Does the same disturbance still receive a timely warning?

Three complementary capabilities matter.

1. A schedule or a latency rule identifies the eligible issue at each decision.
2. Reverse links identify every use of a given file, even when it serves as a backup for another call.
3. Predictions for eligible alternatives and an event definition let the evaluator rescore both services with a single missing-file list. The [notebook](../../examples/walkthrough.ipynb) reads such a list and checks both services against it.

## Reproduce the opening comparison

[Match eligible bulletin slots](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/README.md) within each scheduled call. Keep all verification events, including those with no available input. In the 2024 R1 comparison, 8,177 shared links agree in value. The two archives give the same hit count and false hours once restricted to those slots. They differ in coverage on the original calendars. The [common-slot file](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/archive/common.csv) also includes 2025 and 2026. Equal issue times alone do not guarantee equal values.

The [common-file stress test](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/archive/summary.csv) asks a different question. It keeps a single archive and removes all uses of a file together. Compare this to the [controlled backup intervention](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/archive/control.csv) before attributing a gain to recovery logic.

## Earlier controlled example

The same primary forecast and the same terminal fallback can conceal different responses to an older bulletin. Read [the paired file lists](../certify/options/tables/kp/backup_pairs.csv), selecting period 2025, key U and chain 1. This control uses per-lead calibration and values a hit at 48 false-alert hours.

* The low endpoint gives both systems 26 hits. Using bulletin age reduces false-alert hours from 1,245 to 1,221.
* The high endpoint gives the simpler system 25 hits against 24 with equal false-alert hours. The utility difference changes sign. The hit difference ranges from zero to one.

The [controlled replay](../certify/options/README.md) isolates the backup response. Use [the adapter](README.md#use-your-own-model) to score a new predictor under the standard rules, then inspect the score margins and the files that produced them.

## Resource comparison and source notes

The links below identify the paper, release or interface examined. The last column describes the extra records required for this replay given the documented example. A custom implementation could add them. This table makes no claim about every use of a platform.

| Resource and evidence | Documented capability worth retaining | What a user would still have to supply for this replay |
|---|---|---|
| [SuryaBench, Data Records and application tasks](https://www.nature.com/articles/s41597-026-06552-5) · [NASA code](https://github.com/NASA-IMPACT/SuryaBench) | SDO observations, task labels and splits for six applications, including flares and solar wind | A decision calendar for issued products and a link from each permitted edition to the calls using it. Image labels alone do not identify bulletin use. |
| [MagNet, competition objective](https://www.drivendata.org/competitions/73/noaa-magnetic-forecasting/) | Dst forecasting under operational constraints with specified real-time solar wind feeds | An inventory of product updates, service responses to missing editions and shared targets for comparing fallback policies. Operational constraints already have precedent. |
| [Leka et al., operational flare comparison](https://arxiv.org/abs/1907.02905) · [CCMC Flare Scoreboard](https://ccmc.gsfc.nasa.gov/scoreboards/flare/) | Direct comparison of operational methods and inspection of probability histories | Input provenance behind each update, the response if an input is removed and an explicit rule for merging repeat alerts. A forecast trajectory cannot identify those responses. |
| [SWORD Track 1, notes under both plots](https://csem.engin.umich.edu/SWORD/f107/) | F10.7 and Ap forecasts across sources. The site's own retrospective forecasts use the current data archive. It also shows saved issues of other providers where available. | Separate the archive used for a hindcast from the edition visible at a decision. Link the same report to the prediction it supplies today and the observation it supplies later. |
| [WeatherBench-X, forecast latency](https://weatherbench-x.readthedocs.io/en/latest/how_to/forecast_latency.html) | Select the latest accessible forecast run and adjust its lead for the query | Identify an input file reused by multiple services, include alternatives, then remove the file jointly and rescore the same targets. Latency-aware selection is prior work. |
| [ALFRED, observations by vintage](https://alfred.stlouisfed.org/help/downloaddata) · [hubData, collect_zoltar and as_of](https://hubverse-org.r-universe.dev/hubData/doc/manual.html) | Retrieve observations by historical vintage or forecast versions at a specified time in a supported backend | A forecast version and its upstream inputs are different objects. Supply the links from an input edition to every affected forecast, including backup uses. |
| [SensorFault-Bench, evaluation protocol](https://arxiv.org/abs/2605.10822) | Controlled forecasting faults and comparison of clean and fault-time rankings | Specify which archived file is removed, all calls affected, the surviving option order and paired score bounds over common admissible lists. Fault stress testing itself is established. |
| SpaceWx-Bench · [folds](../resource/registry.csv) · [links](../resource/bridge.csv) · [example](entry.py) | Seven development tasks use dated decisions and explicit information conditions. R1, R2 and R3 are linked evaluations of D7, D5 and D6. | Users supply predictions for eligible options. The scorer applies a common list, evaluates responses against fixed targets and returns replayable endpoint lists. Actual receiver timestamps and adaptive retraining are outside this release. |

## Check the released records

Keep the resource type visible. Use the following checks when reviewing an implementation. Separate evidence for the check from the ability to add it in custom code.

| Check | What constitutes evidence here | Scope |
|---|---|---|
| Which examples were scheduled? | Fold, issue, target, group and input masks, including missed calls | D1–D7, 13 splits. D1–D3 use recorded observations with simulated input lag. |
| Which edition could be used? | Compare the scheduled and printed clocks to the query. Optionally require archive modification evidence. | Product-specific. The [R1 audit](versions.py) checks the actual file identities and probabilities. Archive time is a proxy. |
| What changes when a file is lost? | Stable file identity, ordered surviving options, fixed terminal response, same removal list for both services | R1–R3 with enumerated states. A missing historical field can leave the current forecast intact on R3. |
| How often is an outcome counted? | A hit is credited once across eligible leads or updates | R1 threshold episode, R2 target day. R3 scores continuous errors on complete issues. |
| Can a ranking be checked? | Pairwise endpoints with attaining file lists. Temporal resampling is a separate analysis. | [Run a model](README.md) and inspect its report and replay. |

## Interpreting an edition audit

Observation benchmarks and operational forecast comparisons tell us how models score on defined samples. Vintage archives and latency-aware evaluation also make it possible to select a historical version. A further problem arises when one issued report provides several inputs. Removing that report can affect both the present forecast and a later predictor, and the two services may use different backups. SpaceWx-Bench records those dependencies on a shared decision calendar. This lets users compare models with matched information, measure the contribution of a forecast field and replay identical interruptions across services while counting each warning event once.

A useful test of the distinction is the [version experiment](README.md). The deliberately invalid latest-by-target join admits future information. The extra archive check changes no selected R1 call in the studied windows. Both results matter when defining which metadata must be retained. The data establish neither live receipt nor priority over every possible implementation.
