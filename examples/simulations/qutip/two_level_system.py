import numpy as np

from xscript.physics.models import TwoLevelSystem, two_level_qutip
from xscript.simulations import (
    QutipConfig,
    QutipRunState,
    RecordingPolicy,
    RunParameter,
    RunProvenance,
    qutip_run_sim,
)
from xscript.tools import plot_line, plot_show


system = TwoLevelSystem(
    rabi_rad_s=2 * np.pi * 1e6,
    detuning_rad_s=2 * np.pi * 0.5e6,
    decay_rate_s=0.2e6,       # Excited-state population decay, 1/s.
    dephasing_rate_s=0.1e6,   # Additional coherence decay, 1/s (no 2*pi).
)
model = system.adapt(two_level_qutip)

# These are choices for this run, independent of the model's translation.
initial_state = model.states["ground"]
target_population = 0.6


def reached_population(state: QutipRunState, time_s: float) -> bool:
    population = model.expectation("population_e", state.physical_state, time_s=time_s)
    return float(population) >= target_population


config = QutipConfig(
    num_steps=1000,
    dt_s=5e-9,
    save_every=5,
    solver_options={"atol": 1e-10, "rtol": 1e-9},
)

result = qutip_run_sim(
    config,
    model,
    initial_state=initial_state,
    record=["population_g", "population_e"],
    stop_conditions=[reached_population],
    # Logarithmic times round up to checkpoints. Also save whenever the excited
    # population changes by 0.025 from the previous saved frame, for any reason.
    recording=RecordingPolicy.at_times(
        np.geomspace(config.dt_s, config.num_steps * config.dt_s, 120),
        dt_s=config.dt_s,
        start_time_s=config.start_time_s,
        quantity="population_e",
        change=0.025,
    ),
    provenance=RunProvenance(
        model="TwoLevelSystem",
        recipe="examples/simulations/qutip/two_level_system.py",
        parameters={
            "rabi_rad_s": RunParameter(system.rabi_rad_s, "rad/s"),
            "detuning_rad_s": RunParameter(system.detuning_rad_s, "rad/s"),
            "decay_rate_s": RunParameter(system.decay_rate_s, "1/s"),
            "dephasing_rate_s": RunParameter(system.dephasing_rate_s, "1/s"),
            "target_population": RunParameter(target_population, "1"),
        },
    ),
)
print("Run finished:", result.finish_reason)
print("Saved checkpoints:", result.step_history.size)


# ---
ax = plot_line(
    result.hist_time * 1e6, result.quantity_history["population_g"],
    label="Ground", x_label="Time (µs)", y_label="Population",
    title="Two-level decay and dephasing with a stopping condition",
)
plot_line(
    result.hist_time * 1e6, result.quantity_history["population_e"],
    label="Excited", ax=ax,
)
plot_show()


