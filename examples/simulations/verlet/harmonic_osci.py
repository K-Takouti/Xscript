from xscript.simulations.implementations.verlet import (
    VerletConfig,
    VerletModel,
    VerletState,
    verlet_escape,
    verlet_quantity,
    verlet_run_sim,
    when,
)
from xscript.tools.tools_plot import *

import numpy as np


# ----------------------------------- Config
config = VerletConfig(
    num_points=6,
    num_steps=30000,
    save_every=10,
    dt=0.01,
    method="midpoint",  # The damping forces depend on velocity.
)


# ----------------------------------- Parameters
delta = 0.2
alpha = -1.0
beta = 1.0

drive_amp = 0.3
drive_freq = 1.2

rng = np.random.default_rng(seed=42)

thermal_strength = 0.05
spike_probability = 0.0005
spike_strength = 50.0

speed_limit = 3.0
emergency_damping = 2.0

escape_position = 1.5


# ----------------------------------- Initial state
def get_init_position(idx: int) -> float:
    return 0.2 + idx * 0.0001

def get_init_velocity(idx: int) -> float:
    return 0.0


# ----------------------------------- Accelerations
def duffing(state: VerletState, time: float) -> np.ndarray:
    x = state.positions

    return (
        -alpha * x
        - beta * x**3
    )

def damping(state: VerletState, time: float) -> np.ndarray:
    return (
        -delta
        * state.velocities
    )

def external_force(state: VerletState, time: float) -> np.float64:
    return (
        drive_amp
        * np.cos(drive_freq * time)
    )

def random_heating(state: VerletState, time: float) -> None:
    """Apply one discrete stochastic kick after each deterministic integration step."""
    shape = state.positions.shape

    noise = rng.normal(
        loc=0.0,
        scale=thermal_strength,
        size=shape,
    )

    spike = (
        rng.random((shape[0], 1))
        < spike_probability
    )

    spike_noise = rng.normal(
        loc=0.0,
        scale=spike_strength,
        size=shape,
    )

    state.velocities[state.active] += (
        np.sqrt(config.dt) * (noise + spike * spike_noise)[state.active]
    )


def high_speed_damping(state: VerletState, time: float) -> np.ndarray:
    return (
        -emergency_damping
        * state.velocities
    )


# ----------------------------------- Quantities
def energy_fn(state: VerletState, time: float) -> np.ndarray:
    x = state.positions[:, 0]
    v = state.velocities[:, 0]

    kinetic = 0.5 * v**2

    potential = (
        0.5 * alpha * x**2
        + 0.25 * beta * x**4
    )

    return kinetic + potential

energy = verlet_quantity(
    "energy",
    energy_fn,
)

# ----------------------------------- Conditions

def is_too_fast(state: VerletState, time: float) -> np.ndarray:
    return (
        np.abs(state.velocities[:, 0])
        > speed_limit
    )

def has_escaped(state: VerletState, time: float) -> np.ndarray:
    return (
        np.abs(state.positions[:, 0])
        > escape_position
    )

# ----------------------------------- Model

model = VerletModel(
    position_fn=get_init_position,
    velocity_fn=get_init_velocity,

    quantities=[
        energy,
    ],

    accelerations=[
        duffing,
        damping,
        external_force,

        when(
            is_too_fast,
            high_speed_damping,
        ),
    ],

    actions=[
        random_heating,
        when( has_escaped, verlet_escape()),
    ],
)

# ----------------------------------- Run
result = verlet_run_sim(
    config,
    model,
)

# ----------------------------------- Results
print(
    "Steps completed:",
    result.steps_completed,
)

print(
    "Escaped:",
    result.escaped,
)

print(
    "Escape probability:",
    result.escape_probability,
)

# ----------------------------------- Position vs time
axes = plot_grid(config.num_points)
for idx, ax in enumerate(axes):

    plot_line(
        result.hist_time,
        result.hist_position[:, idx, 0],

        x_label="time",
        y_label="position",

        title=f"x0 = {get_init_position(idx)}",

        ax=ax,
    )


# ----------------------------------- Phase space
axes = plot_grid(config.num_points)
for idx, ax in enumerate(axes):

    plot_line(
        result.hist_position[:, idx, 0],
        result.hist_velocity[:, idx, 0],

        x_label="position",
        y_label="velocity",

        title=f"x0 = {get_init_position(idx)}",

        ax=ax,
    )


# ----------------------------------- Energy
axes = plot_grid(config.num_points)
for idx, ax in enumerate(axes):

    plot_line(
        result.hist_time,
        result.quantity_history["energy"][:, idx],

        x_label="time",
        y_label="energy",

        title=f"Energy - particle {idx}",

        ax=ax,
    )

plot_show()
