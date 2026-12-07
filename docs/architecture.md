# Physical models, backends, and simulation runs

Xscript provides structure for physics scripts. Each model chooses its physics
and assumptions; the framework does not impose a level count or Hamiltonian.

```text
xscript/
    physics/
        base_model.py         PhysicalModel, ModelAdapter and PhysicalExperiment contracts
        pulses.py             physical square pulses and sequences
        models/               reusable physical models
            optics.py         scalar optical attenuation
            two_level.py      two-level physics and its optional QuTiP conversion
            harmonic_trap.py  classical harmonic trap and its Verlet conversion
        experiments/          physical compositions and shared run recipes
            laser_driven_atom.py  atom + laser + attenuation -> TwoLevelSystem
            pulse_sequence.py     run a physical pulse-driven TwoLevelSystem
    backends/
        arc/                  external atomic-property calculations
        qutip/
            adapters.py       shared adapter and native input container
            solver.py         native solver construction, start, step
    simulations/
        core.py               shared contracts, run loop, recording policy and stopping
        recorder.py           RAM/disk history buffers and checkpoints
        provenance.py         run inputs and reproducibility metadata
        archive.py            numerical archive save/load
        implementations/      collection of concrete simulation implementations
            qutip.py          checkpoint scheduling for the native QuTiP backend
            verlet.py         classical motion, integrators and run setup
    execution/
        worker.py             process jobs, independent of physics and simulations
    gui/
        __init__.py           lazy optional application entry point
        __main__.py           python -m xscript.gui launcher with spawn guard
        binding.py            Qt-free inspection, snapshots and frontend contracts
        forms.py              generated PyQt6 editors and change signals
        app.py                generic tabs, results and window lifecycle
        controller.py         Qt signals and process-job coordination
        recipes.py            supplied model objects and Xscript run recipes
```

## Shared machinery and simulation implementations

`simulations/core.py`, `recorder.py`, `provenance.py`, and `archive.py` provide
the machinery shared by all simulation types. Concrete simulations live under
`simulations/implementations/`, with each module owning its configuration, runtime
state, stepping integration and public run function. New simulation types belong
in that collection; shared run-control or storage behavior belongs in the parent
modules. Physical equations and model-specific conversions stay in `physics/models/`.

Implementation modules depend on the shared machinery. The shared modules do not
import concrete simulation implementations. `execution/worker.py` remains separate
because it runs arbitrary callables in background processes, including functions
that are not simulations.

The public imports from `xscript.simulations` remain available. Earlier imports
from `xscript.simulations.base_simulation`, `.recording`, `.records`, `.qutip`, and `.verlet`
are compatibility aliases registered in the package's `__init__.py`; they refer
to the same modules and classes without duplicate implementation files. New code
uses the package API for public recording names, `recorder` for the private history
helper, and `implementations.qutip` or `implementations.verlet` for concrete solvers.
The recording aliases point to the package API; internal modules import the
underlying implementations directly to avoid circular imports.

## QuTiP responsibilities

| Location | Responsibility | Does not decide |
| --- | --- | --- |
| `physics/models/two_level.py` | Define the two-level parameters and physics, alongside its conversion into native QuTiP objects. | How a simulation run records or stops. |
| `backends/qutip/adapters.py` | Call a supplied builder through the shared `QutipAdapter`. Hold its output in `QutipModel`. | Model-specific equations, initial preparation, recording, or stopping. |
| `backends/qutip/solver.py` | Construct a native solver, forward numerical options, start integration, and evolve to a requested time. | The checkpoint schedule or recording/stopping policy. |
| `simulations/implementations/qutip.py` | Use `SimulationRunner` to schedule checkpoints, maintain runtime state, evaluate quantities, and stop the run. | The model's mathematics or QuTiP's numerical integration algorithm. |

The backend has no dependency on `xscript.simulations`. The simulation module
depends on the backend. `PhysicalModel` and the adapter base have no dependency
on either execution layer or an external numerical library.

Model-specific conversions and ready-made adapters live alongside their physical
models. The ready-made adapters use Xscript's shared adapter classes, while the
external QuTiP library is loaded only during conversion or execution. Importing
or constructing a physical model does not require QuTiP. The backend imports no
specific model classes and maintains no list of supported physical models.

Import `QutipAdapter` from `xscript.backends.qutip`. It is not re-exported from
`xscript.simulations`; that package contains the run workflow.

`QutipSolver` is a small session wrapper, not an Xscript implementation of a
Schrödinger or Lindblad solver. Its `native_solver` remains accessible. A caller
can also provide an existing native solver to `qutip_run_sim`.

`VerletAdapter` lives in `simulations/implementations/verlet.py` because the Verlet integrator is
implemented by Xscript itself. It adapts a physical description into `VerletModel`
without choosing a model's equations. The generic adapter imports no concrete
physical model classes; the model-specific builder lives with its physical model.

## Adding a physical model

1. Define a subclass of `PhysicalModel`, usually a dataclass. Choose its parameters,
   physical inputs, units and approximations. Reuse existing atom/device objects
   when appropriate.
2. Keep experimental models with their examples. Put a model under `physics/models`
   when it is useful as a reusable library component.
3. Keep a named conversion function and any ready-made adapter in the model's
   module. Keep optional-library imports inside the conversion function. Reuse
   the generic execution adapter; no registry or model-specific backend changes
   are required. Simple calculations such as `OpticalAttenuation.transmit_field`
   can run directly.
4. Choose preparation, recording, stopping rules and numerical settings separately
   when assembling a simulation run.

There is no requirement that every model expose the same physical fields or that
every physical calculation be a time-stepped simulation.

## Is an adapter needed for every model?

Supplied models provide ready-made, stateless adapters:

```python
from xscript.physics.models import TwoLevelSystem, two_level_qutip

physical_model = TwoLevelSystem(rabi_rad_s=1e6, detuning_rad_s=0.0)
model = physical_model.adapt(two_level_qutip)
```

For custom conversions, the shared `QutipAdapter(build_model=...)` and
`VerletAdapter(build_model=...)` classes still accept named functions. The function
receives the physical model and returns `QutipModel` or `VerletModel`. It owns the
mathematical interpretation, including basis choice, units and approximations.

- New parameter values reuse the same builder and adapter.
- Different model classes can reuse a builder if they provide the input interface
  it expects. Inheritance is one way to express that shared interface.
- Different mathematical representations need a suitable builder. A generic
  adapter cannot infer a Hamiltonian from arbitrary dataclass fields.
- Custom adapter classes can implement `ModelAdapter` directly when a function
  is insufficient. No global registration is required.

Shared solver/adapter integration changes belong in the backend. Model-specific
conversions that use native QuTiP APIs may also need updates when those APIs change.
This is the deliberate tradeoff for keeping a model and its conversion together.
Changes to a model's physical meaning can be handled in that same module.

## Model connections and run choices

The model module and run examples have separate responsibilities:

```text
physics/models/two_level.py   physical model and its QuTiP conversion
backends/qutip/               shared adapter and solver machinery
examples/.../two_level_system.py   preparation, quantities, stopping, and plotting
```

The builder supplies a catalog of named states and observables. A run selects from
that catalog or supplies native states/operators of its own. Catalog entries are
not automatically recorded. Use `record=["population_g", "population_e"]` on
`qutip_run_sim` to select named expectations without writing callback wrappers.
One string is also accepted. Results use the selected names in `quantity_history`.
Custom `quantities` remain available alongside this selection; names must be
unique across both. Unknown names fail before the solver is constructed.
Changing the stopping threshold does not alter the Hamiltonian builder.

`TwoLevelSystem` includes optional population decay (Gamma) and pure dephasing
(gamma_phi), both nonnegative rates in 1/s. Its builder supplies
`sqrt(Gamma) * |g><e|` and `sqrt(gamma_phi / 2) * (|e><e| - |g><g|)` as collapse
operators. Under the [QuTiP Lindblad convention](https://qutip.readthedocs.io/en/stable/guide/dynamics/dynamics-master.html),
these give coherence decay at Gamma/2 + gamma_phi with no drive. Zero rates omit
their operators and preserve coherent evolution. The existing backend selects
MESolver when operators are present; no new solver or simulation module is needed.

`laser_driven_atom.py` demonstrates a physical connection:

```text
DeviceLaserGaussian
    -> peak electric field [V/m]
OpticalAttenuation
    -> transmitted electric field [V/m]
TwoLevelSystem.from_field(dipole matrix element, field, detuning)
    -> same physical model interface as manual Rabi/detuning parameters
two_level_qutip
    -> QutipModel
qutip_run_sim(initial_state=..., record=..., stop_conditions=...)
```

This is an explicit sequence of calculations. The attenuation model preserves
phase and polarization and omits spatial propagation; the atomic example omits
motion and extra levels, with decay/dephasing set to zero in this example.
`LaserDrivenAtom` implements `PhysicalExperiment.build_model()`, returning the
constructed `TwoLevelSystem` before any simulation is run. Its `run_example()`
delegates to `physics.experiments.run_laser_experiment`, which builds the model,
adapts it, and selects preparation and recorded quantities. Scripts and GUI
recipes share this path. Physical inputs are edited directly; the recorder
snapshots the supplied provenance without choosing parameters.
More detailed models need correspondingly richer
inputs/outputs with documented coordinates, units and time dependence. Coupled
time evolution would need an explicit synchronization or joint-model design.

## The same pattern for classical motion

The harmonic-trap example follows the corresponding classical path:

```text
HarmonicTrap(mass_kg, omega_rad_s, center_m)
    -> trap.adapt(harmonic_trap_verlet)
VerletModel(accelerations=...)
    -> verlet_run_sim(position_fn=..., velocity_fn=..., quantities=...)
VerletResult
```

`HarmonicTrap` describes independent particles in a one-dimensional quadratic
potential. Its builder supplies a(x) = -omega²(x-center); it rejects simulation
states with more than one position coordinate per particle. It does not describe
internal quantum states, and `TwoLevelSystem` does not have a Verlet adapter.

The existing direct Verlet workflow is preserved. Initializers can be set on
`VerletModel` as before or passed to `verlet_run_sim`, where supplied initializers
take precedence. Both must be available; the runner does not silently choose an
initial position or velocity. Run-time quantities, actions and stopping conditions
extend the corresponding model entries, with model entries first. Position,
velocity and escape status are recorded by default; `record` selects a subset,
and `record=()` disables these built-ins. Quantity names must be unique.

Numerical stepping stays in `simulations/implementations/verlet.py`. The default
`method="velocity_verlet"` is second order for position/time-dependent
accelerations. `method="midpoint"` integrates position and velocity together with
explicit second-order Runge–Kutta, supporting velocity-dependent damping. This
method is not symplectic. Acceleration callbacks are deterministic and read-only;
random kicks belong to once-per-step actions, not to integrator evaluations.

See `examples/simulations/verlet/harmonic_trap.py` for preparation and energy
recording, and `examples/simulations/verlet/harmonic_osci.py` for the existing
direct callback-composition workflow. These examples do not couple classical
motion to quantum evolution or synchronize two solvers.

## Run control and execution

`SimulationRunner.run` accepts optional progress and cancellation callbacks.
`SimulationProgress` contains only counters and an optional finish reason;
it exposes no mutable physical state. The runner throttles ordinary notifications
by wall time and always reports the terminal reason. Cancellation is checked at
checkpoints and cannot interrupt a backend step. The final complete checkpoint is
recorded when cancelling, including when it falls between scheduled saves.

`SimulationOutcome` carries the common runner output and supports legacy
three-value unpacking. `QutipResult` and `VerletResult` expose `finish_reason` and
`metadata` alongside their existing data. Natural completion or the step limit
means `completed`, user stopping conditions mean `stopped`, and cancellation means
`cancelled`. At a checkpoint cancellation takes precedence over other stop reasons.
Exceptions propagate; a failed step does not pretend to be a completed run.

`execution.ProcessWorker` uses a standard-library process executor, a local pipe
per job for cancellation, and a manager for bounded progress queues. Pipe polling
avoids a manager RPC at each numerical checkpoint. Parent endpoints are closed
when the future finishes; child endpoints are closed when the callable exits.
It imports no physics, simulation, or GUI
modules. Its default spawn context does not change the application's global start
method. A task may be an ordinary importable function or accept `JobContext` first
when submitted with `with_context=True`. Backend objects and closures are built
inside the task from serializable inputs. Progress is bounded to one pending value.

Its ordered `map` consumes inputs lazily and limits pending jobs. Parameter-grid
construction and batching remain in `tools/tools_scan.py`; that module delegates
execution to the existing worker. This keeps physics and scan-specific data out
of the executor. Map/scan cancellation requests cancellation of submitted jobs;
ordinary callables already executing must finish their current batch.

Worker status describes execution of the callable. A returned partial simulation
is a completed job whose result says `cancelled`. Queued cancellation and a raised
`JobCancelled` have no result. Errors and serialization failures are exposed by the
job's future. Shutdown waits for active jobs and optionally requests cancellation;
uncooperative functions cannot be forcibly interrupted through this API. The
optional desktop controller polls these handles off the UI thread and delivers
notifications to the main Qt event loop.

## Desktop GUI boundary

`gui/` is an optional application layer. Imports flow from the GUI into the
existing public physics, simulation, execution and plotting APIs. None of those
modules imports the GUI. Importing `xscript.gui`, its bindings, or its recipes loads
neither Qt nor Matplotlib. The `gui` installation extra supplies PyQt6; quantum
calculations additionally require the existing `qutip` extra.

The initial division is deliberately small:

- `binding.py` uses only the standard library. `ModelBinding` inspects initialized
  dataclasses into parameter descriptions, parses edits, and rebuilds snapshots
  with `dataclasses.replace`. Existing constructors validate each nested object.
  `ModelDefinition` supplies a tab title, model, optional settings, and optional
  runner. `ExperimentSnapshot` and `RunView` are frontend-independent data contracts
  containing model/settings inputs and display results.
- `forms.py` translates parameter descriptions into Qt editors. It automatically
  connects each editor's change signal to its dotted field path. Nested dataclasses
  and fixed-length sequences of dataclasses become expandable groups;
  enums/literals become choices; optional scalars can
  be unset. Numerical text editors accept scientific notation without rounding
  tiny physical values to zero. No model-specific widgets or field lists live here.
- `app.py` owns tabs, displayed status and figure lifecycle. It accepts a sequence
  of ModelDefinition objects and knows no model classes, parameters or equations.
  Each tab retains its own draft and result; edits invalidate only that result.
  Run details displays a read-only metadata snapshot, summarizing large arrays.
- `controller.py` accepts an importable `(JobContext, request)` function and plain
  input data. It owns one active job and delivers progress, results, errors and
  completion through Qt signals. It knows no physical model or window layout.
- `recipes.py` is the Xscript-specific composition layer: it supplies initialized
  examples and chooses adapters, preparation, solver settings and plotted quantities.
  Experimental calculations delegate to `physics.experiments`.
  Worker functions receive validated model/settings snapshots and return RunView
  with plain arrays/metadata. Native backend objects never cross into the frontend,
  so receiving a quantum result does not load QuTiP or plotting in the GUI process.

Dataclass field metadata can supply `label`, `unit`, `description` and `readonly`; it contains
no Qt types and remains optional. Without metadata, names and native values are
used directly. Reflection does not infer a different unit or physical coupling.
Public ClassVar data (including atomic constants) and non-init fields are read-only.
Private fields/backend caches and properties are not traversed or evaluated.
Arrays, mappings, ordinary callables and cyclic references have read-only displays.
Callable dataclasses such as `PulseSequence` expose their declared fields. Sequence
length is fixed for now; add/remove controls, custom editors, and mutable shared
object graphs are future extensions.

An atom/device group appears only when the supplied object actually contains that
relationship. The optical-tweezer example demonstrates this with its existing
`atom` and `laser` fields. The binding does not invent an atom for TwoLevelSystem,
whose current inputs are already reduced physical parameters. Available species
or device-type replacement requires explicitly supplied alternatives in a future
selector; reflection does not import every subclass or instantiate unknown objects.

The controller's coordinator thread owns ProcessWorker startup, polling and
shutdown; CPU work remains in the spawned process. This keeps both calculation
and process-management waits out of the GUI event loop. Widgets and plotting are
used only on the main thread. Each run currently gets one worker, which is closed
before the controller announces completion. Worker-pool reuse is a future decision
to make from representative profiling, rather than a second execution framework.

Inputs are disabled while a job is active. Editing them afterwards invalidates
the plot action; figures already opened keep their original data and labels.
Running cancellation retains partial results when supplied by the simulation.
Window closing requests cancellation and postpones destruction until the job and
worker have exited. After an external event-loop exit, a final cleanup wait keeps
a running coordinator thread from being destroyed prematurely.

To add another model, pass an initialized dataclass through ModelDefinition;
fields, groups and signals require no manual wiring. A definition without a runner
is an editor with Run disabled. To execute it, supply an importable
`runner(job_context, snapshot)` returning RunView; progress uses the small
SimulationProgress notification already accepted by ProcessWorker. The recipe is
explicit because fields cannot specify a unique solver, preparation or observable.
Keep physical equations in `physics/models`, shared run behavior in `simulations`,
and generic process management in `execution`. The current tabs represent independent
models; stacking/coupling and shared live objects remain future work. The Qt form renderer can be replaced while retaining the binding and
recipe contracts.

## Provenance and archives

The runner owns when to record, while `recorder.py` owns how histories are stored.
`RecordingPolicy` lives in `core.py` alongside the run loop. It combines periodic
steps, explicit steps, read-only conditions and changes in a named quantity. Its
`at_times` constructor maps requested physical times onto a supplied checkpoint
grid; it does not influence integration. The runner owns comparison state so
one policy can be reused. Every saved frame resets the quantity-change reference.
Conditions are evaluated after actions; initial and terminal frames are mandatory.
Both concrete run functions pass the same policy through unchanged and snapshot
it in metadata. Config.save_every supplies the policy only when none is explicit.

The private recorder preallocates known schedules. Event/change schedules grow
buffers geometrically with a maximum of num_steps + 1 frames, rather than reserving
every possible frame in advance. Growth and dtype promotion share the same buffer
replacement path for RAM and NPY files. It checks stable shapes, and finished RAM
arrays are trimmed in place.
Supplying `recording_directory` uses memory-mapped NPY buffers in a new directory;
`checkpoints.json` identifies the valid frame count and quantity filenames after
each save. All buffers are flushed before that manifest is replaced. These are
working histories, not a second archive format or a resumable solver checkpoint.
`save_run` remains the portable export with metadata and physical times.

Physical inputs are supplied as `RunProvenance` with named `RunParameter` values,
units, and sources. A script/revision identifier and optional RNG seed document
the recipe; neither changes the physical model or seeds global generators.
The run entry points snapshot initial preparation, numerical configuration,
installed versions and actual backend settings before integration. Native solver
overrides are recorded separately from requested configuration. Inference of
physical parameters from arbitrary operators or closures is deliberately avoided.

`save_run` writes an atomic NPZ file containing numerical histories and a versioned
JSON manifest. `load_run` disables pickle and returns a data-only `SimulationArchive`.
Metadata snapshots detach arrays and dataclasses from their live inputs; opaque
Python objects are marked as references that were not serialized. Dense preparation
arrays use NPZ storage; JSON describes their locations and complex scalar values.
Sparse QuTiP preparations use CSR component arrays with shape and format metadata,
so provenance capture does not densify a large density matrix. Callers may omit
state data with `capture_initial_state=False`; dimensions, type and an explicit
`captured=False` flag remain. Existing dense preparation arrays remain supported.
Archives do not rebuild solvers, restore native
final states, or execute scripts. Reproduction requires the supplied provenance
and the referenced implementation; omitted provenance stays visibly absent.

## Utility imports and shared calculations

`tools/__init__.py` provides lazy public exports, with type-checking imports and
`__dir__` support for discoverability. Importing numerical utilities or devices
does not initialize Matplotlib. Scan plotting imports its plotting helper only
when requested. Shared finite/sign validation remains in `tools_math.py`;
atom-specific quantum-number rules remain in `atoms/models.py`. Trap-frequency
methods share their curvature calculation inside `device_optical_tweezer.py`.
No additional runtime modules are needed for these responsibilities.

## Physical experiments and pulses

`PhysicalExperiment` lives beside `PhysicalModel` and `ModelAdapter` in
`physics/base_model.py`. Its sole contract, `build_model()`, composes physical
inputs into a `PhysicalModel`. It owns no solver or run state. The concrete
`LaserDrivenAtom` in `physics/experiments/laser_driven_atom.py` combines an atomic
transition, laser and attenuation into a two-level model. A separate run function
in the same module selects adaptation, preparation, numerical configuration and
recording. This keeps the base interface small and usable without a solver.

`TwoLevelSystem` also accepts a deterministic Rabi-frequency callable. Its builder
uses native QuTiP coefficients with conjugate forward/reverse couplings.
`physics/pulses.py` describes a single channel of ordered, non-overlapping square
pulses. It depends only on the standard library and has no hardware or GUI imports.
`physics/experiments/pulse_sequence.py` runs such a model, deriving the duration
and solver step bound from its pulses. Ramsey remains an example of this recipe.

There is no general experiment graph, stage scheduler or coupled-model engine.
Future compositions can first use explicit Python construction steps; introduce
a shared sequence contract only after concrete experiments establish its needs.
Calibration sources, parameter override/resolution, unit-selection machinery and
voltage-program compilation were removed from the former top-level `experiments`
package. Revisit them through the [deferred-work TODOs](TODO.md).

See the [experimental workflow guide](experimental-workflows.md) for examples.
