from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

import numpy as np

from xscript.simulations.base_simulation import (
    SimulationConditional,
    SimulationConfig,
    SimulationContext,
    SimulationQuantity,
    SimulationRunner,
    SimulationState,
    when,
)


# ----------------------------------- Configuration
@dataclass(frozen=True, kw_only=True)
class VerletConfig(SimulationConfig):
    """Configuration for a Velocity-Verlet simulation."""

    num_points: int
    dt: float

    def __post_init__(self) -> None:
        super().__post_init__()

        if self.num_points <= 0:
            raise ValueError("num_points must be positive")

        if self.dt <= 0:
            raise ValueError("dt must be positive")


# ----------------------------------- State
@dataclass
class VerletState(SimulationState):
    active: np.ndarray
    positions: np.ndarray
    velocities: np.ndarray
    accelerations: np.ndarray

    @property
    def is_finished(self) -> bool:
        return not bool(np.any(self.active))

    def deactivate(self, mask=None) -> None:
        if mask is None:
            self.active[:] = False
        else:
            self.active[mask] = False


# ----------------------------------- User-facing function types
VerletInitialFunction = Callable[[int], object]
VerletAccelerationFunction = Callable[[VerletState, float], object]
VerletActionFunction = Callable[[VerletState, float], object]
VerletConditionFunction = Callable[[VerletState, float], object]
VerletQuantityFunction = Callable[[VerletState, float], object]

VerletAcceleration = VerletAccelerationFunction | SimulationConditional
VerletAction = VerletActionFunction | SimulationConditional


# ----------------------------------- Model
@dataclass(frozen=True)
class VerletModel:
    """Physical definition of a Velocity-Verlet simulation."""

    position_fn: VerletInitialFunction
    velocity_fn: VerletInitialFunction
    quantities: Sequence[SimulationQuantity] = ()
    accelerations: Sequence[VerletAcceleration] = ()
    actions: Sequence[VerletAction] = ()
    stop_conditions: Sequence[VerletConditionFunction] = ()


# ----------------------------------- Small adapters
def _verlet_config(context: SimulationContext) -> VerletConfig:
    if not isinstance(context.config, VerletConfig):
        raise TypeError("Verlet components require VerletConfig")

    return context.config


def _verlet_time(context: SimulationContext) -> float:
    return context.step_number * _verlet_config(context).dt


def verlet_quantity(
    name: str,
    function: VerletQuantityFunction,
    *,
    record: bool = True,
) -> SimulationQuantity:
    """Create a Verlet quantity from a ``(state, time)`` function."""

    def evaluate(state: SimulationState, context: SimulationContext):
        if not isinstance(state, VerletState):
            raise TypeError("Verlet quantities require VerletState")

        return function(state, _verlet_time(context))

    return SimulationQuantity(
        name=name,
        function=evaluate,
        record=record,
    )


def verlet_escape() -> VerletActionFunction:
    """Create an action that deactivates the affected particles."""

    def escape(state: VerletState, time: float):
        state.deactivate()

    return escape


# ----------------------------------- Conditions
def _condition_mask(
    condition: VerletConditionFunction,
    state: VerletState,
    time: float,
) -> np.ndarray:
    result = np.asarray(condition(state, time), dtype=bool)

    if result.ndim == 0:
        return np.full(state.active.shape, bool(result), dtype=bool)

    if result.shape != state.active.shape:
        raise ValueError(
            "condition must return a bool or one Boolean per point"
        )

    return result


# ----------------------------------- Actions
def _copy_state(state: VerletState) -> VerletState:
    return VerletState(
        active=state.active.copy(),
        positions=state.positions.copy(),
        velocities=state.velocities.copy(),
        accelerations=state.accelerations.copy(),
    )


def _merge_state(
    state: VerletState,
    proposed: VerletState,
    mask: np.ndarray,
) -> None:
    state.active[mask] = proposed.active[mask]
    state.positions[mask] = proposed.positions[mask]
    state.velocities[mask] = proposed.velocities[mask]
    state.accelerations[mask] = proposed.accelerations[mask]


def _apply_action(
    action: VerletAction,
    state: VerletState,
    time: float,
    allowed_mask: np.ndarray | None = None,
) -> bool:
    if isinstance(action, SimulationConditional):
        mask = _condition_mask(action.condition, state, time)
        mask &= state.active

        if allowed_mask is not None:
            mask &= allowed_mask

        if not np.any(mask):
            return False

        return _apply_action(
            action.effect,
            state,
            time,
            allowed_mask=mask,
        )

    if not callable(action):
        raise TypeError("Verlet actions must be callable or created with when()")

    if allowed_mask is None:
        changed = action(state, time)
        return changed is not False

    proposed = _copy_state(state)
    changed = action(proposed, time)

    if changed is False:
        return False

    _merge_state(state, proposed, allowed_mask)
    return True


# ----------------------------------- Accelerations
def _acceleration_values(
    values: object,
    target_shape: tuple[int, ...],
) -> np.ndarray:
    array = np.asarray(values, dtype=float)

    try:
        return np.array(
            np.broadcast_to(array, target_shape),
            dtype=float,
            copy=True,
        )
    except ValueError as exc:
        raise ValueError(
            "acceleration must return a value broadcastable to "
            f"{target_shape}; received {array.shape}"
        ) from exc


def _evaluate_acceleration(
    acceleration: VerletAcceleration,
    state: VerletState,
    time: float,
) -> np.ndarray:
    if isinstance(acceleration, SimulationConditional):
        mask = _condition_mask(acceleration.condition, state, time)
        mask &= state.active

        values = _evaluate_acceleration(
            acceleration.effect,
            state,
            time,
        )

        mask_shape = (mask.size,) + (1,) * (values.ndim - 1)
        return np.where(mask.reshape(mask_shape), values, 0.0)

    if not callable(acceleration):
        raise TypeError(
            "Verlet accelerations must be callable or created with when()"
        )

    return _acceleration_values(
        acceleration(state, time),
        state.positions.shape,
    )


def _evaluate_accelerations(
    accelerations: Sequence[VerletAcceleration],
    state: VerletState,
    time: float,
) -> np.ndarray:
    total = np.zeros_like(state.positions, dtype=float)
    active = state.active

    if not np.any(active):
        return total

    # Acceleration functions see only particles still participating in the
    # simulation. This prevents escaped particles from affecting interactions.
    active_state = VerletState(
        active=np.ones(np.count_nonzero(active), dtype=bool),
        positions=state.positions[active].copy(),
        velocities=state.velocities[active].copy(),
        accelerations=state.accelerations[active].copy(),
    )

    active_total = np.zeros_like(active_state.positions, dtype=float)

    for acceleration in accelerations:
        active_total += _evaluate_acceleration(
            acceleration,
            active_state,
            time,
        )

    total[active] = active_total
    return total


# ----------------------------------- State creation
def _initial_vector(
    function: VerletInitialFunction,
    index: int,
    name: str,
) -> np.ndarray:
    value = np.asarray(function(index), dtype=float)

    if value.ndim == 0:
        value = value.reshape(1)

    if value.ndim != 1:
        raise ValueError(
            f"{name} must return a scalar or one-dimensional vector"
        )

    return value


def _init_state(
    model: VerletModel,
    config: VerletConfig,
) -> VerletState:
    positions = np.stack([
        _initial_vector(model.position_fn, index, "position_fn")
        for index in range(config.num_points)
    ])

    velocities = np.stack([
        _initial_vector(model.velocity_fn, index, "velocity_fn")
        for index in range(config.num_points)
    ])

    if positions.shape != velocities.shape:
        raise ValueError(
            "position_fn and velocity_fn must return vectors "
            "with matching dimensions"
        )

    state = VerletState(
        active=np.ones(config.num_points, dtype=bool),
        positions=positions,
        velocities=velocities,
        accelerations=np.zeros_like(positions, dtype=float),
    )

    state.accelerations = _evaluate_accelerations(
        model.accelerations,
        state,
        0.0,
    )

    return state


# ----------------------------------- Stepper
@dataclass
class VerletStepperVelocity:
    """Velocity-Verlet numerical stepper."""

    accelerations: Sequence[VerletAcceleration]

    def step(
        self,
        state: VerletState,
        context: SimulationContext,
    ) -> None:
        active = state.active

        if not np.any(active):
            return

        dt = _verlet_config(context).dt
        time = _verlet_time(context)

        state.velocities[active] += (
            0.5 * state.accelerations[active] * dt
        )

        state.positions[active] += state.velocities[active] * dt

        new_accelerations = _evaluate_accelerations(
            self.accelerations,
            state,
            time,
        )

        state.velocities[active] += (
            0.5 * new_accelerations[active] * dt
        )

        state.accelerations[active] = new_accelerations[active]
        state.accelerations[~active] = 0.0


# ----------------------------------- Built-in quantities
def _position(state: VerletState, time: float) -> np.ndarray:
    return state.positions


def _velocity(state: VerletState, time: float) -> np.ndarray:
    return state.velocities


def _escaped(state: VerletState, time: float) -> np.ndarray:
    return ~state.active


# ----------------------------------- Result
@dataclass
class VerletResult:
    step_history: np.ndarray
    hist_time: np.ndarray
    quantity_history: dict[str, np.ndarray]
    final_state: VerletState
    steps_completed: int

    @property
    def hist_position(self) -> np.ndarray:
        return self.quantity_history["position"]

    @property
    def hist_velocity(self) -> np.ndarray:
        return self.quantity_history["velocity"]

    @property
    def hist_escaped(self) -> np.ndarray:
        return self.quantity_history["escaped"]

    @property
    def final_positions(self) -> np.ndarray:
        return self.final_state.positions

    @property
    def final_velocities(self) -> np.ndarray:
        return self.final_state.velocities

    @property
    def escaped(self) -> np.ndarray:
        return ~self.final_state.active

    @property
    def num_frames(self) -> int:
        return self.step_history.size

    @property
    def escape_probability(self) -> float:
        return float(np.mean(self.escaped))


# ----------------------------------- Runner adapters
def _runner_action(
    action: VerletAction,
    stepper: VerletStepperVelocity,
) -> Callable[[SimulationState, SimulationContext], bool]:
    def apply(state: SimulationState, context: SimulationContext) -> bool:
        if not isinstance(state, VerletState):
            raise TypeError("Verlet actions require VerletState")

        time = _verlet_time(context)

        changed = _apply_action(
            action,
            state,
            time,
        )

        if changed:
            state.accelerations = _evaluate_accelerations(
                stepper.accelerations,
                state,
                time,
            )

        return changed

    return apply

def _runner_stop_condition(
    condition: VerletConditionFunction,
) -> Callable[[SimulationState, SimulationContext], object]:
    def evaluate(state: SimulationState, context: SimulationContext):
        if not isinstance(state, VerletState):
            raise TypeError("Verlet stop conditions require VerletState")

        return condition(state, _verlet_time(context))

    return evaluate


# ----------------------------------- Public entry point
def verlet_run_sim(
    config: VerletConfig,
    model: VerletModel,
) -> VerletResult:
    state = _init_state(model, config)
    stepper = VerletStepperVelocity(model.accelerations)

    runner = SimulationRunner(
        config=config,
        stepper=stepper,
        actions=[
            _runner_action(action, stepper)
            for action in model.actions
        ],
        stop_conditions=[
            _runner_stop_condition(condition)
            for condition in model.stop_conditions
        ],
        quantities=[
            verlet_quantity("position", _position),
            verlet_quantity("velocity", _velocity),
            verlet_quantity("escaped", _escaped),
            *model.quantities,
        ],
    )

    step_history, quantity_history, steps_completed = runner.run(state)

    return VerletResult(
        step_history=step_history,
        hist_time=step_history.astype(float) * config.dt,
        quantity_history=quantity_history,
        final_state=_copy_state(state),
        steps_completed=steps_completed,
    )


__all__ = [
    "VerletConfig",
    "VerletModel",
    "VerletResult",
    "VerletState",
    "when",
    "verlet_quantity",
    "verlet_escape",
    "verlet_run_sim",
]
