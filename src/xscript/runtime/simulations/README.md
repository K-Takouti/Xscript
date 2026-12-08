# Simulations

## Extension contracts

The public API exports `SimulationConfig`, `SimulationState`, `SimulationContext`,
`SimulationStepper`, `SimulationRunner`, `SimulationQuantity`, `quantity`, and
`SimulationResult`. New families can reuse the runner and return the shared result;
`VerletResult` and `QutipResult` specialize it. See the
[extension guide](../../../../docs/extending.md) and its executable external-family
example for the full config/model/initial-state/run workflow.

## Initial preparation

Public imports include `VerletInitialState` and `QutipInitialState`, alongside
their corresponding configs and models. Both runners accept `initial_state=`.
Preparation belongs to the simulation family, not to the integration method.

- `VerletInitialState(positions=..., velocities=...)` accepts arrays or lists;
  a scalar velocity applies to every coordinate. A flat position list means
  multiple 1D particles; nested rows mean multiple coordinates per particle.
  `.gaussian(num_points, position_std=..., velocity_std=..., seed=...)` creates
  independent samples once. The configuration must match `initial_state.num_points`.
- `QutipInitialState(state=...)` accepts a model state name or native QuTiP
  ket/density matrix. Native `Qobj` run arguments remain supported.

Constructors copy inputs, and runs use fresh copies. Classical model initializers
remain compatible, but combining an initial-state object with run-time initializer
callbacks is rejected. Named quantum preparation does not import QuTiP until used.
Initial arrays/states are captured by the existing metadata/archive path.

See the root README and `examples/simulations` for scripts. Run preparation tests
with `python -m pytest -q tests/runtime/simulations/test_initial_state.py`.

## Recording

Public recording imports come from `xscript.runtime.simulations`; `__init__.py` exports
`RunParameter`, `RunProvenance`, `make_run_metadata`, `RecordedSimulation`,
`SimulationArchive`, `save_run`, and `load_run`. Implementation modules are:

- `recorder.py`: growable RAM/disk history recorder and checkpoints.
- `provenance.py`: run parameters and reproducibility metadata.
- `archive.py`: validated NPZ save/load without pickle.

Run the tests from the project root using `python -m pytest -q tests/runtime/simulations/test_recording.py` (requires NumPy and pytest).

Disk checkpoints default to once per saved frame. Pass `checkpoint_interval=10`
to `qutip_run_sim`, `verlet_run_sim`, or a shared experiment recipe to commit
every ten saved frames. Completion and cooperative cancellation commit the final
partial batch. A process crash may lose up to nine uncommitted frames. This
storage setting is independent of scientific observation/recording selection.
Inspect `result.metadata["storage"]` for the actual mode and cadence.

`load_run(path, quantities=["energy"])` reads selected histories.
`load_run(path, mmap_directory="new-view-directory")` streams NPZ members into
NPY files using bounded memory and returns read-only memory maps. Keep the
caller-owned directory while using the arrays; slice/decimate before plotting.
Metadata arrays are also mapped. The portable NPZ schema remains unchanged.

## Compatibility notes

The former `xscript.simulations` package forwards exports to
`xscript.runtime.simulations`. Historical `.recording` and `.records` modules
alias the package API, as do the equivalent canonical paths registered in
`__init__.py`. Internal code imports directly from the implementation modules;
`_HistoryRecorder` lives in `recorder.py` and is a private helper.

The existing schema version 1 for NPZ archives and `checkpoints.json` is unchanged. Checkpoint manifests must be read by filename; after buffer growth or dtype changes, the manifest may refer to a new versioned `.npy` filename. A reader must not assume the names `steps.npy` or `quantity_0.npy` are permanent.

Replacing a disk buffer never opens NumPy's private `._mmap` property. Older files are retained until a new manifest is committed. A previous version's files may remain on disk if another process still has them open, or if an interrupted process stops before cleanup.

`save_run` now rejects histories with inconsistent frame counts, invalid dimensions, unsupported dtypes, and invalid completion fields. `load_run` also validates the histories. Neither function reconstructs models or solver state.

The archive is atomically published to its destination filename; this does not guarantee resistance to sudden power loss (which would additionally require appropriate file and directory fsync handling).
