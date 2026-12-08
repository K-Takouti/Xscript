"""Simulate a Ramsey sequence: two pi/2 pulses separated by free evolution.

Requires the qutip extra.
Run: python examples/simulations/qutip/ramsey.py
Histories stay in memory; this example does not write files.
"""

import numpy as np

from xscript.physics.experiments import run_pulse_experiment
from xscript.physics.experiments.pulses import PulseSequence
from xscript.physics.models import TwoLevelSystem
from xscript.runtime.simulations import QutipInitialState
from xscript.tools import plot_line, plot_show


# 1. Define the drive. The helper chooses each pulse duration for a pi/2 rotation
# on resonance. The dark interval between pulses lasts 2 µs.
drive = PulseSequence.ramsey(
    omega_rad_s=2 * np.pi * 1e6,
    dark_time_s=2e-6,
)

# 2. Define the atom. Detuning is omega_atom - omega_laser, in rad/s.
system = TwoLevelSystem(
    rabi_rad_s=drive,
    detuning_rad_s=2 * np.pi * 0.2e6,
)

# 3. Run from the ground state through the complete pulse sequence.
# This recipe builds the QuTiP model and sets the time range from the pulses.
# It also limits internal solver steps so the short pulses are resolved.
initial_state = QutipInitialState(state="ground")
result = run_pulse_experiment(
    system,
    initial_state=initial_state,
    num_steps=1000,
    save_every=2,
)

# 4. Inspect the populations recorded in memory, then plot their evolution.
print("Run finished:", result.finish_reason)
print("Final excited population:", result.quantity_history["population_e"][-1])
ax = plot_line(
    result.hist_time * 1e6,
    result.quantity_history["population_g"],
    label="Ground",
    x_label="Time (µs)",
    y_label="Population",
    title="Ramsey sequence",
)
plot_line(
    result.hist_time * 1e6,
    result.quantity_history["population_e"],
    label="Excited",
    ax=ax,
)
plot_show()
