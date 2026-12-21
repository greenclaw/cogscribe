"""Where a store keeps its derived state (index, queue, offsets, locks), and the names from before the rename that are
still read: until 2026-12-21 this tool was called engram."""
from __future__ import annotations

import os
from pathlib import Path

NAME, OLD_NAME = ".cogscribe", ".engram"
DIRS = frozenset((NAME, OLD_NAME))  # neither ever holds notes
# a kill switch that silently stops working is dangerous, and a curator started by the old version must not be queued
OLD_SWITCHES = ("ENGRAM_DISABLE", "ENGRAM_AUTO", "ENGRAM_CURATOR")


def state_dir(store) -> Path:
    """The one place that decides it: a store that has .engram and no .cogscribe keeps .engram (nothing is moved, so
    processes of both versions share its index, queue, offsets and locks); every other store gets .cogscribe."""
    d = Path(store)
    return d / (OLD_NAME if (d / OLD_NAME).is_dir() and not (d / NAME).exists() else NAME)


def switched_on(name: str) -> bool:
    """COGSCRIBE_<name>, or its old name ENGRAM_<name>, is set to something else than 0. Read at use."""
    return any(os.environ.get(f"{p}_{name}", "") not in ("", "0") for p in ("COGSCRIBE", "ENGRAM"))
