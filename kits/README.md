# Downloads

**[Download the offline starter ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip)** for the paper's main event comparison, custom models and input checks. This single download includes the Wind and PSP snapshot, the JPL tables, the records for D4–D7, the CLI, examples and the scoring code.

Extract the whole ZIP to a short path. In the folder containing `wxbench.py`, use Python 3.11.

~~~sh
python wxbench.py doctor
python wxbench.py coverage
~~~

The first command checks the extracted files. The second should show 29 and 30 storms covered from 64 and 56 timely intervals respectively. See [the walkthrough](../START-HERE.md) for model submission, outage replay and data requirements.

## Other downloads

| Item | Purpose |
|---|---|
| [Starter for edition 2026.12.26.1](SpaceWx-Bench-Start.zip) | Verify the download against the SHA-256 below. It includes **link**, **paper --resample** and the offline coverage solver. |
| [Self-contained ML kit](SpaceWx-Bench-ML.zip) | D7 example, training and local scoring. The verified Starter is inside the ZIP. |
| [Study packages](studies/) | Standalone analyses named in the [reproduction guide](../docs/REPRODUCE.md). Each has its own inputs and checks. |
| [Python wheel](spacewx_bench-2026.12.17-py3-none-any.whl) | Install the [spacewx package](../spacewx/README.md) for the module API. The full walkthrough uses the starter. |
| [Calendar inputs](calendar-input.zip) · [Decisions](SpaceWx-Bench-Decisions.zip) · [Compare](SpaceWx-Bench-Compare.zip) · [Records](SpaceWx-Bench-Records.zip) | Pinned inputs used by supporting research scripts. Keep their filenames and paths in a checkout. |

Starter SHA-256 for this checkout

**d22224467a64de07d8c0e5c0d9e9e0cc307452b43e4461978d2a48c072605bd3**

Record the Git commit or [file digest](../experiments/support/SHA256SUMS) when sharing results. The [source register](../SOURCES.md) explains data access and redistribution.

