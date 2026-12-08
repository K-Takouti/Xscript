"""Portable NPZ simulation archives with JSON metadata (no pickle)."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Optional, Protocol, Sequence, Union
from zipfile import ZipFile

import numpy as np

if TYPE_CHECKING:
    from .core import SimulationFinishReason

_FINISH_REASONS = ("completed", "stopped", "cancelled")


class RecordedSimulation(Protocol):
    step_history: np.ndarray
    hist_time: np.ndarray
    quantity_history: dict[str, np.ndarray]
    steps_completed: int
    finish_reason: SimulationFinishReason
    metadata: dict


@dataclass
class SimulationArchive:
    """Numerical histories and metadata; not an executable solver snapshot."""

    step_history: np.ndarray
    hist_time: np.ndarray
    quantity_history: dict[str, np.ndarray]
    steps_completed: int
    finish_reason: SimulationFinishReason
    metadata: dict


def _encode_metadata(value: object, arrays: dict[str, np.ndarray]) -> object:
    # Store dense arrays as separate NPZ entries instead of giant JSON lists.
    if isinstance(value, np.ndarray):
        if value.dtype.hasobject:
            raise TypeError("Metadata arrays must not contain Python objects")
        key = f"metadata_{len(arrays)}"
        arrays[key] = value
        return {"kind": "array", "key": key}
    if isinstance(value, dict):
        return {
            "kind": "mapping",
            "items": {key: _encode_metadata(item, arrays) for key, item in value.items()},
        }
    if isinstance(value, list):
        return {"kind": "list", "items": [_encode_metadata(item, arrays) for item in value]}
    return value


def _decode_metadata(value: object, archive) -> object:
    if not isinstance(value, dict):
        return value
    kind = value.get("kind")
    if kind == "array":
        return archive[value["key"]]
    if kind == "mapping":
        return {key: _decode_metadata(item, archive) for key, item in value["items"].items()}
    if kind == "list":
        return [_decode_metadata(item, archive) for item in value["items"]]
    raise ValueError("Invalid metadata encoding")


def _validate_histories(
    steps: np.ndarray, times: np.ndarray, quantities: dict[str, np.ndarray]
) -> None:
    if steps.ndim != 1 or times.ndim != 1:
        raise ValueError("step_history and hist_time must be one-dimensional")
    if len(steps) != len(times):
        raise ValueError("step_history and hist_time have different lengths")
    for label, array in (("step_history", steps), ("hist_time", times)):
        if array.dtype.kind not in "biufc":
            raise TypeError(f"{label} must contain numerical data, not {array.dtype}")
    for name, array in quantities.items():
        if not isinstance(name, str):
            raise TypeError("Quantity names must be strings")
        if array.dtype.kind not in "biufc":
            raise TypeError(f"{name} must contain numerical data, not {array.dtype}")
        if array.ndim == 0 or len(array) != len(steps):
            raise ValueError(f"Quantity {name!r} must have {len(steps)} recorded frames")


def _validate_completion(steps_completed: object, reason: object) -> None:
    if (
        isinstance(steps_completed, bool)
        or not isinstance(steps_completed, (int, np.integer))
        or steps_completed < 0
    ):
        raise ValueError("steps_completed must be a non-negative integer")
    if reason not in _FINISH_REASONS:
        raise ValueError(f"finish_reason must be one of {_FINISH_REASONS}")


def save_run(
    result: RecordedSimulation,
    path: Union[str, Path],
    *,
    overwrite: bool = False,
) -> Path:
    """Save a validated, versioned NPZ archive using atomic publication."""
    path = Path(path)
    if not path.suffix:
        path = path.with_suffix(".npz")
    if path.suffix.lower() != ".npz":
        raise ValueError("Simulation recordings use the .npz extension")
    if path.exists() and not overwrite:
        raise FileExistsError(path)

    steps = np.asarray(result.step_history)
    times = np.asarray(result.hist_time)
    quantities = {name: np.asarray(value) for name, value in result.quantity_history.items()}
    _validate_histories(steps, times, quantities)
    _validate_completion(result.steps_completed, result.finish_reason)
    if not isinstance(result.metadata, dict):
        raise TypeError("metadata must be a dictionary")

    arrays = {"steps": steps, "time": times}
    names = {}
    for index, (name, values) in enumerate(quantities.items()):
        key = f"quantity_{index}"
        arrays[key] = values
        names[name] = key
    manifest = {
        "schema_version": 1,
        "steps_completed": int(result.steps_completed),
        "finish_reason": result.finish_reason,
        "quantities": names,
        "metadata": _encode_metadata(result.metadata, arrays),
    }
    arrays["manifest"] = np.asarray(json.dumps(manifest, allow_nan=False))

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".xscript-", suffix=".npz", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            np.savez_compressed(handle, **arrays)
        if overwrite:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)  # Cannot overwrite an existing destination.
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path


class _ArchiveReader:
    """Read selected NPY members; optionally stream them to disk before mapping."""

    def __init__(self, archive: ZipFile, directory: Optional[Union[str, Path]]) -> None:
        self.archive = archive
        self.directory = None if directory is None else Path(directory)
        self.arrays: dict[str, np.ndarray] = {}
        if self.directory is not None:
            self.directory.mkdir(parents=True, exist_ok=False)

    def __getitem__(self, key: str) -> np.ndarray:
        if not isinstance(key, str):
            raise ValueError("Archive array keys must be strings")
        if key in self.arrays:
            return self.arrays[key]
        with self.archive.open(f"{key}.npy") as member:
            if self.directory is None or key == "manifest":
                array = np.load(member, allow_pickle=False)
            else:
                # Never use an archive member name as a filesystem path. A fixed
                # buffer bounds decompression memory even for very large arrays.
                destination = self.directory / f"array_{len(self.arrays)}.npy"
                with destination.open("xb") as output:
                    shutil.copyfileobj(member, output, length=1024 * 1024)
                array = np.load(destination, mmap_mode="r", allow_pickle=False)
        if not isinstance(array, np.ndarray):
            raise ValueError("Archive members must be NPY arrays")
        self.arrays[key] = array
        return array


def load_run(
    path: Union[str, Path],
    *,
    quantities: Optional[Union[str, Sequence[str]]] = None,
    mmap_directory: Optional[Union[str, Path]] = None,
) -> SimulationArchive:
    """Load selected histories without pickle or redundant full-array copies.

    quantities=None loads all histories; a name or sequence selects a subset,
    and () loads only steps, times and metadata. Unknown names fail explicitly.
    Metadata arrays are always retained.

    NPZ members cannot be mapped in place. Supply a NEW mmap_directory to stream
    selected numerical members into NPY files and return read-only memory maps.
    This bounds extraction memory without changing the portable archive format.
    Keep the directory while using the arrays; its lifetime/cleanup belongs to
    the caller. Extracted files also remain if a later archive validation fails.
    """
    with ZipFile(path) as zipped:
        archive = _ArchiveReader(zipped, mmap_directory)
        manifest = json.loads(str(archive["manifest"].item()))
        if manifest.get("schema_version") != 1:
            raise ValueError("Unsupported simulation archive schema")
        _validate_completion(manifest["steps_completed"], manifest["finish_reason"])
        available = manifest["quantities"]
        if not isinstance(available, dict) or any(not isinstance(name, str) for name in available):
            raise ValueError("Archive quantity names must form a mapping")
        names = tuple(available) if quantities is None else (
            (quantities,) if isinstance(quantities, str) else tuple(quantities)
        )
        if any(not isinstance(name, str) for name in names):
            raise TypeError("quantities must contain names")
        unknown = set(names) - available.keys()
        if unknown:
            raise ValueError(f"Unknown archived quantities: {sorted(unknown)}")
        metadata = _decode_metadata(manifest["metadata"], archive)
        if not isinstance(metadata, dict):
            raise ValueError("Simulation metadata must be a mapping")
        steps = archive["steps"]
        times = archive["time"]
        histories = {
            name: archive[available[name]] for name in names
        }
        _validate_histories(steps, times, histories)
        return SimulationArchive(
            step_history=steps,
            hist_time=times,
            quantity_history=histories,
            steps_completed=manifest["steps_completed"],
            finish_reason=manifest["finish_reason"],
            metadata=metadata,
        )


__all__ = ["RecordedSimulation", "SimulationArchive", "save_run", "load_run"]
