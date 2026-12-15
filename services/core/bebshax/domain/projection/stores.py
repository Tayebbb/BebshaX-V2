"""Open the optional graph and lakehouse stores from settings (NEO4J_URI, BEBSHAX_LAKEHOUSE_ROOT).

Missing settings or libraries mean "switched off" (None), never an error: the core product runs without them.
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger("bebshax.projection")


def graph_from_env():
    if not os.environ.get("NEO4J_URI", "").strip():
        return None
    try:
        from bebshax.graph.store import GraphStore
        return GraphStore.from_env()
    except Exception:
        log.warning("Customer Genome graph disabled: NEO4J_* settings are incomplete", exc_info=True)
        return None


def lakehouse_from_env():
    root = os.environ.get("BEBSHAX_LAKEHOUSE_ROOT", "").strip()
    if not root:
        return None
    try:
        from bebshax.lakehouse.store import Lakehouse
        return Lakehouse(root)
    except ImportError:
        log.warning("Research lakehouse disabled: its libraries are not installed", exc_info=True)
        return None
