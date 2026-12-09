# Connect physical models into an experiment

An experiment answers one question: **which physical model results from these
connected components?** Its `build_model()` method contains those physical
relationships. The run recipe handles adaptation and execution.

For an existing composition, supply its components. For a new composition using
existing physics, write a dataclass and `build_model()`. You do not need a new
adapter, simulator, registry entry, or process worker.

## Use an existing experiment

The laser-driven atom connects a laser, attenuation, atom and selected transition:

```text
laser field [V/m] -> attenuation -> transmitted field [V/m]
                                      + dipole matrix element [C m]
                                      -> Rabi frequency [rad/s]

transition frequency [Hz] + laser frequency [Hz] -> detuning [rad/s]

Rabi frequency + detuning -> TwoLevelSystem
```

```python
from xscript.physics.experiments import default_laser_experiment, run_laser_experiment
from xscript.runtime.simulations import QutipConfig

experiment = default_laser_experiment()
experiment.laser.power_mw = 0.02
experiment.validate_connections()  # Check polarization/species; no ARC calculation.

physical = experiment.build_model()  # Inspect effective values; requires ARC.
print(physical.rabi_rad_s, physical.detuning_rad_s)

result = run_laser_experiment(
    experiment,
    QutipConfig(num_steps=1000, dt_s=1e-9, save_every=5),
    initial_state="ground",
)
```

The run requires the `arc` and `qutip` extras. The optional inspection builds one
model; running builds a fresh model so edits to devices take effect. For your own
components, construct `LaserDrivenAtom(atom=..., transition=..., laser=...,
attenuation=...)`. Its connection checks report mismatched values before atomic
calculations. This composition assumes one selected transition and pure matching
polarization, and omits atomic motion and other levels.

## Write a new composition

The runnable [attenuated-drive example](../examples/experiments/attenuated_drive.py)
connects two existing physical models. Its essential connection is:

```python
from dataclasses import dataclass, replace

from xscript.physics import PhysicalExperiment
from xscript.physics.models import OpticalAttenuation, TwoLevelSystem

@dataclass(frozen=True)
class AttenuatedDrive(PhysicalExperiment[TwoLevelSystem]):
    drive: TwoLevelSystem
    attenuation: OpticalAttenuation

    def build_model(self) -> TwoLevelSystem:
        transmission = self.attenuation.transmit_field(1.0)
        return replace(self.drive, rabi_rad_s=self.drive.rabi_rad_s * transmission)
```

This abbreviated example assumes a constant drive; the runnable file also checks
component types and rejects callable drives. Rabi frequency scales with electric
field, so a power transmission of 0.25 gives an amplitude factor of 0.5. Detuning,
decay, dephasing and drive phase are preserved. The input objects remain unchanged.

Run the composition directly through the existing recipe:

```python
from math import pi
from xscript.physics.experiments import run_two_level_experiment
from xscript.runtime.simulations import QutipConfig

experiment = AttenuatedDrive(
    drive=TwoLevelSystem(rabi_rad_s=2*pi*1e6),
    attenuation=OpticalAttenuation(power_transmission=0.25),
)
result = run_two_level_experiment(
    experiment, QutipConfig(num_steps=100, dt_s=1e-8), initial_state="ground",
)
```

Only the `qutip` extra is needed to run this example. Building the physical model
does not import QuTiP. The recipe calls `build_model()` once per run and checks
that it returns the required model before adapting it. You can still pass a
physical model directly, including one you already built and inspected.

| Your experiment builds | Existing recipe |
| --- | --- |
| `TwoLevelSystem` with a constant or callable drive | `run_two_level_experiment(experiment, config, ...)` |
| `TwoLevelSystem` with a `PulseSequence` drive | `run_pulse_experiment(experiment, config, ...)` |
| `HarmonicTrap` | `run_harmonic_experiment(experiment, config, initial_state=...)` |

Use the pulse recipe for physical pulse sequences: it applies a maximum solver
step appropriate to the shortest pulse. General callable drives remain the
author's responsibility to resolve numerically.

## Keep the connection understandable

1. Declare the actual components as typed fields. Reuse their parameters instead
   of copying values into a second parameter dictionary.
2. Write the physical transformations explicitly in `build_model()`, including
   units, signs and coordinate frames. Validate compatibility before expensive
   calculations; revalidate mutable inputs each time you build.
3. Return a physical model. Keep initial preparation, numerical settings,
   recording, storage and plotting in the run call.
4. Test a known physical result, incompatible inputs, and unchanged source objects.

Default provenance from these recipes records the effective `model_inputs` and,
when passed an experiment, its `experiment_type` and `experiment_inputs`.
Dataclass inputs are snapshotted before integration. Read them at
`result.metadata["provenance"]["details"]`; archives preserve these snapshots.
Caller-supplied provenance remains a separate annotation. Automatic recipe inputs
are always retained in `result.metadata["physical_provenance"]`, including the
outer composition and nested recipes. Effective native-solver physics and explicit
serialization limitations accompany the numerical metadata.

For shared apparatus, sequential stages, physical checkpoints, versioned runs,
portable reruns and non-GUI comparisons, see [experiment workflows](experiment-workflows.md).

For new equations that cannot be represented by an existing model, add the
appropriate physical model and adapter using the [extension guide](extending.md).
For jointly evolving solvers, shared-equipment graphs, or staged state transfer,
define those synchronization and ownership rules explicitly; `build_model()`
describes construction, not a general coupling engine.
