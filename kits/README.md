# Downloads

**[Download the offline starter ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip)** for the paper's main event comparison, custom models and input checks. This single download includes the records for D4–D7, the CLI, examples and the scoring code.

Extract the whole ZIP to a short path. In the folder containing `wxbench.py`, use Python 3.11.

~~~sh
python wxbench.py doctor
python wxbench.py coverage
~~~

The first command checks the extracted files. The second should show 29 and 38 storms covered from 63 timely interval hits each. See [the walkthrough](../START-HERE.md) for model submission, outage replay and data requirements.

## Other downloads

| Item | Purpose |
|---|---|
| [Version used in the PDF](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/7ae99bb8a8984050c5f099c7af83fc81c2ff7ece/kits/SpaceWx-Bench-Start.zip) | Recover the exact inputs and commands cited in the paper. Use the current starter for the additional readiness check. |
| [Study packages](studies/) | Standalone analyses named in the [reproduction guide](../docs/REPRODUCE.md). Each has its own inputs and checks. |
| [Python wheel](spacewx_bench-2026.12.17-py3-none-any.whl) | Install the [spacewx package](../spacewx/README.md) for the module API. The full walkthrough uses the starter. |
| [Calendar inputs](calendar-input.zip) · [Decisions](SpaceWx-Bench-Decisions.zip) · [Compare](SpaceWx-Bench-Compare.zip) · [Records](SpaceWx-Bench-Records.zip) | Pinned inputs used by supporting research scripts. Keep their filenames and paths in a checkout. |

Record the Git commit or [file digest](../experiments/support/SHA256SUMS) when sharing results. The [source register](../SOURCES.md) explains data access and redistribution.

