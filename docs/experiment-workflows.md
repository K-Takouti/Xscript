# Non-GUI experiment workflows

An `ExperimentDefinition` describes a shared setup and sequential quantum stages.
It reuses the existing QuTiP runtime. Definitions contain portable input values;
they do not contain live device instances, solver sessions, or executable callbacks.

## Supported scope

- Fixed finite-dimensional quantum states and Markovian dynamics. Full kets or
  density matrices, including correlations, pass between stages.
- Built-in stage recipes: `two_level`, `laser_driven_atom`, and `matrix`.
- Contiguous sequential stages. A zero-drive stage represents a wait. Local pulse
  descriptors support the existing ordered, non-overlapping square pulses.
- Explicit subsystem identities, ordered basis labels, frames, and seconds.
  Labels are scientific declarations, not inferred physical transformations.
  Two-level recipes use the existing rotating-frame equations and `('g', 'e')`
  basis. The declared frame must describe those equations consistently.
- Portable representation changes use an explicitly declared source representation
  and an isometric matrix. Arbitrary lossy reductions, motion, hidden noise memory,
  feedback, and sampled measurements are outside this first workflow.

## Build and run

```python
from math import pi
import qutip as qt
from xscript.physics.experiments import (
    ExperimentDefinition, ExperimentStage, run_experiment,
    resume_experiment, rerun_experiment, compare_experiments,
    save_experiment_run, load_experiment_run,
)
from xscript.runtime.backends.qutip import QuantumRepresentation, QuantumCheckpoint

representation = QuantumRepresentation(
    subsystems=('atom-1',), basis=(('g', 'e'),), frame='qubit-rotating',
)
initial = QuantumCheckpoint(qt.basis(2, 0), 0.0, representation)

first = ExperimentStage(
    'first-pulse', 'two_level', pi / 4, representation,
    resources={'model': 'drive-calibration'},
)
wait = ExperimentStage(
    'wait', 'two_level', 1.0, representation,
    inputs={'rabi_rad_s': 0.0, 'detuning_rad_s': 0.2},
)
second = ExperimentStage(
    'second-pulse', 'two_level', pi / 4, representation,
    resources={'model': 'drive-calibration'},
)
experiment = ExperimentDefinition(
    setup={'drive-calibration': {'rabi_rad_s': 2.0, 'detuning_rad_s': 0.0}},
    stages=(first, wait, second),
)
reference = run_experiment(experiment, initial)
save_experiment_run(reference, 'results/reference')  # Must be a new directory.
restored = load_experiment_run('results/reference')
repeated = rerun_experiment(restored)
```

This example illustrates the API; it was not executed as part of implementation.
Tests were explicitly deferred by the user. Reproducible inputs do not guarantee
bitwise-identical answers across numerical-library versions; results retain the
installed versions and effective solver settings.

## Shared setup, overrides, and revisions

Resource IDs belong to the experiment; stage aliases declare exactly what each
stage uses. A `two_level` or `matrix` stage can bind a `model` parameter resource.
Its explicit `inputs` override those defaults. `overrides={'model': {...}}`
replaces top-level resource fields only for that stage, before applying inputs.
Neither mechanism mutates the shared setup or another stage.

`laser_driven_atom` binds four resources: `atom`, `transition`, `laser`, and
`attenuation`. Their values are constructor parameter dictionaries:

- Atom: `{'species': 'Rb85'}` or `{'species': 'Rb87'}`, optionally `backend`.
- Transition: `{'initial': {...}, 'final': {...}, 'q': 1}`; level dictionaries
  contain arguments to the selected atom's `level` method.
- Laser: arguments to `DeviceLaserGaussian`, with units in the parameter names.
- Attenuation: `{'power_transmission': 0.5}`.

Laser-stage inputs may explicitly replace the derived Rabi frequency, detuning,
Markovian decay, or dephasing. The run records resources and effective model.

A stage's numerical settings are `num_steps`, `solver`, and `solver_options`.
The workflow determines its absolute start time and `dt_s = duration_s/num_steps`.
No numerical option can silently change the declared stage window.

Definitions and stage dictionaries are detached from their input dictionaries;
public accessors return copies. `revision` hashes the complete setup and sequence.
`revise` creates a new revision with the same experiment identity and a parent link.

```python
changed_second = ExperimentStage(
    'second-pulse', 'two_level', pi / 4, representation,
    resources={'model': 'drive-calibration'},
    inputs={'rabi_rad_s': 2.0j},
)
candidate = experiment.revise(stages=(first, wait, changed_second))
stale = reference.stale_stages(candidate)  # ('second-pulse',)
variant = resume_experiment(reference, candidate, after_step='wait')
comparison = compare_experiments(reference, variant, step_id='second-pulse')
```

Dependencies include stage order, model/controls/settings, and resolved resource
values. A changed stage invalidates that stage and its downstream dependents.
Unused setup changes do not force recalculation. Prefix reuse is rejected if its
resources or stages changed. Reused observations retain their original producing
run and revision; the new run records its parent and prefix length.

## Pulse and matrix descriptions

A Rabi input can be a constant complex number or a portable local pulse descriptor:

```python
inputs = {'rabi_rad_s': {'pulses': [
    {'start_s': 0.0, 'duration_s': 0.1, 'amplitude_rad_s': 2.0, 'phase_rad': 0.3},
]}}
```

Local starts are shifted to the stage's absolute time. Pulse stages require a
nonnegative absolute origin, reject overlaps and pulses outside their duration,
and cap the integration step at the shortest pulse duration / 20 while retaining
a tighter user bound. This resolution policy is not a convergence certificate.

A `matrix` stage takes `hamiltonian_rad_s`, optional `collapse_operators`, and
`observables` in its inputs (or model resource). Operators are finite square
matrices in the declared tensor basis. Hamiltonian and measured observables must
be Hermitian. Collapse operators use the usual inverse-square-root-second units.
Select observable names through `record`; matrix stages record nothing by default.
The `MatrixHamiltonian` physical model and its adapter are also available directly.

## Physical checkpoints and conversions

`run.checkpoints` contains immutable boundary states with absolute time and
representation. They preserve the physical state, not the native solver's
integration history. `save_checkpoint` / `load_checkpoint` store a complete state
and JSON metadata in a separate NPZ format without pickle. A new solver can start
from a loaded checkpoint. Existing recorder disk commits still refer to recorded
observation arrays and are not physical restart checkpoints.

A portable stage conversion has this structure:

```python
conversion = {
    'source': {
        'subsystems': ['atom-1'], 'basis': [['g', 'e']],
        'frame': 'qubit-rotating', 'time_unit': 's',
    },
    'matrix': [[0, 1], [1, 0]],
    'description': 'Reorder g/e into the declared e/g target basis',
    'information_loss': 'none',
}
```

The target is the stage's representation. The source must match the incoming
checkpoint exactly; matching dimensions alone is insufficient. Density matrices
transform as `U rho U†`; kets transform as `U psi`. The target Hamiltonian and
observables must be supplied in that target representation. The library does not
infer a new Hamiltonian or a time-dependent frame transformation.

The standalone `StateConversion` API also supports an explicitly supplied Python
mapping, but portable experiment definitions intentionally do not serialize
arbitrary executable transformations.

## Saved bundles and comparisons

A bundle contains a hashed definition, initial checkpoint, stage observations,
stage physical checkpoints, and a manifest of file hashes. New directories are
required; a manifest is published only after all files have been written. Failed
writes can leave incomplete directories, which cannot be loaded as valid bundles.
Loading verifies hashes, stage times, representations, identities and recorded
observables. It does not import arbitrary saved code. `save_experiment_definition`
and `load_experiment_definition` are available for definitions without results.

`compare_experiments` returns copied arrays, candidate-minus-reference differences,
maximum absolute differences, and changed definition fields. It requires the same
absolute observation grid. It checks both experiment initial states and the input
to the selected stage. Set `allow_different_inputs=True` to deliberately inspect
changed-input consequences; the comparison reports both equality flags.

Matrix models require explicit observable selection; different representations
require a name mapping such as `{'population_e': 'upper_population'}`. Such a
mapping is the caller's declaration of physical equivalence. The software does
not infer observable equivalence from matching matrix sizes or names.

Raw `save_run` archives remain observations plus evidence. They are distinct from
these experiment bundles, which retain a supported executable input description.
