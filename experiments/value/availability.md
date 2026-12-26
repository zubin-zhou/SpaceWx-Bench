Archived study. R2 denotes flare days and R3 denotes radio flux in the original records below. For new commands use the [current registry](../../docs/TASKS.md#commands-and-compatibility).

# Can another user obtain the inputs?

The fixed calendar needs 219 Wind files, 16 annual OMNI2 files and 16 spacecraft inputs, including two Horizons vector tables. A local inventory on Linux matched all 251 requirements. A separate clean download to an empty directory on 18 December 2026 UTC matched **249 of 251** requirements in 554.8 seconds with three workers. This is one network and archive snapshot. Provider access and terms can change.

| Task | Provider result | Count |
|---|---|---:|
| D1 | exact | 219 |
| D2 | exact | 16 |
| D3 | access error URLError | 2 |
| D3 | exact | 14 |

[Individual edition checks](results/access.csv) give the expected identity and the result for each source. For JPL, the identity covers the vector table between the delimiters in the response. The label verified prefix refers only to an exact historical byte prefix of an extended Wind file. Unmatched editions are never used as replacements. The full upstream audit stays local. The check does not add forecast dates or change benchmark inputs.

The two unsuccessful live requests were Horizons queries. The cause of the network error was not established. We reran the command with the 249 verified files and the [preserved vector extracts](../support/companions/horizons-vectors/README.md). Both SHA-256 values of the interior tables matched. A separate local inventory then passed **251 of 251** checks. That is the default source combination. Use `--provider-only` to test live retrieval instead. The preserved extracts have minimal wrappers and are not fresh API responses.

## What was actually run

* **D1–D3** were scored on Linux using the existing prepared calendars after checking the historical originals. Fetch was tested separately. These timings do not include a second full calendar build.
* **D4–D7 and R1–R3** ran from a fresh kit in a Python 3.11 environment on Windows with NumPy 2.2.6. We also tested a separate training-mean R2 adapter. Default ridge predictions on all seven development tasks reproduced [all 75 losses](results/ridge.csv) within 1e-9. These are overlapping evaluation panels.
* The table command ran without site packages. We checked all 102 displayed numeric cells of Table 3. Assembly from released scores and re-estimation of the ridge column are separate tests.
* The review command verified two R3 endpoint lists. The core command checked 48 reference pairs in the smaller roster. The version audit uses the published 11-service outage extrema for its separate comparison. It does not rerun the entire optimizer.

For the exact commands see the [guide](README.md). If an edition cannot be obtained, the affected official development task requires a matching historical copy. The other tasks and offline results remain available.
