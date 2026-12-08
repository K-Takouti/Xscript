"""Simulate a two-level atom using physical laser and atomic inputs.

Requires the qutip and arc extras.
Run: python examples/simulations/qutip/laser_driven_atom.py
Histories stay in memory; this example does not write files.
"""

from xscript.physics.experiments import default_laser_experiment, run_laser_experiment
from xscript.runtime.simulations import QutipConfig, QutipInitialState
from xscript.tools import plot_line, plot_show


# 1. Prepare the supplied Rb85 experiment: a selected D2 transition, a Gaussian
# laser beam, and optical attenuation. The helper provides a consistent setup.
experiment = default_laser_experiment()

# 2. Edit the laser settings for this run.
experiment.laser.power_mw = 0.01
experiment.laser.waist_um = 30.0

# 3. Choose observation times: 1 µs total, recording every fifth observation.
config = QutipConfig(num_steps=1000, dt_s=1e-9, save_every=5)

# 4. Start in the ground state and run.
# The recipe derives the drive strength and detuning from the atom and laser,
# builds the two-level model, and records the ground/excited populations.
initial_state = QutipInitialState(state="ground")
result = run_laser_experiment(experiment, config, initial_state=initial_state)

# 5. Inspect and plot the result.
print("Final excited population:", result.quantity_history["population_e"][-1])
ax = plot_line(
    result.hist_time * 1e6,
    result.quantity_history["population_g"],
    label="Ground",
    x_label="Time (µs)",
    y_label="Population",
    title="Laser-driven atom",
)
plot_line(
    result.hist_time * 1e6,
    result.quantity_history["population_e"],
    label="Excited",
    ax=ax,
)
plot_show()
