# Extending Xscript

Use the same workflow for each simulation family:

```python
physical_model = experiment.build_model()   # Or construct a physical model directly.
model = physical_model.adapt(adapter)
config = FamilyConfig(...)
initial = FamilyInitialState(...)
result = family_run_sim(config, model, initial_state=initial)
```

`FamilyConfig` and `FamilyInitialState` are placeholders for the concrete family's
typed inputs. They expose its actual requirements in constructors and editor
completion. There is no universal parameter dictionary or automatic model lookup.
A quantum state and a particle cloud have different requirements; their roles in
the workflow are the same.

For a complete, executable authoring blueprint, read
[`examples/extensions/decay.py`](../examples/extensions/decay.py). It defines an
experiment, physical model, adapter, config, initial state, stepper, and run
function outside the library. It uses the public shared runner and result class.
Ordinary users only need the short construction and run sequence in its `main()`.
The examples under [`examples/simulations`](../examples/simulations) demonstrate
using the existing families.

## Give each input one owner

| Input | Owner | Example |
| --- | --- | --- |
| Physical constants, equations and approximations | Physical model | Mass, angular frequency, Hamiltonian terms |
| Connected physical components and their assumptions | Experiment | Atom, transition, laser and attenuation |
| Translation into a numerical representation | Adapter | Acceleration callbacks or QuTiP operators |
| Numerical method and observation grid | Family config | Step count, time spacing, tolerances |
| Preparation at the initial time | Family initial state | Positions/velocities, ket/density matrix |
| What to observe and when to retain it | Run arguments / `RecordingPolicy` | Populations, energy, selected times |
| Progress, cancellation, storage | Optional run arguments | GUI callbacks, disk recording directory |
| Explanation of physical inputs and their sources | Optional `RunProvenance` | Measurement source, assumptions, recipe |

Define physical parameters as named, typed fields, normally on a dataclass. Put
units in field names, docstrings, and optional `field(metadata={"unit": "..."})`
for the editor. Validate values and relationships in constructors. Define sign
conventions and coordinate frames explicitly. Do not copy the same physical
parameter into a config or preparation object to make it editable in two places.

Prefer frozen input objects. If inputs contain arrays, copy them at the boundary;
`frozen=True` alone does not freeze array contents. Every run creates fresh mutable
runtime state. Changing one run's state must not change its preparation or another
run. Keep random sampling in explicit preparation factories with an explicit seed;
constructing an adapter must not randomly prepare a system.

Existing `VerletConfig.num_points` must agree with the prepared particle count;
the runner rejects mismatches. Verlet's `dt` is an integration step in seconds.
QuTiP's `dt_s` is the spacing between observation checkpoints; its native solver
chooses internal integration steps. A common workflow does not make these two
quantities numerically interchangeable.

## Adding physics to an existing simulation

1. Define a `PhysicalModel` with its equations and validated physical inputs.
2. Write a builder returning `VerletModel` or `QutipModel`. Wrap it in
   `VerletAdapter` or `QutipAdapter` and expose a named adapter instance beside
   the physical model.
3. Use the existing family config, preparation and run function. Add a scientific
   reference test, including the assumptions that matter for that model.

An adapter translates physics only. It must not launch jobs, choose random
preparation, create output directories or run a solver. A single physical model
may have multiple adapters for different mathematical representations.

The classical runtime supports multiple coordinates per particle; the bundled
`HarmonicTrap` deliberately imposes its own one-dimensional assumption. The
quantum runtime has no two-level requirement: a custom model can supply larger
Hilbert spaces, named states, collapse operators and observables. The two-level
assumptions live in `TwoLevelSystem` and its scientific recipes.

## Adding an experiment

Subclass `PhysicalExperiment[YourModel]`. Declare its physical components and
implement `build_model()`. Check that components agree about polarization, frame,
species and units where relevant. Recheck mutable device inputs when building.
Use ordinary explicit composition until a real use case needs a graph.

A run recipe is a separate function. It accepts a config and `initial_state`,
builds/adapts the physical model, then delegates to a family run function. It
returns a scientific result. It may supply useful defaults, but must expose and
document them. Record effective values after any numerical policy is applied.

For example, `run_pulse_experiment(system, config, initial_state=...)` now accepts
an explicit `QutipConfig` like the other quantum recipes. Its legacy
`num_steps`/`save_every` shortcut creates a config covering the entire sequence.
Passing both forms is an error. The recipe caps the integration step using
`steps_per_pulse`, preserves a tighter caller-supplied `max_step`, and leaves the
original config unchanged. The explicit config controls the observation window.

Recipes use supplied provenance unchanged; otherwise they supply their default
physical description. Provenance is a record of inputs, not a parameter resolver
or a prerequisite for solving the equations. Configuration, preparation and
effective backend settings are captured separately. A caller-supplied native
QuTiP solver is an advanced override: its physics and options remain authoritative.

## Adding a simulation family

The extension example demonstrates these responsibilities:

1. A config derived from `SimulationConfig` adds numerical settings and validates
   them after calling the base validation.
2. A typed preparation object declares all required initial data. The run
   function validates compatibility with the config and numerical model.
3. A mutable `SimulationState` holds the evolving state. A stepper implements
   `step(state, context)` and advances one complete checkpoint.
4. The run function creates a fresh state/stepper and delegates to
   `SimulationRunner`. It supplies quantities, actions if supported, stopping
   conditions and optional recording policy. It forwards progress, cancellation
   and disk settings through the existing runner.
5. It returns `SimulationResult`, or a subclass with convenient properties,
   using the actual checkpoint times and `make_run_metadata` snapshots.

These are public imports from `xscript.runtime.simulations`; an external family
does not need to modify the core or register itself. Inside Xscript, numerical
families belong under `runtime/simulations/implementations`, physical equations
under `physics/models`, and experiment compositions under `physics/experiments`.
Public re-exports are optional convenience wiring, not runtime dispatch.

The runner owns initial/final recording, stop/cancel ordering, progress reporting,
quantity caching, storage growth and checkpoint commits. Reuse it instead of
copying a run loop. It mutates the state supplied to `run`; creating that fresh
state is the family run function's responsibility. The core's callbacks receive
`(state, context)`. Family helpers may adapt this to `(state, time_s)` as the
existing quantum and classical helpers do.

Keep observations and stopping callbacks read-only; state changes belong in a
stepper or supported actions. Native solvers that advance adaptively can still
implement a stepper by evolving to the next requested observation time.

Results retain numerical histories and the live final state. `save_run` accepts
the shared result and other objects satisfying `RecordedSimulation`; `load_run`
returns an archive of histories and metadata. An archive does not recreate a
solver, execute a recipe, or implement restart. Disk writes remain opt-in through
`recording_directory` or `save_run`.

## Execution and editing

A simulation runs synchronously by default. A caller can submit an importable
function to `ProcessWorker`; construct native solvers and local callbacks inside
that function when they cannot cross a process boundary. Pass job progress and
cancellation hooks only in that execution wrapper. Physics and simulation inputs
do not need to know about jobs.

The editor inspects dataclass inputs rather than dispatching on physical model
names. A new input bundle can contain an experiment, config and preparation.
Scalar fields, enums, nested dataclasses and fixed sequences of dataclasses can
be edited through `ModelBinding`. Snapshots run constructor validation again.
Arrays, arbitrary mappings and callables currently remain read-only. Adding a
workbench tab also requires a `ModelDefinition`, a runner producing a `RunView`,
and any desired presentation metadata; defining a physical model alone does not
automatically create its UI.

## Evidence and current limits

[`test_extensions.py`](../tests/runtime/simulations/test_extensions.py) exercises
the external decay family against an analytic solution, repeated preparations,
zero-step runs, stopping/cancellation, custom recording, disk commits, archives,
a spawned worker, and dataclass editing. It also checks a custom three-level
decay model through the unchanged quantum backend and a two-dimensional physical
model through the unchanged classical backend. These complement the existing
physics, recording, execution and offscreen GUI tests.

This supports extending the current architecture with additional independently
run models and iterative simulation families. It is not evidence that every
future numerical problem already fits:

- Recorded quantities must be numerical and keep a fixed shape within a run.
  Adaptive meshes or variable particle counts need a representation/storage decision.
- Coupled solvers and multistage experiments need explicit synchronization and
  state-transfer semantics. There is no general coupling engine or stage scheduler.
- Shared editable equipment requires reference identities and invalidation rules;
  the current editor deliberately accepts independent trees, not component graphs.
- Units and conventions are explicit but not automatically converted at every
  boundary. Calibration resolution, parameter sweeps and hardware compilation
  are not generic workflows yet.

For each new family, test an independent scientific reference, input rejection,
repeatability and the shared run lifecycle. Numerical correctness and agreement
with an experiment must be established for that specific model.
