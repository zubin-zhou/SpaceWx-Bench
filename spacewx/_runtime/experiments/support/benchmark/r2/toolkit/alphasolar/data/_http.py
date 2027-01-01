"""Shared HTTP download-and-cache helper used by the data source modules."""

from __future__ import annotations

import logging
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 60


def download(url: str, dest: Path, force: bool = False, timeout: int = DEFAULT_TIMEOUT) -> Path:
    """Download ``url`` to ``dest`` unless it already exists, returning ``dest``.

    Raises the underlying ``requests`` exception on failure (callers decide
    whether to catch it, e.g. to fall back to another source or report a
    README-visible failure).
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        logger.info("cache hit: %s", dest)
        return dest
    logger.info("downloading %s -> %s", url, dest)
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(resp.content)
    tmp.rename(dest)
    return dest


def default_raw_dir(source: str, data_root: Path | str = "data") -> Path:
    return Path(data_root) / "raw" / source
