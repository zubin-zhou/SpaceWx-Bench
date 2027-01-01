# Evaluation implementation

The public commands and Python API in spacewx use the paper IDs. This directory supplies the scoring code and registered inputs for those commands. Some files use source task IDs because the original data hashes and sample keys are part of the protocol. The task registry translates IDs at the public interface. The official commands run the subprocesses from the directory they need.

The paper study archives are in ../../reproduction. The full source snapshot and auxiliary studies are available from the [v2.0.0 tag](https://github.com/zubin-zhou/SpaceWx-Bench/tree/v2.0.0).
