"""Write a custom classical model: a driven, damped Duffing oscillator.

Despite the historical filename, this is a nonlinear oscillator. All quantities
use dimensionless units. Start with harmonic_trap.py for a physical trap model.

Run: python examples/simulations/verlet/harmonic_osci.py
Histories stay in memory; this example does not write files.
"""

import numpy as np

from xscript.runtime.simulations import VerletConfig, VerletInitialState, VerletModel, verlet_run_sim
from xscript.tools import plot_line, plot_show


# 1. Define the equation: x'' = -alpha*x - beta*x**3 - damping*x' + drive.
alpha = -1.0
beta = 1.0
damping = 0.2
drive_amplitude = 0.3
drive_frequency = 1.2


def acceleration(state, time):
    return (
        -alpha * state.positions
        - beta * state.positions**3
        - damping * state.velocities
        + drive_amplitude * np.cos(drive_frequency * time)
    )


# A custom model supplies its acceleration directly, without a physical adapter.
model = VerletModel(accelerations=[acceleration])


# 2. Prepare one oscillator with a small displacement and zero velocity.
initial_state = VerletInitialState(positions=[0.2], velocities=0.0)

# 3. Use midpoint integration because the damping depends on velocity.
config = VerletConfig(
    num_points=initial_state.num_points,
    num_steps=30_000, dt=0.01, save_every=10, method="midpoint",
)

# 4. Run and record positions and velocities in memory.
result = verlet_run_sim(
    config, model, initial_state=initial_state,
)
print("Steps completed:", result.steps_completed)

# 5. Read the first particle's only coordinate at each recorded time.
position = result.hist_position[:, 0, 0]
velocity = result.hist_velocity[:, 0, 0]

plot_line(
    result.hist_time, position,
    x_label="Time", y_label="Position", title="Driven, damped Duffing oscillator",
)
plot_line(
    position, velocity,
    x_label="Position", y_label="Velocity", title="Phase space",
)
plot_show()
