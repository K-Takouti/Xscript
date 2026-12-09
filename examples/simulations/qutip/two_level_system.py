"""Simulate a driven two-level system with decay and dephasing.

Requires the qutip extra.
Run: python examples/simulations/qutip/two_level_system.py
Histories stay in memory; this example does not write files.
"""

import numpy as np

from xscript.physics.experiments import run_two_level_experiment
from xscript.physics.models import TwoLevelSystem
from xscript.runtime.simulations import QutipConfig, QutipInitialState
from xscript.tools import plot_line, plot_show


# 1. Define the physics. Frequencies are angular frequencies, in rad/s.
system = TwoLevelSystem(
    rabi_rad_s=2 * np.pi * 1e6,
    detuning_rad_s=2 * np.pi * 0.5e6,
    decay_rate_s=0.2e6,       # Population decay rate, in 1/s.
    dephasing_rate_s=0.1e6,   # Additional coherence decay rate, in 1/s.
)

# 2. Prepare the atom in its ground state.
initial_state = QutipInitialState(state="ground")

# 3. Observe 5 µs of evolution, at intervals of 5 ns.
# QuTiP chooses its own internal integration steps between these times.
# save_every=5 records every fifth observation in memory.
config = QutipConfig(num_steps=1000, dt_s=5e-9, save_every=5)

# 4. Run the simulation and record the two populations.
result = run_two_level_experiment(
    system,
    config,
    initial_state=initial_state,
    record=["population_g", "population_e"],
)

# 5. Inspect and plot the result.
print("Run finished:", result.finish_reason)
print("Recorded checkpoints:", len(result.hist_time))
print("Final excited population:", result.quantity_history["population_e"][-1])
ax = plot_line(
    result.hist_time * 1e6,
    result.quantity_history["population_g"],
    label="Ground",
    x_label="Time (µs)",
    y_label="Population",
    title="Driven two-level system",
)
plot_line(
    result.hist_time * 1e6,
    result.quantity_history["population_e"],
    label="Excited",
    ax=ax,
)
plot_show()
