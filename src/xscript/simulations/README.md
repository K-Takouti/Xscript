# Simulation recording refactor

Public recording imports come from `xscript.simulations`; `__init__.py` exports
`RunParameter`, `RunProvenance`, `make_run_metadata`, `RecordedSimulation`,
`SimulationArchive`, `save_run`, and `load_run`. Implementation modules are:

- `recorder.py`: growable RAM/disk history recorder and checkpoints.
- `provenance.py`: run parameters and reproducibility metadata.
- `archive.py`: validated NPZ save/load without pickle.

Run the tests from the project root using `python -m pytest -q tests/simulations/test_recording.py` (requires NumPy and pytest).

Disk checkpoints default to once per frame (backward compatible). To reduce I/O, pass `checkpoint_interval=10` to `_HistoryRecorder`; the last up-to-9 frames may then be lost if the process crashes before `finish()` or `flush()`.

Example: `_HistoryRecorder(capacity=0, directory="my_run", max_capacity=1000, checkpoint_interval=10)`.

## Compatibility notes

The former `xscript.simulations.recording` and `.records` paths are aliases to
the package API, registered in `__init__.py`. No forwarding `recording.py` is
needed. Internal code imports directly from the implementation modules;
`_HistoryRecorder` lives in `recorder.py` and is a private helper.

The existing schema version 1 for NPZ archives and `checkpoints.json` is unchanged. Checkpoint manifests must be read by filename; after buffer growth or dtype changes, the manifest may refer to a new versioned `.npy` filename. A reader must not assume the names `steps.npy` or `quantity_0.npy` are permanent.

Replacing a disk buffer never opens NumPy's private `._mmap` property. Older files are retained until a new manifest is committed. A previous version's files may remain on disk if another process still has them open, or if an interrupted process stops before cleanup.

`save_run` now rejects histories with inconsistent frame counts, invalid dimensions, unsupported dtypes, and invalid completion fields. `load_run` also validates the histories. Neither function reconstructs models or solver state.

The archive is atomically published to its destination filename; this does not guarantee resistance to sudden power loss (which would additionally require appropriate file and directory fsync handling).
