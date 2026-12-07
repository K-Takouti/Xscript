"""A classical physical model adapted to the existing Velocity-Verlet workflow."""

import numpy as np

from xscript.atoms import RB85
from xscript.physics.models import HarmonicTrap, harmonic_trap_verlet
from xscript.simulations import (
    RecordingPolicy,
    RunParameter,
    RunProvenance,
    VerletConfig,
    VerletState,
    verlet_quantity,
    verlet_run_sim,
)
from xscript.tools import plot_line, plot_show

trap = HarmonicTrap(mass_kg=RB85.mass_kg, omega_rad_s=2 * np.pi * 1e3)
model = trap.adapt(harmonic_trap_verlet)


# Initial preparation and recorded quantities are choices for this run.
def initial_position(idx: int) -> float:
    return trap.center_m + (idx + 1) * 0.5e-6


def initial_velocity(idx: int) -> float:
    return 0.0


def total_energy(state: VerletState, time_s: float) -> np.ndarray:
    kinetic = 0.5 * trap.mass_kg * state.velocities[:, 0]**2
    return kinetic + trap.potential_energy_j(state.positions[:, 0])


def near_encounter(state, context):
    """Record every checkpoint while any two active particles are within 0.1 µm.

    These independent particles pass through one another; this is a proximity
    recording example, not a collision force. Other checkpoints keep every=10.
    """
    positions = np.sort(state.positions[state.active, 0])
    return bool(np.any(np.diff(positions) < 0.1e-6))


config = VerletConfig(num_points=3, num_steps=5000, dt=1e-6, save_every=10)
result = verlet_run_sim(
    config,
    model,
    position_fn=initial_position,
    velocity_fn=initial_velocity,
    quantities=[verlet_quantity("energy_j", total_energy)],
    recording=RecordingPolicy(every=config.save_every, condition=near_encounter),
    provenance=RunProvenance(
        model="HarmonicTrap",
        recipe="examples/simulations/verlet/harmonic_trap.py",
        parameters={
            "mass_kg": RunParameter(trap.mass_kg, "kg", "RB85 species data"),
            "omega_rad_s": RunParameter(trap.omega_rad_s, "rad/s"),
            "center_m": RunParameter(trap.center_m, "m"),
        },
    ),
)

# Position, velocity and escape status are still recorded automatically.
ax = plot_line(
    result.hist_time * 1e3,
    result.hist_position[:, 0, 0] * 1e6,
    label="Particle 0",
    x_label="Time (ms)",
    y_label="Position (µm)",
    title="Classical motion in a harmonic trap",
)
for idx in range(1, config.num_points):
    plot_line(
        result.hist_time * 1e3,
        result.hist_position[:, idx, 0] * 1e6,
        label=f"Particle {idx}",
        ax=ax,
    )

print("Final energies (J):", result.quantity_history["energy_j"][-1])
print("Saved checkpoints (denser near encounters):", result.num_frames)
plot_show()
