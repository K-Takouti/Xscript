"""Simulate three independent particles in a 1D harmonic trap.

Run: python examples/simulations/verlet/harmonic_trap.py
Histories stay in memory; this example does not write files.
"""

import numpy as np

from xscript.physics.atoms import RB85
from xscript.physics.models import HarmonicTrap, harmonic_trap_verlet
from xscript.runtime.simulations import VerletConfig, VerletInitialState, verlet_quantity, verlet_run_sim
from xscript.tools import plot_line, plot_show


# 1. Define the physics: Rb85 particles in a trap with a frequency of 1 kHz.
trap = HarmonicTrap(mass_kg=RB85.mass_kg, omega_rad_s=2 * np.pi * 1e3)
model = trap.adapt(harmonic_trap_verlet)

# 2. Prepare three particles at different positions, all initially at rest.
initial_state = VerletInitialState(
    positions=[0.5e-6, 1.0e-6, 1.5e-6],
    velocities=0.0,
)

# 3. Choose numerical settings: 5 ms total, with a 1 µs integration step.
# save_every controls recording in memory, not saving to a file.
config = VerletConfig(
    num_points=initial_state.num_points, num_steps=5000, dt=1e-6, save_every=10,
)


# 4. Define one additional quantity to record: each particle's total energy.
def total_energy(state, time_s):
    # State arrays have shape (number of particles, number of coordinates).
    positions = state.positions[:, 0]
    velocities = state.velocities[:, 0]
    return 0.5 * trap.mass_kg * velocities**2 + trap.potential_energy_j(positions)


# 5. Run. Position and velocity histories are recorded by default.
result = verlet_run_sim(
    config,
    model,
    initial_state=initial_state,
    quantities=[verlet_quantity("energy_j", total_energy)],
)

# 6. Inspect and plot the result.
print("Steps completed:", result.steps_completed)
print("Recorded checkpoints:", len(result.hist_time))
print("Final energies (J):", result.quantity_history["energy_j"][-1])

ax = None
for index in range(config.num_points):
    # History axes are (checkpoint, particle, coordinate).
    ax = plot_line(
        result.hist_time * 1e3,
        result.hist_position[:, index, 0] * 1e6,
        label=f"Particle {index}",
        x_label="Time (ms)",
        y_label="Position (µm)",
        title="Motion in a harmonic trap",
        ax=ax,
    )
plot_show()
