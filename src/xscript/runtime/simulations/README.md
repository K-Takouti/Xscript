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
  independent samples once. `.from_functions(num_points, position_fn=..., velocity_fn=...)`
  evaluates per-particle initializers once. The prepared arrays own particle count;
  ordinary `VerletConfig` calls omit `num_points`.
- `QutipInitialState(state=...)` accepts a model state name or native QuTiP
  ket/density matrix. State names and native `Qobj` run arguments are also accepted
  directly; the quantum family resolves every form through the same preparation path.

Constructors copy inputs, and runs use fresh copies. Classical model initializers
remain compatible, but combining an initial-state object with run-time initializer
callbacks is rejected. Named quantum preparation does not import QuTiP until used.
Initial arrays/states are captured by the existing metadata/archive path. Legacy
callback inputs require `config.num_points` and convert into `VerletInitialState`
before runtime initialization. If an explicit preparation is combined with this
optional count constraint, counts must match. No default count is inserted into
the caller's config.

The [initialization ownership table](../../../../docs/extending.md#initialization-has-one-owner-per-task)
defines the boundary between preparation, simulation setup, backend startup and
shared run control. `SimulationRunner.recording_policy` supplies the effective
policy for metadata and execution; families do not reimplement recording defaults.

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

## Imports and archive format

Version 0.2.0 removes the former `xscript.simulations` package and the alias modules
`recording`, `records`, `base_simulation`, `qutip`, and `verlet`. Public imports
come from `xscript.runtime.simulations`; concrete solvers live in `implementations`.
Internal code imports directly from the implementation modules;
`_HistoryRecorder` lives in `recorder.py` and is a private helper.

The existing schema version 1 for NPZ archives and `checkpoints.json` is unchanged. Checkpoint manifests must be read by filename; after buffer growth or dtype changes, the manifest may refer to a new versioned `.npy` filename. A reader must not assume the names `steps.npy` or `quantity_0.npy` are permanent.

Replacing a disk buffer never opens NumPy's private `._mmap` property. Older files are retained until a new manifest is committed. A previous version's files may remain on disk if another process still has them open, or if an interrupted process stops before cleanup.

`save_run` now rejects histories with inconsistent frame counts, invalid dimensions, unsupported dtypes, and invalid completion fields. `load_run` also validates the histories. Neither function reconstructs models or solver state.

The archive is atomically published to its destination filename; this does not guarantee resistance to sudden power loss (which would additionally require appropriate file and directory fsync handling).

## Experiment-level continuation

Observation archives retain their existing meaning. Physical quantum states use
`QuantumCheckpoint` from `xscript.runtime.backends.qutip`; portable experiment
bundles use `save_experiment_run` / `load_experiment_run` from
`xscript.physics.experiments`. See the [workflow guide](../../../../docs/experiment-workflows.md)
for stage dependencies, explicit representation changes, and saved reruns.

Recipe results now retain automatic `physical_provenance` independently of caller
annotations. Native solver metadata captures constant effective generators and
explicitly identifies time-dependent or opaque inputs that cannot be replayed
from raw metadata alone.
