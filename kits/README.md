# Downloads

[SPDF data citations and instrument credits](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md#spdf-data-citations)

For historical ZIPs containing .provider entries, [restore the selected inputs](../PROVIDERS.md#retrieve-a-single-study) before running the study. Use full restoration for studies without a separate command.

[Provider downloads](../PROVIDERS.md) are required for the optional historical extensions (early DAYTDF, cross-archive F10.7 and British electricity). Restore those inputs locally before running the affected studies.

[Storm depth and shared warnings](SpaceWx-Warnings.zip) · [Run the CPU replay](../docs/WARNINGS.md)

[Historical D6 and D2 panels and R1 tie check](SpaceWx-Historical.zip) · [Commands](../docs/REPLAY-MAP.md)

[Paper results and commands](../docs/REPLAY-MAP.md) · [Checks](SpaceWx-Bench-Checks.zip) · [Offline AIA](SpaceWx-Bench-AIA.zip) · [Physics](SpaceWx-Bench-Physics.zip)

[Start with Quickstart](SpaceWx-Quickstart.zip) · [Inputs](SpaceWx-Inputs.zip) (automatic for --all) · [Download options and terms](../docs/ML.md)

[Frozen zip](SpaceWx-Bench-Frozen.zip) · [Images zip](SpaceWx-Bench-Images.zip) · [Reproduction instructions](../docs/FROZEN.md)

Use **Frozen** for the two rosters and exact warning comparisons. Use **Images** for SUVI and C2. The Python wheel and specialized study archives are separate tools. Use the Starter for D7 and R1.

**[Download the offline starter ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip)** for the paper's main event comparison, custom models and input checks. This single download includes the Wind and PSP snapshot, the JPL tables, the records for D4–D7, the CLI, examples and the scoring code.

Extract the whole ZIP to a short path. In the folder containing `wxbench.py`, use Python 3.11.

~~~sh
python wxbench.py doctor
python wxbench.py coverage
~~~

The first command checks the extracted files. The second should show 29 and 30 storms covered from 64 and 56 timely intervals respectively. See [the walkthrough](../docs/START-HERE.md) for model submission, outage replay and data requirements.

## Other downloads

[Physics ZIP](SpaceWx-Bench-Physics.zip) · [Guide](../docs/PHYSICS.md) · [Wind control ZIP](SpaceWx-R1-Wind.zip)

Use Physics for the 120-entry candidate sets, magnetic position controls and the two wind clocks. Wind control separately refits at each of three cutoffs.

| Item | Purpose |
|---|---|
| [Starter for edition 2026.12.26.3](SpaceWx-Bench-Start.zip) | Verify the download against the SHA-256 below. It includes **link**, **paper --resample** and the offline coverage solver. |
| [Self-contained ML kit](SpaceWx-Bench-ML.zip) | D7 example, training and local scoring. The verified Starter is inside the ZIP. |
| [Study packages](studies/) | Standalone analyses named in the [reproduction guide](../docs/REPRODUCE.md). Each has its own inputs and checks. |
| [Python wheel](spacewx_bench-2026.12.17-py3-none-any.whl) | Install the [spacewx package](../spacewx/README.md) for the module API. The full walkthrough uses the starter. |
| [Calendar inputs](calendar-input.zip) · [Decisions](SpaceWx-Bench-Decisions.zip) · [Compare](SpaceWx-Bench-Compare.zip) · [Records](SpaceWx-Bench-Records.zip) | Pinned inputs used by supporting research scripts. Keep their filenames and paths in a checkout. |

Starter SHA-256 for this checkout

**9f9fa9347eced3b1fc540b1eca2e7963a14803eaa7b7043719ae4a8590ec74b6**

Record the Git commit or [file digest](../experiments/support/SHA256SUMS) when sharing results. The [source register](../SOURCES.md) explains data access and redistribution.

