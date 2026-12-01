"""Hardware abstraction layer for OpenFlash adapters."""

from .base import AdapterCapabilities, BaseAdapter, BusMode
from .discovery import (
    discover_ports,
    identify_elm_candidates,
    identify_vlinker_candidates,
    infer_adapter_kind,
)
from .factory import create_adapter

__all__ = [
    "AdapterCapabilities",
    "BaseAdapter",
    "BusMode",
    "discover_ports",
    "identify_elm_candidates",
    "identify_vlinker_candidates",
    "infer_adapter_kind",
    "create_adapter",
]
