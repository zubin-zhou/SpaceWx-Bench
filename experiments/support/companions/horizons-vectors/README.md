# Three frozen Horizons tables

The archived files contain the exact six-hour vector rows between the $$SOE and $$EOE markers. Here SOE and EOE denote start and end of ephemeris. We removed the service banner, metadata and other changing text, retained both markers and wrapped the result in a minimal JSON object. These are data extracts prepared by SpaceWx-Bench. They are not full API responses. We preserve all vector values, numerical precision and whitespace between the markers. Hash the ASCII bytes between the markers to verify a table.

Source credit goes to Giorgini, J. D. and the [NASA/JPL Solar System Dynamics Group, Horizons system](https://ssd.jpl.nasa.gov/horizons/). Original tables were obtained on 1 December 2026 for PSP and Solar Orbiter and 12 December 2026 for the additional Solar Orbiter interval. The tables were checked again on 13 December. See the [JPL data use FAQ](https://ssd.jpl.nasa.gov/faq.html) and [Horizons manual](https://ssd.jpl.nasa.gov/horizons/manual.html). No NASA, Caltech or JPL endorsement is implied.

[Exact API requests and two sets of hashes](inventory.json) · [Locked study](https://github.com/zubin-zhou/SpaceWx-Bench/tree/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/time-transfer)

Times use the Horizons TDB query convention. Positions and velocities are Sun-centered in ICRF, in km and km/s. Only the original vector tables are used for geometry. Planned trajectory coverage does not establish availability of plasma data. Software and science input licenses are separate.
