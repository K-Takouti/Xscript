# Migrating to Xscript 0.2.0

Version 0.2.0 removes the legacy import packages, forwarding files and module
aliases. This is an intentional breaking release. Update imports before running
older scripts. Public package exports and lazy loading of optional libraries remain.

| Removed import | Canonical replacement |
| --- | --- |
| `xscript.atoms` | `xscript.physics.atoms` |
| `xscript.devices` | `xscript.physics.devices` |
| `xscript.constants` | `xscript.physics.constants` |
| `xscript.convert` | `xscript.physics.units` |
| `xscript.backends.arc`, `xscript.backends.backend_arc` | `xscript.physics.atoms.backends.arc` |
| `xscript.backends.base`, `xscript.backends.registry` | `xscript.physics.atoms.backends.base`, `.registry` |
| `xscript.backends.qutip` | `xscript.runtime.backends.qutip` |
| `xscript.simulations` | `xscript.runtime.simulations` |
| `xscript.execution` | `xscript.runtime.execution` |
| `xscript.gui` | `xscript.application.gui` |
| `xscript.physics.pulses` | `xscript.physics.experiments.pulses` |
| `xscript.physics.experiments.pulse_sequence` | `xscript.physics.experiments.pulses.sequence` |

Device implementation filenames also changed: `device_laser`, `device_magnet`,
`device_optical_tweezer`, and `device_MOT` become `laser`, `magnet`,
`optical_tweezer`, and `mot` under `xscript.physics.devices`. Prefer public
package exports such as `from xscript.physics.devices import DeviceLaserGaussian`.

Under both the old and canonical simulation packages, the former `base_simulation`,
`recording`, `records`, `qutip`, and `verlet` aliases are removed. Import shared
public names from `xscript.runtime.simulations`. Direct implementation imports use
`xscript.runtime.simulations.core`, `.recorder`, `.provenance`, `.archive`,
`.implementations.qutip`, or `.implementations.verlet` as appropriate.

```python
from xscript.physics.models import HarmonicTrap
from xscript.physics.experiments import run_harmonic_experiment
from xscript.runtime.simulations import VerletConfig, VerletInitialState
from xscript.runtime.execution import ProcessWorker
```

Launch the GUI with `python -m xscript.application.gui` or `xscript-gui`.
The repository's `main.py` launcher remains available.

Pickles that reference removed module paths no longer load. If needed, load them
with the old version and export numerical results using `save_run` before upgrading.
Portable NPZ run archives retain schema version 1 and do not rely on Python module
aliases. Canonical imports remain compatible with spawned process execution.

This cleanup concerns import paths. Initializer callback arguments, numerical
methods and physical conventions are unchanged by the removal of forwarding files.
The [experiment guide](experiments.md) and [extension guide](extending.md) describe
the current authoring workflow. Existing benchmark reports retain their original
version metadata because they describe historical measurements.
