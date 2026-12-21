# Calendar verification

## 1. Install one CPU environment and run

From the project root use CPython 3.11 in a clean environment. Choose the platform lock.

~~~sh
python -m pip install --require-hashes --only-binary=:all: -r reproduce/wheels/requirements-c2-linux64.lock
~~~

On Windows use [the Windows lock](wheels/requirements-c2-win64.lock) instead. See [calendar commands](CALENDAR.md) for single-task inputs and the scoring workflow. Provider observation files may need to be supplied separately.

## 2. Verify the records

Run python -IBS replay.py from the root to check the distributed bytes. The calendar input and orbital vectors are bundled. [Independent study checks](../../../docs/REPRODUCE.md) operate on locked numerical inputs.

## If an annual file grows

Two annual NASA COHO products were incomplete at the cutoff. For `wind_merged_hr2026.txt` the online reader reads the first 962,856 bytes (7,464 hours through 7 November 2026 UTC). For `solo_merged_hr2026.txt` it reads 686,880 bytes (5,088 hours through 31 July). Both readers require the original SHA-256 on those exact bytes. A later suffix cannot enter the cache. A truncated download, a changed line or a different encoding within the locked bytes fails verification. This only helps when the provider has preserved the entire historical prefix.
