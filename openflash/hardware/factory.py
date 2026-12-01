"""Adapter factory — ELM327, VLinker FD, Mock; ESP32/SocketCAN reserved."""

from __future__ import annotations

import logging

from openflash.hardware.base import BaseAdapter
from openflash.hardware.elm327 import ELM327Adapter
from openflash.hardware.mock import MockAdapter
from openflash.hardware.vlinker_fd import VLinkerFDAdapter

logger = logging.getLogger("openflash.hardware.factory")


class UnsupportedAdapterError(ValueError):
    pass


def create_adapter(kind: str = "auto") -> BaseAdapter:
    """Create an adapter instance.

    Supported: ``elm327``, ``vlinker_fd``, ``mock``.
    Reserved: ``esp32``, ``socketcan``, ``obdlink`` (generic STN path uses vlinker_fd).
    """
    key = (kind or "auto").lower().strip()
    if key in {"vlinker_fd", "vlinker", "vgate", "fd"}:
        logger.debug("Creating VLinkerFDAdapter")
        return VLinkerFDAdapter()
    if key in {"obdlink", "stn"}:
        # STN command path is implemented on the VLinker driver for now
        logger.debug("Creating VLinkerFDAdapter for STN-family kind=%s", key)
        return VLinkerFDAdapter()
    if key in {"auto", "elm327", "elm"}:
        logger.debug("Creating ELM327Adapter (kind=%s)", key)
        return ELM327Adapter()
    if key in {"mock", "sim", "simulation"}:
        return MockAdapter()
    if key in {"esp32", "socketcan"}:
        raise UnsupportedAdapterError(
            f"Adapter '{key}' is reserved in the HAL but not implemented yet. "
            "See ROADMAP.md."
        )
    raise UnsupportedAdapterError(f"Unknown adapter kind: {kind}")
