# Xscript

> **Status: Alpha - usable, but still in early development.**

Xscript is a Python toolkit that simplifies writing physics scripts.

**Goal:** Instead of switching between unrelated Python libraries, describe your physical system directly and let Xscript handle the underlying calculations.

## Package organization

Implementation code has four homes:

| Package | What belongs here |
| --- | --- |
| [`xscript.physics`](src/xscript/physics) | Atoms and atomic providers, devices, models, experiments, constants, unit conversions and physical conventions. |
| [`xscript.runtime`](src/xscript/runtime) | Simulation configs and initial states, numerical integration, recording, archives, solver integrations and process workers. |
| [`xscript.application`](src/xscript/application) | The optional desktop GUI, its presentation metadata, controllers and application recipes. |
| [`xscript.tools`](src/xscript/tools) | General fitting, plotting, mathematics, signals, random sampling, scans and file helpers. |

For example:

```python
from xscript.physics.atoms import RB85
from xscript.physics.models import HarmonicTrap
from xscript.runtime.simulations import VerletConfig, VerletInitialState
from xscript.tools import plot_line
```

Version 0.2.0 uses only the four areas above. Legacy import modules have been
removed. See the [0.2.0 migration guide](docs/migration-0.2.md) for replacement
paths and the impact on older scripts and pickles. Atomic-property providers live
under `physics.atoms.backends`, and numerical solvers under `runtime.backends`.
Tests mirror the implementation areas.
See the [source guide](src/xscript/README.md) for where to add new functionality.
For the config/model/initial-state workflow and a tested blueprint for new models,
experiments and simulation families, see the [extension guide](docs/extending.md).
For a shorter path that reuses existing physics and run recipes, follow
[connecting physical models into an experiment](docs/experiments.md).

---

## Installation

Xscript requires Python 3.9 or newer and Git.

ARC is optional. The configured ARC backend dependency requires Python 3.10 or newer.

### Standard installation

Install Xscript directly from GitHub without ARC:

```bash
python -m pip install "xscript @ git+https://github.com/TU-Darmstadt-APQ/Xscript.git"
```

This installs Xscript and its core dependencies: NumPy, SciPy, and Matplotlib.

ARC is not installed with the standard installation.

### Installation with ARC

To include the ARC backend:

```bash
python -m pip install "xscript[arc] @ git+https://github.com/TU-Darmstadt-APQ/Xscript.git"
```

### Installation with QuTiP

QuTiP is optional and is installed separately from ARC:

```bash
python -m pip install "xscript[qutip] @ git+https://github.com/TU-Darmstadt-APQ/Xscript.git"
```

For a local checkout, use `python -m pip install -e ".[qutip]"`.

### Optional PyQt6 desktop controls

For a local checkout, install the GUI and the optional QuTiP backend for quantum runs:

```bash
python -m pip install -e ".[gui,qutip]"
python -m xscript.application.gui
```

The installed launcher is also available as `xscript-gui`. Use the same Python
environment for installation and launching. `gui` adds PyQt6 as an optional
dependency; numerical scripts do not import or require Qt.

The workbench generates independent tabs from supplied model objects. Its initial
catalog contains a two-level system, a harmonic trap, an optical tweezer, a
laser-driven atom, and Ramsey pulses. A searchable module navigator follows the
actual object hierarchy. Cards identify instruments, setups, experiments, physical
models, atomic inputs, pulses, and run settings with role labels and colors.
Choose a module to edit its parameters; connection links show the declared flow
between inputs and let you navigate directly to either end. Classical calculations work with the `gui`
extra alone; quantum calculations also need `qutip`, and the laser-driven atom
needs `arc` for its estimates (`pip install -e ".[gui,qutip,arc]"`).

![Module roles, navigation and declared connections in the workbench](docs/images/workbench-modules.png)

- **Run** executes the selected model's registered calculation in the existing process worker.
- **Cancel** requests cancellation at the next observation checkpoint. Returned
  partial results remain available to plot. An unresponsive job is terminated
  after a five-second grace period; forced cancellation has no returned result.
- **Plot** opens a separate figure using the existing `plot_line` and `plot_show`
  tools. The controls window contains no embedded Matplotlib canvas; plotting is
  loaded only when requested.
- **Run details** shows the completed run's physical inputs, units, and numerical settings.

Editing parameters invalidates only that tab's result. Inputs use native model
units and scientific notation, preserving very small values such as atomic masses.
Each run rebuilds a validated snapshot through the existing constructors and
records its inputs and object types with provenance. Original objects are not mutated.
Edit physical values directly on the model. In the Ramsey tab, pulse amplitudes,
durations and phases belong to the model; settings control numerical sampling.
Scripts and GUI runs share the recipes in `xscript.physics.experiments`.
See the [composition contracts](docs/architecture.md#composition-contracts).
Progress and errors appear in the window. Closing during a run cancels it and waits
asynchronously for worker shutdown; other windows remain responsive.

The desktop code lives in [src/xscript/application/gui](src/xscript/application/gui): `binding.py` inspects
dataclasses without Qt; `presentation.py` describes module roles and connections;
`forms.py` generates navigation, cards, editors and change signals; `app.py` manages
tabs and results; `controller.py` manages jobs; and `catalog.py` / `recipes.py`
describe and connect the supplied examples. See the
[architecture guide](docs/architecture.md#desktop-gui-boundary) for the binding contract.

Any initialized dataclass model can be displayed without writing widget code:

```python
from xscript.application.gui.app import run
from xscript.application.gui.binding import ModelDefinition
from xscript.physics.models import OpticalAttenuation

if __name__ == "__main__":
    run([ModelDefinition("Attenuator", OpticalAttenuation(power_transmission=0.8))])
```

This example is an editor. To enable Run, supply `settings=...` and an importable
`runner(job, snapshot)` that returns `RunView`. The object structure determines
the controls, not which physical calculation or solver to run. Field metadata may
optionally supply `label`, `unit`, and `description`; no Qt annotations are needed.
Public declared constants are read-only, and private caches/properties are not
evaluated. Fixed-length sequences of dataclasses generate numbered modules, including
callable pulse dataclasses. Arrays and ordinary function callbacks remain read-only.

Optional `ModelDefinition.presentation` metadata can describe a module without
changing its physics class or writing widget code:

```python
from xscript.application.gui.presentation import ModulePresentation, ModuleRole, PresentationCatalog

presentation = PresentationCatalog(by_type={
    OpticalAttenuation: ModulePresentation(
        ModuleRole.MODEL, "Attenuator", "Transmit a fraction of the incoming optical power."
    ),
})
definition = ModelDefinition(
    "Attenuator", OpticalAttenuation(power_transmission=0.8), presentation=presentation,
)
```

Type descriptions apply to subclasses. `by_path` overrides a particular module;
`ModuleConnection(source, target, label)` documents a connection using the same
dotted paths as the binding. Connection paths are validated when building the form.
They describe the recipe; they do not execute or infer physical coupling.

### Development installation

Clone the repository and install Xscript in editable mode with the development tools:

```bash
git clone https://github.com/TU-Darmstadt-APQ/Xscript.git
cd Xscript

python -m pip install -e ".[dev]"
```

To also install the ARC backend:

```bash
python -m pip install -e ".[dev,arc]"
```

### Examples

Example scripts are available in the `examples/` directory.



## Selling points

### Physical constants that look like physical constants

Physical constants should be easy to recognize, easy to read, and easy to inspect.

Xscript uses clear uppercase names and includes descriptions, values, and units that appear when you hover over a constant in your editor.

```python
from xscript.physics.constants import C, HBAR, K_B
```

![Hovering over HBAR shows its value, units, and description](docs/images/constants-hover.png)

Values come from `scipy.constants`, so Xscript keeps the familiar scientific foundation while making your scripts easier to read.

### Stop rewriting unit conversions

Physics scripts constantly jump between wavelengths, frequencies, energies, temperatures, and power units.

Instead of remembering conversion factors or rewriting the same expressions, start typing `convert_` and let your editor show the available functions.

```python
from xscript.physics.units import *

frequency_hz = convert_nm_to_hz(780.0)
energy_ev = convert_hz_to_ev(frequency_hz)
```

![Editor autocomplete displaying available convert_ functions](docs/images/conversion-autocomplete.png)

Each function name tells you what goes in and what comes out.

### Plot without setting up Matplotlib

Do not waste time manually creating figures, axes, labels, and layouts.

```python
from xscript.tools import plot_line, plot_show

wavelength_nm = [780, 800, 820]
trap_depth_mk = [1.2, 1.0, 0.8]

plot_line(
    wavelength_nm,
    trap_depth_mk,
    x_label="Wavelength (nm)",
    y_label="Trap depth (mK)",
)

plot_show()
```

Xscript handles the common Matplotlib setup for you. Direct Matplotlib access remains available when you need more control.

![Editor autocomplete displaying available convert_ functions](docs/images/tools-plot.png)

### Other tools

Xscript includes practical tools for common physics calculations and data analysis.

Import the tools once:

```python
from xscript.tools import *
```

Then start typing a prefix and let your editor suggest the available functions:

- `extract_`: Extract peaks and other features from data.
- `fit_`: Fit data without dealing with the underlying SciPy syntax.
- `func_`: Access common mathematical and physical functions.
- `plot_`: Create plots without manually configuring Matplotlib.
- `random_`: Generate random samples and simulated data.
- `scan_`: Run parameter scans with minimal setup.

Each function name describes what it does, making the available tools easy to discover through autocomplete.

### Fit a baseline and estimate residual noise

The [signal example](examples/tools/signals.py) connects the existing tools into
one workflow: exclude known peak regions with `extract_baseline_mask`, choose a
baseline model, fit only those background samples with `fit_model`, evaluate the
baseline on the full axis, and apply `signal_noise_mad(residuals, mask=mask)`.
`FitResult.residuals` provides the background-only fit residuals for inspection.
The example uses a linear drift with synthetic noise; choosing the baseline model
and exclusion widths for a real experiment remains an explicit analysis choice.

```bash
python examples/tools/signals.py
```

### Atoms described by their physics

Define an atom once, then access its physical properties, transitions, quantum states, and atomic calculations through one consistent interface.

```python
from xscript.physics.atoms import AtomicTransition, RB85,RB87

atom = RB85()

print(atom.mass_kg)
# 1.40999344065e-25

print(atom.D1.wavelength_nm)
# 794.979014933

print(atom.D2.linewidth_hz)
# 6066600.0
```

Describe atomic levels using their quantum numbers:

```python
ground = atom.level(n=5, l=0, j=0.5)
excited = atom.level(n=5, l=1, j=1.5)

transition = AtomicTransition(
    name="D2 transition",
    initial=ground,
    final=excited,
)
```

Xscript provides the allowed magnetic and hyperfine quantum numbers:

```python
print(ground.label)
# 5S1/2

print(ground.allowed_mj_values)
# [-0.5, 0.5]

print(ground.allowed_f_values)
# [2.0, 3.0]
```

Generate the corresponding states directly:

```python
hyperfine_ground = ground.levels_f[3]

print(hyperfine_ground.label)
# 5S1/2, F=3

stretched_ground = hyperfine_ground.levels_mf[3]

print(stretched_ground.label)
# 5S1/2, F=3, mF=3
```

Or define a state explicitly:

```python
stretched_ground = atom.level(
    n=5,
    l=0,
    j=0.5,
    f=3,
    mf=3,
)
```

The same atom provides direct access to atomic calculations:

```python
atom.energy_ev(ground)
atom.hfs_coefficients_hz(ground)
atom.hyperfine_shift_hz(hyperfine_ground)
atom.lifetime_s(excited)
```

---

## Laboratory instruments as objects

Instead of scattering laser parameters across unrelated variables, define the instrument once:

```python
from xscript.physics.devices import DeviceLaserGaussian

laser = DeviceLaserGaussian(
    name="Optical tweezer",
    wavelength_nm=852.0,
    power_mw=20.0,
    waist_um=1.2,
    polarization=0,
)
```

Its relevant properties are immediately available:

```python
laser.frequency_hz
laser.omega
laser.waist_m
laser.rayleigh_range_m
laser.intensity_peak_w_m2
laser.electric_field_amplitude_v_m
```

Evaluate the beam away from its focus:

```python
intensity = laser.intensity_w_m2(
    rho_m=0.5e-6,
    z_m=2.0e-6,
)

radial_gradient, axial_gradient = (
    laser.intensity_gradient_cylindrical_w_m3(
        rho_m=0.5e-6,
        z_m=2.0e-6,
    )
)
```

### Combine an atom and a laser into an optical tweezer

Build an optical tweezer from the physical objects you already defined:

```python
from xscript.physics.devices import DeviceOpticalTweezer

tweezer = DeviceOpticalTweezer(
    laser=laser,
    atom=atom,
)
```

Use the atom's D1 and D2 lines to calculate the trapping potential:

```python
trap_minimum_j = tweezer.trap_potential_minimum_alkali_j()
```

Calculate the trapping force at another position:

```python
radial_force_n, axial_force_n = tweezer.trap_force_alkali_n(
    (0.5e-6, 2.0e-6)
)
```

For a stable red-detuned trap, obtain the approximate radial and axial angular trap frequencies:

```python
radial_frequency_rad_s = tweezer.trap_frequency_radial()
axial_frequency_rad_s = tweezer.trap_frequency_axial()
```


### Prepare a simulation explicitly

A run has three inputs: the **model** defines the equations, the **initial state**
defines the preparation, and the **config** defines the numerical settings.
Each simulation family has its own typed initial-state class, just like its config.
Constructor signatures show which inputs are needed; no initializer functions
are needed for ordinary runs.

```python
from math import pi
from xscript.physics.experiments import run_harmonic_experiment
from xscript.physics.models import HarmonicTrap
from xscript.runtime.simulations import VerletConfig, VerletInitialState

trap = HarmonicTrap(mass_kg=1.40999344065e-25, omega_rad_s=2 * pi * 1e3)
initial_state = VerletInitialState(
    positions=[0.5e-6, 1.0e-6, 1.5e-6],  # Three 1D particles, in meters.
    velocities=0.0,                     # Explicitly prepare them at rest.
)
config = VerletConfig(
    num_steps=5000, dt=1e-6, save_every=10,
)
result = run_harmonic_experiment(trap, config, initial_state=initial_state)
```

For `VerletInitialState`, a 1D list means several 1D particles. Use nested rows
for multiple coordinates: `positions=[[x, y, z]]` describes one 3D particle.
Velocities must match that shape or be a scalar applied to every coordinate.
Bundled physical models use meters and meters/second. Inputs must be finite,
real and nonempty. Particle count comes from the preparation; the numerical
config does not need to repeat it.
Accelerations are calculated from the model; all particles start active at t=0.

For a random preparation, explicitly choose both spreads:

```python
initial_state = VerletInitialState.gaussian(
    num_points=8, position_std=0.5e-6, velocity_std=0.0, seed=7,
)
```

This samples independent Gaussian coordinates once. Means default to zero,
and `dimensions=1` by default. It does not infer a temperature or equilibrium
distribution. Supply your own arrays for other distributions or correlations.
The same preparation works with either `velocity_verlet` or `midpoint`.

For per-particle initializers, prepare once before running:

```python
initial_state = VerletInitialState.from_functions(
    3, position_fn=lambda i: (i + 1) * 0.5e-6, velocity_fn=lambda i: 0.0,
)
```

QuTiP uses the same run argument with its own preparation type:

```python
from xscript.physics.experiments import run_two_level_experiment
from xscript.physics.models import TwoLevelSystem
from xscript.runtime.simulations import QutipConfig, QutipInitialState

system = TwoLevelSystem(rabi_rad_s=2*pi*1e6)
config = QutipConfig(num_steps=1000, dt_s=5e-9)
initial_state = QutipInitialState(state="ground")
# Or: QutipInitialState(state=my_ket_or_density_matrix)
result = run_two_level_experiment(system, config, initial_state=initial_state)
```

The recipe performs adaptation, as in the
[two-level example](examples/simulations/qutip/two_level_system.py). With a native
`QutipModel`, pass the same preparation to `qutip_run_sim(config, model, ...)`. Quantum
preparation belongs to `config.start_time_s`. Native states are preserved without
normalizing them or converting sparse data to dense arrays. Unknown names report
the available states. Experiment recipes accept these initial-state objects too.
Both recipes and direct quantum runs also accept `initial_state="ground"`; the
quantum simulation family performs all state-name resolution.

Preparation inputs are copied, and each run works on fresh copies. Reusing an
initial-state object reuses the preparation; these objects are not checkpoints
for resuming an interrupted simulation. Recording remains in memory unless disk
storage or `save_run` is explicitly requested.

### Build simulations from physical rules

Xscript lets you describe a simulation in terms of the physics itself: initial conditions, accelerations, conditional effects, stopping rules, and recorded quantities.

```python
model = VerletModel(
    accelerations=[
        duffing,
        damping,
        external_force,
        when(is_too_fast, high_speed_damping),
    ],
)

result = verlet_run_sim(
    config, model, initial_state=initial_state,
    actions=[when(has_escaped, verlet_escape())],
)
```

The simulation loop, state updates, data recording, stopping logic, and particle lifecycle are handled by the framework, so the user can focus on the model instead of control flow.

Velocity-Verlet is the first implementation built on top of the simulation core, with the framework designed so additional numerical methods and simulation types can be added without changing the way simulations are composed.

For a reusable classical model, use a ready-made adapter:

```python
from xscript.physics.models import HarmonicTrap, harmonic_trap_verlet

trap = HarmonicTrap(mass_kg=1.40999344065e-25, omega_rad_s=2 * np.pi * 1e3)
model = trap.adapt(harmonic_trap_verlet)
result = verlet_run_sim(
    config,
    model,
    initial_state=initial_state,
)
```

`HarmonicTrap` describes one-dimensional classical motion. Its physical equations,
conversion function and ready-made adapter live together in
[harmonic_trap.py](src/xscript/physics/models/harmonic_trap.py). The
[complete example](examples/simulations/verlet/harmonic_trap.py) chooses initial
conditions and records an additional energy quantity at run time.

Existing `VerletModel(position_fn=..., velocity_fn=..., ...)` scripts still work.
An explicit `VerletInitialState` overrides both model initializers. Combining it
with run-time `position_fn` or `velocity_fn` is an error. Without an initial-state
object, run-time callbacks override model callbacks as before; both initializers
and the legacy `config.num_points` must be available. These callbacks now convert
to the same explicit preparation contract. When supplied with explicit preparation,
`config.num_points` remains a compatibility constraint and must match its count.
New code uses arrays, `.gaussian(...)`, or `.from_functions(...)` on the preparation
class. Native QuTiP `initial_state=Qobj` calls remain supported.
Run-time `quantities`, `actions`, and
`stop_conditions` extend their model counterparts, with model entries first.
Position, velocity and escape status are still recorded automatically.

For large runs, choose the built-in histories with `record=["position"]`, or
use `record=()` to keep only custom quantities and the final state. A history
property such as `result.hist_velocity` is available only when selected.

The default `VerletConfig(method="velocity_verlet", ...)` is for accelerations
that depend on position and time. For damping or other velocity-dependent forces,
choose `method="midpoint"`, an explicit second-order method for position and
velocity. Acceleration callbacks must be deterministic and read-only. Apply
discrete random kicks through `actions`; these integrators are not stochastic
differential-equation solvers. The damped oscillator example uses this separation.

### Run QuTiP with the simulation framework

`xscript.runtime.simulations.implementations.qutip` connects QuTiP evolution to the existing
`SimulationRunner`. The backend's `QutipModel` holds a Hamiltonian, optional
collapse operators (`c_ops`), and optional named states and observables. Choose
the initial state, recorded quantities, and stopping conditions when running it:

```python
result = qutip_run_sim(
    config,
    model,
    initial_state=model.states["ground"],
    record=["population_g", "population_e"],
    stop_conditions=[reached_population],
)
```

The named state above is supplied by the example's builder. An arbitrary native
ket or density matrix can also be passed as `initial_state`. Hamiltonians, states,
and observables remain native QuTiP objects, available for direct library use.

The QuTiP backend constructs a fresh solver for each run. Set `solver` on
`QutipConfig` to `"auto"` (default), `"sesolve"`, or `"mesolve"`, and supply native
numerical options through `solver_options`. Auto selection uses `MESolver` for
collapse operators, a density-matrix initial state, or a Liouvillian; otherwise
it uses `SESolver`. Explicit `"sesolve"` rejects collapse operators and
density-matrix initial states.

For advanced use, pass a native solver with
`qutip_run_sim(config, model, initial_state=state, solver=my_solver)`. Its Hamiltonian, collapse
operators, and options take precedence over the model/configuration settings;
the initial state, quantities, and stopping conditions still come from the run call.
Density-matrix initial states require a native `MESolver`; supplying an `SESolver`
for them raises an error.

`QutipConfig` extends `SimulationConfig` with `dt_s` and `start_time_s`.
These define observation checkpoints in seconds; QuTiP chooses its own internal
integration steps. Supply Hamiltonians as H/hbar in rad/s. Stopping conditions
run at every checkpoint, while `save_every` controls recording. The initial and
final checkpoints are always recorded. An explicit `recording=RecordingPolicy(...)`
replaces the periodic `save_every` selection, as described below.

QuTiP quantity and stopping callbacks receive `(run_state, time_s)`; the native state
is `run_state.physical_state`. Callbacks must be read-only. State-changing actions
are not supported yet. Use a separate native solver for each concurrent run.
`model.expectation(name, run_state.physical_state, time_s=time_s)` evaluates a
named observable, for example inside a stopping condition. To record available
observables, pass their names through `record` (a single name or a sequence).
Their expectations appear under those names in `result.quantity_history`.
Time-dependent observables are evaluated at each checkpoint's time.

`quantities=[qutip_quantity(...)]` remains available for custom calculations and
can be combined with `record`. All quantity names must be distinct. Unknown
observable names and duplicate names are rejected before solver construction.
The default `record=()` records no named observables implicitly.

`TwoLevelSystem` also accepts `decay_rate_s` and `dephasing_rate_s`, both in **1/s**.
Decay transfers population from the excited state to the ground state; dephasing
is the additional decay rate of coherence. With no drive, coherence decays at
`decay_rate_s / 2 + dephasing_rate_s`. Both default to zero and must be finite and
nonnegative. The model builder supplies native collapse operators, so QuTiP's
existing `MESolver` handles the evolution. These parameters are also accepted by
`TwoLevelSystem.from_field(...)`.

See the [two-level example](examples/simulations/qutip/two_level_system.py) for
decay/dephasing, population recording, logarithmic and quantity-change saves,
and an early stopping condition using a named callback.
Run it from a local checkout with:

```bash
python examples/simulations/qutip/two_level_system.py
```

### Choose when to record

Both run functions accept the same `RecordingPolicy` from `xscript.runtime.simulations`.
`record` and `quantities` choose **what** to store; `recording` chooses **when**.
Omitting `recording` preserves `config.save_every`. An explicit policy replaces
that setting, and any of its criteria can request a save:

```python
from xscript.runtime.simulations import RecordingPolicy

periodic = RecordingPolicy(every=10)
explicit = RecordingPolicy(steps=[1, 5, 20, 100])
changing = RecordingPolicy(quantity="population_e", change=0.025)
logarithmic = RecordingPolicy.at_times(
    config.start_time_s + np.geomspace(config.dt_s, config.num_steps * config.dt_s, 100),
    dt_s=config.dt_s,
    start_time_s=config.start_time_s,
)
result = qutip_run_sim(
    config, model, initial_state=model.states["ground"],
    record=["population_e"], recording=changing,
)
```

Requested times round up to the first available checkpoint, with coincident
checkpoints merged. For Verlet, pass `dt_s=config.dt` and leave `start_time_s=0`.
Use the returned `hist_time` for actual saved times. Out-of-run steps are rejected.
This changes recording only; it does not change the integration step or detect
events between checkpoints.

`RecordingPolicy(every=10, condition=near_encounter)` saves every tenth step and
every checkpoint where `near_encounter(state, context)` returns one Boolean.
The shared policy callback receives a `SimulationContext`, whose `step_number`
and `config` describe the checkpoint. It must not mutate the state. A condition
is checked after step actions and is independent of stopping. A condition that
stays true keeps recording; detect a crossing in the callback if only one event
frame is wanted. See the [harmonic-trap example](examples/simulations/verlet/harmonic_trap.py).

For `quantity`/`change`, use a selected observable, built-in history name, or
custom quantity (including `record=False`). A save occurs when any component
differs from the last saved value by at least the positive absolute threshold,
in the quantity's units. Every save resets that reference. Criteria can be
combined, and policies can be reused across runs. `RecordingPolicy()` records
only the endpoints. Initial and final checkpoints are always retained, including
on early stopping and cancellation.

### Progress, cancellation, and background execution

Both `qutip_run_sim` and `verlet_run_sim` accept `on_progress`, `should_cancel`,
and `progress_interval_s` (default 0.1 wall-clock seconds). Direct calls remain
synchronous. For example, with the two-level model above:

```python
from threading import Event
from xscript.runtime.simulations import SimulationProgress

cancel_event = Event()  # Another thread or UI can call cancel_event.set().

def show_progress(progress: SimulationProgress) -> None:
    print(progress.steps_completed, progress.total_steps, progress.finish_reason)

result = qutip_run_sim(
    config, model,
    initial_state=model.states["ground"],
    record=["population_e"],
    on_progress=show_progress,
    should_cancel=cancel_event.is_set,
)
print(result.finish_reason)
```

Finish reasons are `completed` (step limit or natural completion), `stopped`
(a user condition), and `cancelled`. Cancellation retains the final complete
checkpoint, even if `save_every` would normally skip it. It cannot interrupt a
native solver call already in progress. Progress starts at zero and ends with a
finish reason; an immediately finished run emits one terminal update. Callbacks
run in the execution thread/process and must not mutate simulation state.

`xscript.runtime.execution.ProcessWorker` supports ordinary functions as well as simulations:

```python
from xscript.runtime.execution import ProcessWorker

if __name__ == "__main__":
    with ProcessWorker() as worker:
        job = worker.submit(pow, 2, 10)
        print(job.result())
```

For cooperative work, use `worker.submit(calculate, inputs, with_context=True)`;
the importable `calculate` function receives `(job_context, inputs)`. Construct
models, adapters, solvers, and local callbacks inside that function. Connect
`job_context.report_progress` and `job_context.cancel_requested` to the simulation
callbacks. Other calculations can call `job_context.raise_if_cancelled()` between
chunks of work. Submitted inputs and returned results must be serializable.

For a parameter scan, `scan_2d(config, worker=worker, batch_size=32, max_pending=4)`
uses that same worker, with at most four batches submitted at once. The scan
function must be importable. `on_progress(completed, total)` runs in the caller;
`should_cancel()` raises `JobCancelled` when requested. A running batch may finish,
or be terminated after map cancellation's one-second grace period. Reduce
`batch_size` for slow points. Omitting `worker` keeps the scan sequential.
`worker.map(function, inputs, max_pending=4)` offers bounded, ordered execution
for other calculations. Close its iterator if stopping consumption early.

The parent can poll `job.status`, `job.done()`, and `job.latest_progress()`, request
`job.cancel()`, and retrieve results or errors with `job.result()` and
`job.exception()`. Progress retains only the newest update. The job reports
`completed` when its function returns, including partial simulation results;
inspect the result's `finish_reason` for simulation cancellation. Queued cancellation
or `JobCancelled` produces job status `cancelled`; calculation/serialization errors
produce `failed` and are re-raised by `result()`.

Workers use a local `spawn` context and require a main guard. Shutdown waits for
active work; `worker.shutdown(cancel=True)` requests cooperative cancellation first.
It escalates after five seconds by default. `job.cancel(grace_period=2.0)` sets
a per-job deadline; `job.force_cancel()` terminates one job immediately.
Each submitted job gets a fresh spawned process, even when the worker is reused;
batch short calculations to amortize startup. The parent retains only the latest
progress value, and pipe delivery applies backpressure to excessive updates.
The optional PyQt6 GUI uses a coordinator thread for worker startup, job polling
and shutdown. Qt signals deliver updates to the main thread, which owns widgets
and plotting. `execution` remains independent of PyQt.

See [background_simulation.py](examples/execution/background_simulation.py) for
a minimal simulation with background execution, progress, and result retrieval.
Edit its Python values directly; it has no command-line options. Cancellation
and saving are separate features described in this guide.

```bash
python examples/execution/background_simulation.py
```

### Record physical inputs and save a run

Supply `provenance=RunProvenance(...)` to either run function. Each `RunParameter`
stores the value actually used, its unit, and its source (`manual`, `measurement`,
`ARC`, `derived`, or a specific description). For example:

```python
from xscript.runtime.simulations import RunParameter, RunProvenance, save_run, load_run

provenance = RunProvenance(
    model="TwoLevelSystem",
    recipe="my_experiment.py, revision abc123",
    parameters={
        "rabi_rad_s": RunParameter(system.rabi_rad_s, "rad/s", "manual"),
        "detuning_rad_s": RunParameter(system.detuning_rad_s, "rad/s", "manual"),
    },
)
result = qutip_run_sim(
    config, model, initial_state=model.states["ground"],
    record=["population_e"], provenance=provenance,
)
path = save_run(result, "results/run.npz")
archive = load_run(path)
print(archive.metadata["provenance"], archive.finish_reason)
```

The runner snapshots configuration, initial preparation, actual backend settings,
callback references, UTC creation time, and installed versions into `result.metadata`.
Physical parameters require explicit provenance; Xscript cannot recover them from
arbitrary callbacks or Hamiltonians. A provenance seed documents the caller's RNG seed;
it does not alter global random state. The background example demonstrates seeded
initial preparation.

The [laser-driven example](examples/simulations/qutip/laser_driven_atom.py) provides
`run_example()`, backed by `xscript.physics.experiments`. Its `LaserDrivenAtom`
composition builds a `TwoLevelSystem` from the selected transition, laser field
and attenuation. The run recipe adapts that model and records its calculated
parameters and physical inputs. Decay and dephasing are zero in this coherent
example. For chosen Rabi/detuning or dissipative rates, construct a
`TwoLevelSystem` directly. The [architecture guide](docs/architecture.md#composition-contracts)
describes this small experiment-building interface.

The laser-driven composition requires the laser's pure polarization to match
`transition.q`; it validates this at construction and before model building.
Two-level detuning uses `omega_atom - omega_laser`. MOT methods preserve the
opposite historical default; explicitly select
`DetuningConvention.ATOM_MINUS_LASER` when connecting their outputs to this model.
Import the enum and `detuning_hz` / `detuning_rad_s` from `xscript.physics.conventions`.

Archives contain histories and JSON metadata, preserve complex numerical data,
and load with pickling disabled. Existing files are preserved unless
`overwrite=True` is supplied. `load_run` returns `SimulationArchive`, without a
native solver or final-state object. Preparation arrays use NPZ storage and are
restored as arrays; complex metadata scalars use explicit JSON type tags.
Python callables and custom classes are recorded as
references, not executable recipes: these archives support auditing/comparison,
not automatic replay of arbitrary scripts. Keep the referenced script/revision.

Load only the quantities you need, or stream them to a new directory and use
read-only memory maps for histories that should not be materialized in RAM:

```python
archive = load_run("results/run.npz", quantities=["population_e"])
mapped = load_run("results/large_run.npz", mmap_directory="results/large_run-view")
# Keep the view directory while using mapped arrays; slice/decimate before plotting.
```

NPZ members are streamed to NPY files with bounded extraction memory. The caller
owns the extracted files, including partial extraction after an invalid archive.
`quantities=()` loads only steps, times and metadata; metadata arrays are retained.

Known recording schedules use preallocated buffers. Event/change schedules grow
geometrically as needed, up to one frame per checkpoint. Finished RAM histories
are trimmed in place, avoiding a second full copy at completion.
Both run functions accept `recording_directory="results/run-001"` to write
memory-mapped NPY histories into a new directory. Recorded quantities must keep
a constant shape; stable numerical dtypes avoid reallocations. The directory must
not already exist. Its `checkpoints.json` maps quantity names to files and records
the number of valid frames; unused preallocated rows are not observations. Only
the saved prefix is exposed in the returned result. This directory stores working
histories; use `save_run` for the portable archive with times and provenance.
Both run functions accept `checkpoint_interval=10` to commit disk buffers every
ten saved frames, independently of `save_every` or `RecordingPolicy`. Completion
and cooperative cancellation commit all pending frames. A process crash can lose
up to nine uncommitted frames in this example. The selected storage mode/cadence
are captured in `metadata["storage"]`.
The selected policy, resolved step schedule and callback references are captured
in `metadata["recording"]`.

QuTiP preparation metadata preserves sparse states as a mapping with `format="csr"`,
`shape`, `data`, `indices`, and `indptr`, rather than allocating a dense matrix.
Dense states remain arrays. Pass `capture_initial_state=False` to omit state data
while retaining dimensions and type; metadata then marks `captured=False`.
For large background runs, save inside the worker and return the archive path to
avoid serializing the entire result back to the parent process.

### Drive a two-level system with pulses

`TwoLevelSystem.rabi_rad_s` accepts either a complex constant or a deterministic
callable `(time_s) -> complex`. The existing adapter constructs a native QuTiP
`QobjEvo` for a time-dependent drive and conjugates the reverse coupling.

`xscript.physics.experiments.pulses` provides physical `SquarePulse` and `PulseSequence`
definitions in seconds and rad/s. The [Ramsey example](examples/simulations/qutip/ramsey.py)
uses `PulseSequence.ramsey(...)` for two nominal resonant pi/2 pulses separated by
free evolution, with adjustable second-pulse phase. Detuning acts during both
pulses and the dark interval; decay and dephasing are optional model parameters.
The shared recipe sets QuTiP's `max_step` from the shortest pulse duration divided
by `steps_per_pulse` (default 20). This numerical setting is also available in the
GUI's Run settings; the pulse envelopes only describe physical quantities.

`xscript.physics.experiments.pulses.run_pulse_experiment(system, ...)` runs these
physical pulses directly and records the model inputs. Hardware conversion is
[deferred](TODO).

Import pulse definitions and recipes from `xscript.physics.experiments.pulses`.

```bash
python examples/simulations/qutip/ramsey.py
```

The example runs one sequence and plots the populations. Edit its Python values
to change the pulses or detuning. Results remain in memory; no file is written.

### Organize physical models with adapters

Subclass `PhysicalModel` in your own code and choose the fields your system needs.
The base class supplies `model.adapt(adapter)`; it prescribes no physical
parameters, number of levels, or mathematical approximations.

`ModelAdapter` defines the conversion interface. `xscript.runtime.backends.qutip` provides
`QutipAdapter`, which accepts a named builder function returning a `QutipModel`.
The builder defines the mathematical translation into a Hamiltonian, optional
collapse operators, and available states and observables. It does not choose
which state to prepare, what to record, or when to stop a run.

The physical model and its conversion live together:

- [two_level.py](src/xscript/physics/models/two_level.py): the reusable
  `TwoLevelSystem(PhysicalModel)`, its `build_two_level_model` conversion, and the
  ready-made `two_level_qutip` adapter.
  QuTiP is loaded only when that conversion is called.
- [two_level_system.py](examples/simulations/qutip/two_level_system.py): parameters,
  preparation, recording, stopping conditions, and plotting.

The run script assembles them like this:

```python
from xscript.physics.models import TwoLevelSystem, two_level_qutip

system = TwoLevelSystem(
    rabi_rad_s=2 * np.pi * 1e6,
    detuning_rad_s=2 * np.pi * 0.5e6,
)
model = system.adapt(two_level_qutip)
result = qutip_run_sim(
    config,
    model,
    initial_state=model.states["ground"],
    record=["population_g", "population_e"],
)
```

Each model owns its mathematics and optional library-specific conversions in one
module. Adding a model does not require modifying the generic QuTiP backend or
registering the model there. Other models can use the same `QutipAdapter` class.
A builder can be reused by models sharing its input contract; a new mathematical
representation requires a suitable builder alongside that model. Changing
parameter values does not require a new adapter. Changing physical parameters
requires adapting again; changing run choices does not require editing the builder.
The supplied adapters are stateless and reusable across runs. For custom
translations, `QutipAdapter(build_model=your_builder)` and
`VerletAdapter(build_model=your_builder)` remain available.

For connecting models, see
[laser_driven_atom.py](examples/simulations/qutip/laser_driven_atom.py): an existing
laser supplies a field, `OpticalAttenuation` transforms it, and the two-level model
uses the transmitted field and an atomic dipole matrix element to calculate its
Rabi frequency. It reuses the same ready-made QuTiP adapter as the manual example.
This script requires both the `arc` and `qutip` extras:

```bash
python examples/simulations/qutip/laser_driven_atom.py
```

This example deliberately omits spontaneous emission, motion, and other levels.
Models communicate through explicit physical values with specified units; they
do not need adapters between each other for ordinary calculations.

You can still construct `QutipModel` directly from native objects without a
physical model or adapter. Its `initial_state`, `quantities`, and `stop_conditions`
arguments from the earlier interface have moved to `qutip_run_sim`.


---

## Package structure

- `xscript.physics.units`: Unit conversion functions.
- `xscript.physics.constants`: Physical and mathematical constants.
- `xscript.physics.atoms`: Atomic species, levels, transitions, and matrix elements.
- `xscript.physics.atoms.backends`: Atomic-property providers, including ARC.
- `xscript.runtime.backends`: Numerical solver integrations, including QuTiP.
- `xscript.physics.devices`: Lasers, optical tweezers, and laboratory devices.
- `xscript.physics`: Physical-model and adapter base classes; reusable models in `physics.models`.
- `xscript.physics.experiments.pulses`: Pulse-based run recipes and physical drive envelopes.
- `xscript.physics.experiments`: Physical experiment compositions and shared run recipes.
- `xscript.runtime.simulations`: Public simulation API, shared run control in `core.py`, and recording in `recorder.py`, `provenance.py`, and `archive.py`.
- `xscript.runtime.simulations.implementations`: Concrete simulations, grouped into `qutip.py` and `verlet.py`.
- `xscript.runtime.execution`: Process jobs, progress delivery, and cooperative cancellation.
- `xscript.application.gui`: Optional PyQt6 application, generated controls, and frontend bindings.
- `xscript.tools`: Plotting, fitting, analysis, validation, and mathematical helpers.

Import `VerletConfig`, `verlet_run_sim` and other public simulation names from
`xscript.runtime.simulations`. Implementation-specific imports use
`xscript.runtime.simulations.implementations.verlet` or `.qutip`.

## Backend architecture

`physics/atoms/backends/arc` implements atomic-property calculations. Its existing registry
continues to select implementations for atomic species; it does not select
simulation solvers. Import the ARC provider from `xscript.physics.atoms.backends.arc`.

`runtime/backends/qutip/adapters.py` supplies the generic conversion interface and native
input container; each physical model owns its conversion function.
`runtime/backends/qutip/solver.py` creates and drives native QuTiP solvers; QuTiP performs
the numerical integration. Neither module depends on simulation runners or
specific physical model classes.

`runtime/simulations/implementations/qutip.py` connects that backend to the shared simulation runner.
It owns checkpoint scheduling, runtime state, recorded quantities, and stopping
rules. Import `QutipAdapter` from `xscript.runtime.backends.qutip`; it is no longer
re-exported by `xscript.runtime.simulations`. `QutipModel` remains available from both
locations as the input type accepted by the runner.

`VerletAdapter` lives in `xscript.runtime.simulations.implementations.verlet`, alongside Xscript's own
integrator. It translates physical models into `VerletModel`; no external Verlet
library or new backend is introduced. Its model-specific builders remain with
their physical models, just like the QuTiP builders.

See [the architecture guide](docs/architecture.md) for the responsibilities and
how to add a model without introducing another adapter class.

## Measured scalability

The [profiling report](docs/profiling.md) compares classical particle histories
and quantum density-matrix histories in RAM and on disk, along with observable-only
recording, archive export, and actual worker result transfer. It records repeated
timings and sampled resident memory before proposing further performance changes.
For a short introduction to timing a simulation, run
`python examples/execution/profile_simulations.py`. It prints timings without
writing files. Reproduce the full benchmark workloads with:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
python tools/benchmarks/profile_simulations.py --output results/profile.json --directory .
```

This Linux benchmark tool needs QuTiP and writes temporary histories under `--directory`.
Choose a disk directory when measuring disk recording. It is a profiling tool,
not an automated test or a universal performance guarantee.

## Units

Public methods include units in their names wherever practical:

- `_m`: Meters.
- `_nm`: Nanometers.
- `_um`: Micrometers.
- `_hz`: Hertz.
- `_rad_s`: Radians per second.
- `_j`: Joules.
- `_ev`: Electronvolts.
- `_w`: Watts.
- `_mw`: Milliwatts.
- `_n`: Newtons.
- `_w_m2`: Watts per square meter.

Laser inputs commonly use nanometers, milliwatts, and micrometers, while calculated quantities generally use SI units.

`laser.omega`, `trap_frequency_radial`, and `trap_frequency_axial` return angular frequencies in radians per second.

## License

Xscript is licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE).

Academic, educational, and other permitted noncommercial use is free. Commercial use requires a separate license.

For commercial licensing inquiries, contact the project maintainer through the repository.

## Experiment workspace

The desktop launcher opens the experiment timeline, results, step-focus and
comparison workspace. See [desktop usage](docs/desktop-workspace.md) and
[scientific workflows](docs/experiment-workflows.md).
