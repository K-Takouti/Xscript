"""Explicit simulation parameters and reproducibility metadata."""

from __future__ import annotations

import math
import platform
from dataclasses import dataclass, field, fields, is_dataclass
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from typing import Mapping, Optional

import numpy as np

from xscript import __version__


@dataclass(frozen=True)
class RunParameter:
    """A parameter's actual value, unit, and source (e.g. measurement, ARC)."""

    value: object
    unit: str
    source: str = "manual"


@dataclass(frozen=True)
class RunProvenance:
    """Physical inputs and the recipe identifying one simulation run."""

    model: str
    parameters: Mapping[str, RunParameter] = field(default_factory=dict)
    recipe: str = ""
    seed: Optional[int] = None
    notes: str = ""
    details: Mapping[str, object] = field(default_factory=dict)


def _snapshot(value: object) -> object:
    """Detach metadata from live objects; represent opaque values explicitly."""
    if isinstance(value, np.generic):
        value = value.item()
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"type": "float", "value": str(value)}
    if isinstance(value, complex):
        return {"type": "complex", "real": _snapshot(value.real), "imag": _snapshot(value.imag)}
    if isinstance(value, np.ndarray):
        return value.copy()
    if is_dataclass(value) and not isinstance(value, type):
        return {item.name: _snapshot(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, Mapping):
        return {str(key): _snapshot(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_snapshot(item) for item in value]
    reference = value if isinstance(value, type) or callable(value) else type(value)
    module = getattr(reference, "__module__", "")
    name = getattr(reference, "__qualname__", type(reference).__qualname__)
    return {"type": "python_reference", "name": f"{module}.{name}", "serialized": False}


def make_run_metadata(
    config: object,
    *,
    backend: Mapping[str, object],
    preparation: Mapping[str, object],
    provenance: Optional[RunProvenance] = None,
    callbacks: Optional[Mapping[str, object]] = None,
    recording: object = None,
    storage: Optional[Mapping[str, object]] = None,
) -> dict:
    """Snapshot inputs prior to execution and record actual backend settings."""
    versions = {"xscript": __version__, "python": platform.python_version()}
    for package in ("numpy", "scipy", "qutip", "ARC-Alkali-Rydberg-Calculator"):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            pass
    return {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "provenance": _snapshot(provenance),
        "configuration": _snapshot(config),
        "backend": _snapshot(backend),
        "preparation": _snapshot(preparation),
        "callbacks": _snapshot(callbacks or {}),
        "recording": _snapshot(recording),
        "storage": _snapshot(storage or {}),
        "versions": versions,
    }


__all__ = ["RunParameter", "RunProvenance", "make_run_metadata"]
