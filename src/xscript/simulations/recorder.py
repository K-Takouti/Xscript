"""Bounded numerical history recording, optionally backed by NPY memory maps."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Mapping, Optional, Union

import numpy as np


class _HistoryRecorder:
    """Append simulation frames to RAM or a dedicated on-disk directory.

    Arrays grow geometrically up to ``max_capacity``. Disk checkpoints identify
    a committed prefix; ``checkpoint_interval=1`` preserves the previous
    per-frame durability behavior. Larger intervals reduce disk I/O, but a
    process crash can discard up to ``checkpoint_interval - 1`` recent frames.

    Whenever a disk buffer is resized or changes dtype, a *new* NPY filename
    is used. Older files remain until the new manifest has been committed,
    avoiding direct manipulation of NumPy's private mmap handles and ensuring
    the old manifest remains usable after an interrupted buffer replacement.
    """

    def __init__(
        self,
        capacity: int,
        directory: Optional[Union[str, Path]],
        *,
        max_capacity: Optional[int] = None,
        checkpoint_interval: int = 1,
    ) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 0:
            raise ValueError("capacity must be a non-negative integer")
        if max_capacity is None:
            max_capacity = capacity
        if (isinstance(max_capacity, bool) or not isinstance(max_capacity, int)
                or max_capacity < capacity):
            raise ValueError("max_capacity must be an integer >= capacity")
        if (isinstance(checkpoint_interval, bool) or not isinstance(checkpoint_interval, int)
                or checkpoint_interval < 1):
            raise ValueError("checkpoint_interval must be a positive integer")

        self.capacity = capacity
        self.max_capacity = max_capacity
        self.checkpoint_interval = checkpoint_interval
        self.count = 0
        self.directory = None if directory is None else Path(directory)
        if self.directory is not None:
            self.directory.mkdir(parents=True, exist_ok=False)
        self.steps = self._allocate("steps.npy", (capacity,), np.dtype(int))
        self._steps_filename = "steps.npy"
        self.histories: dict[str, np.ndarray] = {}
        self.filenames: dict[str, str] = {}
        self._stale_files: set[Path] = set()

    def _allocate(self, filename: str, shape: tuple[int, ...], dtype: np.dtype) -> np.ndarray:
        if self.directory is None:
            return np.empty(shape, dtype=dtype)
        return np.lib.format.open_memmap(
            self.directory / filename, mode="w+", dtype=dtype, shape=shape
        )

    def _replace_buffer(
        self, buffer: np.ndarray, filename: str, capacity: int, dtype: np.dtype
    ) -> tuple[np.ndarray, str]:
        if self.directory is None:
            replacement = self._allocate(filename, (capacity, *buffer.shape[1:]), dtype)
            replacement[:self.count] = buffer[:self.count]
            return replacement, filename

        # Never replace an open mmap in place. The previous checkpoint must
        # continue to point to a complete, undisturbed file until commit.
        # A fresh, bounded name avoids accumulating a UUID on every resize.
        new_filename = f"buffer_{uuid.uuid4().hex}.npy"
        replacement = self._allocate(new_filename, (capacity, *buffer.shape[1:]), dtype)
        replacement[:self.count] = buffer[:self.count]
        self._stale_files.add(self.directory / filename)
        return replacement, new_filename

    def _grow(self) -> None:
        if self.count < self.capacity:
            return
        if self.capacity >= self.max_capacity:
            raise RuntimeError("Recording exceeded the configured checkpoint limit")
        new_capacity = min(self.max_capacity, max(1, 2 * self.capacity))
        self.steps, self._steps_filename = self._replace_buffer(
            self.steps, self._steps_filename, new_capacity, self.steps.dtype
        )
        for name, buffer in self.histories.items():
            self.histories[name], self.filenames[name] = self._replace_buffer(
                buffer, self.filenames[name], new_capacity, buffer.dtype
            )
        self.capacity = new_capacity

    def append(self, step: int, values: Mapping[str, object]) -> None:
        """Record one frame. Quantity names and shapes must remain unchanged."""
        arrays = {name: np.asarray(value) for name, value in values.items()}
        if any(not isinstance(name, str) for name in arrays):
            raise TypeError("Recorded quantity names must be strings")
        if self.count and arrays.keys() != self.histories.keys():
            raise ValueError("Recorded quantity names must stay constant during a run")
        for name, array in arrays.items():
            if array.dtype.kind not in "biufc":
                raise TypeError(f"Recorded quantity {name!r} must contain numerical data")
            if self.count and array.shape != self.histories[name].shape[1:]:
                raise ValueError(f"Recorded quantity {name!r} changed shape during the run")

        self._grow()
        for name, array in arrays.items():
            if name not in self.histories:
                filename = f"quantity_{len(self.histories)}.npy"
                self.filenames[name] = filename
                self.histories[name] = self._allocate(
                    filename, (self.capacity, *array.shape), array.dtype
                )
            buffer = self.histories[name]
            dtype = np.result_type(buffer.dtype, array.dtype)
            if dtype != buffer.dtype:
                self.histories[name], self.filenames[name] = self._replace_buffer(
                    buffer, self.filenames[name], self.capacity, dtype
                )
                buffer = self.histories[name]
            buffer[self.count] = array
        self.steps[self.count] = step
        self.count += 1
        if self.directory is not None and self.count % self.checkpoint_interval == 0:
            self.flush()

    def flush(self) -> None:
        """Flush data and atomically commit the current frame count to disk."""
        if self.directory is None:
            return
        for buffer in (self.steps, *self.histories.values()):
            buffer.flush()
        manifest = {
            "schema_version": 1,
            "frames": self.count,
            "steps": self._steps_filename,
            "quantities": self.filenames,
        }
        temporary = self.directory / "checkpoints.json.tmp"
        temporary.write_text(json.dumps(manifest), encoding="utf-8")
        os.replace(temporary, self.directory / "checkpoints.json")
        # Only after committing the manifest is it safe to discard older files.
        # On Windows, unlink may fail while an external view still holds a mmap;
        # keep the file and retry at the next flush.
        for path in tuple(self._stale_files):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                continue
            self._stale_files.discard(path)

    def finish(self) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        """Commit pending disk frames and return arrays without a full-copy finish."""
        if self.directory is None:
            for buffer in (self.steps, *self.histories.values()):
                buffer.resize((self.count, *buffer.shape[1:]), refcheck=False)
            return self.steps, self.histories
        self.flush()
        return self.steps[:self.count], {
            name: buffer[:self.count] for name, buffer in self.histories.items()
        }
