"""Physical quantum checkpoints, distinct from recorded-history disk commits.

A checkpoint starts a fresh solver from a complete ket or density matrix. It
does not restore native integrator internals. The supported scope is fixed finite
Hilbert spaces with Markovian dynamics: hidden noise, motion, and environment
memory must not be discarded and are not represented by this format.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from numbers import Real
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional, Union

import numpy as np

from .solver import _require_qutip

if TYPE_CHECKING:
    from qutip import Qobj


def _json_copy(value):
    """Copy explicit JSON values without stringifying keys or opaque objects."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("Checkpoint metadata keys must be strings")
        return {key: _json_copy(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_copy(item) for item in value]
    raise TypeError("Checkpoint metadata must contain finite JSON-compatible values")


@dataclass(frozen=True)
class QuantumRepresentation:
    """Declared subsystem/basis ordering and reference frame, using seconds.

    Labels are a scientific declaration by the model author: numerical matrix
    dimensions cannot establish their physical interpretation automatically.
    """

    subsystems: tuple[str, ...]
    basis: tuple[tuple[str, ...], ...]
    frame: str
    time_unit: str = "s"

    def __post_init__(self):
        if isinstance(self.subsystems, str) or isinstance(self.basis, str):
            raise TypeError("subsystems and basis must be sequences of labels, not strings")
        if any(isinstance(levels, str) for levels in self.basis):
            raise TypeError("Each subsystem basis must be a sequence of labels")
        object.__setattr__(self, "subsystems", tuple(self.subsystems))
        object.__setattr__(self, "basis", tuple(tuple(levels) for levels in self.basis))
        if not self.subsystems or len(self.subsystems) != len(self.basis):
            raise ValueError("Declare one basis for each subsystem")
        groups = (self.subsystems,) + self.basis
        for labels in groups:
            if (not labels or any(not isinstance(label, str) or not label.strip()
                                  for label in labels) or len(set(labels)) != len(labels)):
                raise ValueError("Subsystem and basis labels must be nonempty and unique")
        if not isinstance(self.frame, str) or not self.frame.strip():
            raise ValueError("Declare a nonempty reference frame")
        if self.time_unit != "s":
            raise ValueError("Quantum checkpoints use time in seconds")

    @property
    def dimensions(self) -> tuple[int, ...]:
        return tuple(len(levels) for levels in self.basis)

    def validate(self, state: Qobj) -> None:
        """Check native dimensions, finite entries and physical normalization."""
        qt = _require_qutip()
        if not isinstance(state, qt.Qobj) or not (state.isket or state.isoper):
            raise TypeError("A checkpoint requires a native ket or density matrix")
        dimensions = list(self.dimensions)
        if state.dims[0] != dimensions:
            raise ValueError("State subsystem dimensions do not match the representation")
        if state.isoper and state.dims[1] != dimensions:
            raise ValueError("Density-matrix dimensions do not match the representation")
        dense = state.full()
        size = math.prod(dimensions)
        expected = (size, 1) if state.isket else (size, size)
        if dense.shape != expected or not np.isfinite(dense).all():
            raise ValueError("Checkpoint state must have the declared shape and finite entries")
        tolerance = 1e-7
        if state.isket:
            if not np.isclose(np.vdot(dense, dense), 1.0, atol=tolerance, rtol=0):
                raise ValueError("Checkpoint ket must be normalized")
        else:
            if not np.allclose(dense, dense.conj().T, atol=tolerance, rtol=0):
                raise ValueError("Checkpoint density matrix must be Hermitian")
            if not np.isclose(np.trace(dense), 1.0, atol=tolerance, rtol=0):
                raise ValueError("Checkpoint density matrix must have unit trace")
            if np.linalg.eigvalsh(dense).min() < -tolerance:
                raise ValueError("Checkpoint density matrix must be positive semidefinite")


@dataclass(frozen=True, init=False)
class QuantumCheckpoint:
    """An immutable physical-state snapshot; accessors return independent copies."""

    time_s: float
    representation: QuantumRepresentation
    _state: Qobj = field(repr=False)
    _metadata: dict = field(repr=False)

    def __init__(self, state: Qobj, time_s: float,
                 representation: QuantumRepresentation, metadata: Optional[Mapping] = None):
        if not isinstance(representation, QuantumRepresentation):
            raise TypeError("representation must be a QuantumRepresentation")
        if isinstance(time_s, (bool, np.bool_)) or not isinstance(time_s, Real):
            raise TypeError("time_s must be a finite real number")
        if not math.isfinite(time_s):
            raise ValueError("time_s must be finite and real")
        if metadata is not None and not isinstance(metadata, Mapping):
            raise TypeError("metadata must be a mapping")
        representation.validate(state)
        object.__setattr__(self, "time_s", float(time_s))
        object.__setattr__(self, "representation", representation)
        object.__setattr__(self, "_state", state.copy())
        object.__setattr__(self, "_metadata", _json_copy(metadata or {}))

    @property
    def state(self) -> Qobj:
        return self._state.copy()

    @property
    def metadata(self) -> dict:
        return _json_copy(self._metadata)


@dataclass(frozen=True)
class StateConversion:
    """Explicit scientific mapping, including declared information loss.

    ``transform`` receives an independent native state and returns a native
    state. Time-dependent frame conversions should bind the intended time in
    that callable; its correctness is the model author's responsibility.
    """

    source: QuantumRepresentation
    target: QuantumRepresentation
    transform: Callable[[Qobj], Qobj]
    description: str
    information_loss: str

    def __post_init__(self):
        if not isinstance(self.source, QuantumRepresentation) or not isinstance(
            self.target, QuantumRepresentation
        ):
            raise TypeError("Conversion source and target must be QuantumRepresentation values")
        if not callable(self.transform):
            raise TypeError("transform must be callable")
        if any(not isinstance(text, str) or not text.strip()
               for text in (self.description, self.information_loss)):
            raise ValueError("Describe the mapping and information loss (use 'none' if lossless)")

    def apply(self, checkpoint: QuantumCheckpoint) -> QuantumCheckpoint:
        if not isinstance(checkpoint, QuantumCheckpoint):
            raise TypeError("conversion requires a QuantumCheckpoint")
        if checkpoint.representation != self.source:
            raise ValueError("Checkpoint representation does not match the conversion source")
        metadata = checkpoint.metadata
        history = metadata.setdefault("state_conversions", [])
        if not isinstance(history, list):
            raise ValueError("Checkpoint state_conversions metadata must be a list")
        history.append({"description": self.description,
                        "information_loss": self.information_loss,
                        "source": _representation_data(self.source),
                        "target": _representation_data(self.target),
                        "time_s": checkpoint.time_s})
        return QuantumCheckpoint(self.transform(checkpoint.state), checkpoint.time_s,
                                 self.target, metadata)


def _representation_data(representation):
    return {"subsystems": list(representation.subsystems),
            "basis": [list(levels) for levels in representation.basis],
            "frame": representation.frame, "time_unit": representation.time_unit}


def save_checkpoint(checkpoint: QuantumCheckpoint, path: Union[str, Path], *,
                    overwrite: bool = False) -> Path:
    """Atomically publish a portable physical checkpoint, without pickle."""
    if not isinstance(checkpoint, QuantumCheckpoint):
        raise TypeError("checkpoint must be a QuantumCheckpoint")
    path = Path(path)
    if not path.suffix:
        path = path.with_suffix(".npz")
    if path.suffix.lower() != ".npz":
        raise ValueError("Quantum checkpoints use the .npz extension")
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    state = checkpoint.state
    manifest = {"format": "xscript.quantum_checkpoint", "schema_version": 1,
                "scope": "fixed_hilbert_markovian", "time_s": checkpoint.time_s,
                "representation": _representation_data(checkpoint.representation),
                "kind": "ket" if state.isket else "density_matrix",
                "dims": state.dims, "metadata": checkpoint.metadata}
    serialized = np.asarray(json.dumps(manifest, allow_nan=False))
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".xscript-checkpoint-",
                                            suffix=".npz", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            np.savez_compressed(handle, manifest=serialized, state=state.full())
        if overwrite:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path


def load_checkpoint(path: Union[str, Path]) -> QuantumCheckpoint:
    """Load complete physical state for a new solver; never execute archive code."""
    with np.load(path, allow_pickle=False) as archive:
        if set(archive.files) != {"manifest", "state"}:
            raise ValueError("Invalid quantum checkpoint archive members")
        encoded = archive["manifest"]
        if encoded.ndim != 0 or encoded.dtype.kind not in "US":
            raise ValueError("Invalid quantum checkpoint manifest")
        manifest = json.loads(encoded.item())
        if (not isinstance(manifest, dict)
                or manifest.get("format") != "xscript.quantum_checkpoint"
                or manifest.get("schema_version") != 1
                or manifest.get("scope") != "fixed_hilbert_markovian"):
            raise ValueError("Unsupported quantum checkpoint format, version or scope")
        representation = QuantumRepresentation(**manifest["representation"])
        dense = archive["state"]
        if dense.dtype.kind not in "iufc" or dense.ndim != 2 or not np.isfinite(dense).all():
            raise ValueError("Checkpoint state must be a finite numerical matrix")
        kind = manifest["kind"]
        dimensions = list(representation.dimensions)
        if kind == "ket":
            right_dims = [1] * len(dimensions)
        elif kind == "density_matrix":
            right_dims = dimensions
        else:
            raise ValueError("Unsupported checkpoint state kind")
        saved_dims = manifest["dims"]
        # Native QuTiP may simplify a ket's right dimensions to [1].
        allowed = [[dimensions, right_dims]]
        if kind == "ket":
            allowed.append([dimensions, [1]])
        if saved_dims not in allowed:
            raise ValueError("Checkpoint dimensions do not match the representation")
        state = _require_qutip().Qobj(dense, dims=saved_dims)
        if (kind == "ket") != state.isket:
            raise ValueError("Checkpoint kind does not match the stored state")
        return QuantumCheckpoint(state, manifest["time_s"], representation,
                                 manifest["metadata"])


__all__ = ["QuantumRepresentation", "QuantumCheckpoint", "StateConversion",
           "save_checkpoint", "load_checkpoint"]
