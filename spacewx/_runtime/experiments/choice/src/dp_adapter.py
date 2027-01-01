"""Reuse the published dynamic program without shadowing this directory's other scripts."""

import sys

from common import ROOT

if not (ROOT / "experiments/episodes/outages.py").is_file():
    raise ImportError("Use a complete choice kit or clone for the dynamic-program checks.")
original = list(sys.path)
try:
    from spacewx.paired.engine import Problem, bounds, negative
finally:
    sys.path[:] = original
__all__ = ["Problem", "bounds", "negative"]
