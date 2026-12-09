"""Classical particle simulation with Velocity-Verlet and midpoint integration."""

from __future__ import annotations

from dataclasses import dataclass
from numbers import Integral, Real
from pathlib import Path
from typing import Callable, Literal, Optional, Sequence, TypeVar, Union

import numpy as np
from numpy.typing import ArrayLike

from xscript.physics import ModelAdapter, PhysicalModel
from xscript.runtime.simulations.core import (
    RecordingPolicy,
    SimulationConditional,
    SimulationConfig,
    SimulationContext,
    SimulationResult,
    SimulationProgress,
    SimulationQuantity,
    SimulationRunner,
    SimulationState,
    _validate_quantities,
    when,
)
from xscript.runtime.simulations.provenance import RunProvenance, make_run_metadata


PhysicalModelT = TypeVar("PhysicalModelT", bound=PhysicalModel)


def _positive_integer(value, name):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be an integer")
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return int(value)


# ----------------------------------- Configuration
@dataclass(frozen=True, init=False)
class VerletConfig(SimulationConfig):
    """Classical integration settings; dt is in seconds.

    Use velocity_verlet for position/time-dependent accelerations. Use midpoint
    for deterministic velocity-dependent accelerations such as damping. Both
    methods are second order within their contracts; neither is an SDE solver.
    Particle count belongs to VerletInitialState. num_points is an optional
    compatibility constraint, required only by legacy initializer callbacks.
    """

    dt: float
    num_points: Optional[int] = None
    method: Literal["velocity_verlet", "midpoint"] = "velocity_verlet"

    # Explicit initialization preserves keyword-only fields on Python 3.9.
    def __init__(
        self,
        num_steps: int,
        save_every: int = 10,
        *,
        num_points: Optional[int] = None,
        dt: float,
        method: Literal["velocity_verlet", "midpoint"] = "velocity_verlet",
    ) -> None:
        object.__setattr__(self, "num_steps", num_steps)
        object.__setattr__(self, "save_every", save_every)
        object.__setattr__(self, "num_points", num_points)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "method", method)
        self.__post_init__()

    def __post_init__(self) -> None:
        super().__post_init__()

        if self.num_points is not None:
            object.__setattr__(self, "num_points", _positive_integer(self.num_points, "num_points"))

        if not np.isfinite(self.dt) or self.dt <= 0:
            raise ValueError("dt must be finite and positive")
        if self.method not in ("velocity_verlet", "midpoint"):
            raise ValueError("method must be 'velocity_verlet' or 'midpoint'")


# ----------------------------------- Initial preparation
def _preparation_array(values: ArrayLike, name: str) -> np.ndarray:
    array = np.asarray(values)
    if array.dtype.kind not in "iuf":
        raise TypeError(f"{name} must contain real numbers")
    array = np.array(array, dtype=float, copy=True)
    if array.ndim == 0:
        array = array.reshape(1, 1)
    elif array.ndim == 1:
        array = array[:, None]
    if array.ndim != 2 or 0 in array.shape:
        raise ValueError(
            f"{name} must be a scalar, a nonempty 1D list, or a (points, dimensions) array"
        )
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values")
    return array


def _initial_vector(function: Callable[[int], object], index: int, name: str) -> np.ndarray:
    value = np.asarray(function(index))
    if value.ndim == 0:
        value = value.reshape(1)
    if value.ndim != 1 or value.size == 0:
        raise ValueError(f"{name} must return a scalar or one-dimensional vector")
    return value


@dataclass(frozen=True, init=False, eq=False)
class VerletInitialState:
    """Particle preparation, independent of the model and integration method.

    ``positions`` is a scalar for one 1D particle, a 1D array for multiple 1D
    particles, or a (num_points, dimensions) array. For one 3D particle use
    ``[[x, y, z]]``. ``velocities`` must have the same shape, or be a scalar
    applied to every coordinate (explicitly use 0.0 for particles at rest).
    Units follow the model: meters and meters/second for bundled physical models.

    Inputs are copied into read-only 2D arrays. Each run takes fresh copies;
    this object describes preparation, not a mutable runtime state or restart.
    Particle count is derived from positions. If the optional legacy constraint
    ``VerletConfig.num_points`` is supplied, it must agree.
    """

    positions: np.ndarray
    velocities: np.ndarray

    def __init__(self, positions: ArrayLike, velocities: ArrayLike) -> None:
        scalar_velocity = np.asarray(velocities).ndim == 0
        positions = _preparation_array(positions, "positions")
        velocities = _preparation_array(velocities, "velocities")
        if scalar_velocity:
            velocities = np.full(positions.shape, velocities.item())
        if velocities.shape != positions.shape:
            raise ValueError("velocities must match positions.shape, or be a scalar")
        positions.flags.writeable = False
        velocities.flags.writeable = False
        object.__setattr__(self, "positions", positions)
        object.__setattr__(self, "velocities", velocities)

    def __reduce__(self):
        # Reconstruct through validation so serialized preparations stay read-only.
        return type(self), (self.positions, self.velocities)

    @property
    def num_points(self) -> int:
        return self.positions.shape[0]

    @property
    def dimensions(self) -> int:
        return self.positions.shape[1]

    @classmethod
    def from_functions(
        cls, num_points: int, *, position_fn: Callable[[int], object],
        velocity_fn: Callable[[int], object],
    ) -> VerletInitialState:
        """Evaluate per-particle initializers once and retain reusable preparation.

        Each function receives a particle index and returns a scalar or vector.
        The resulting preparation is independent of callbacks and model state.
        """
        count = _positive_integer(num_points, "num_points")
        for name, function in (("position_fn", position_fn), ("velocity_fn", velocity_fn)):
            if not callable(function):
                raise TypeError(f"{name} must be callable")
        return cls(
            positions=np.stack([_initial_vector(position_fn, i, "position_fn") for i in range(count)]),
            velocities=np.stack([_initial_vector(velocity_fn, i, "velocity_fn") for i in range(count)]),
        )

    @classmethod
    def gaussian(
        cls,
        num_points: int,
        *,
        position_std: float,
        velocity_std: float,
        position_mean: float = 0.0,
        velocity_mean: float = 0.0,
        dimensions: int = 1,
        seed: Optional[int] = None,
    ) -> VerletInitialState:
        """Sample independent Gaussian coordinates once, when this is called.

        All axes use the supplied scalar means and standard deviations; no
        temperature, correlations or equilibrium distribution is inferred.
        Use velocity_std=0.0 and velocity_mean=0.0 to prepare particles at rest.
        Reusing the object reuses the samples. A seed reproduces the preparation
        without changing NumPy's global random state. For other distributions,
        generate arrays yourself and pass them to the constructor.
        """
        for name, value in (("num_points", num_points), ("dimensions", dimensions)):
            _positive_integer(value, name)
        for name, value in (("position_std", position_std), ("velocity_std", velocity_std),
                            ("position_mean", position_mean), ("velocity_mean", velocity_mean)):
            if (isinstance(value, (bool, np.bool_))
                    or not isinstance(value, Real) or not np.isfinite(value)):
                raise ValueError(f"{name} must be a finite real scalar")
        if position_std < 0 or velocity_std < 0:
            raise ValueError("position_std and velocity_std must be nonnegative")
        rng = np.random.default_rng(seed)
        shape = (num_points, dimensions)
        return cls(
            positions=rng.normal(position_mean, position_std, size=shape),
            velocities=rng.normal(velocity_mean, velocity_std, size=shape),
        )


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

VerletAcceleration = Union[VerletAccelerationFunction, SimulationConditional]
VerletAction = Union[VerletActionFunction, SimulationConditional]


# ----------------------------------- Model
@dataclass(frozen=True)
class VerletModel:
    """Inputs for a Velocity-Verlet simulation.

    Prefer VerletInitialState at run time for preparation. Legacy initializer
    callbacks may be supplied here or at run time. Existing direct models can
    also supply quantities, actions and stopping conditions; run arguments add
    to those selections. Physical-model adapters can supply just accelerations.
    """

    position_fn: Optional[VerletInitialFunction] = None
    velocity_fn: Optional[VerletInitialFunction] = None
    quantities: Sequence[SimulationQuantity] = ()
    accelerations: Sequence[VerletAcceleration] = ()
    actions: Sequence[VerletAction] = ()
    stop_conditions: Sequence[VerletConditionFunction] = ()


@dataclass(frozen=True)
class VerletAdapter(ModelAdapter[PhysicalModelT, VerletModel]):
    """Translate a physical model for Xscript's own Velocity-Verlet integrator.

    Model-specific mathematics lives in the supplied builder. The builder
    returns ``VerletModel``; preparation and run choices may be supplied later.
    This adapter performs no integration and imports no physical model classes.
    """

    build_model: Callable[[PhysicalModelT], VerletModel]

    def adapt(self, model: PhysicalModelT) -> VerletModel:
        translated = self.build_model(model)
        if not isinstance(translated, VerletModel):
            raise TypeError("A Verlet adapter builder must return a VerletModel")
        return translated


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
    allowed_mask: Optional[np.ndarray] = None,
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
    if not np.all(np.isfinite(array)):
        raise ValueError("acceleration must contain only finite values")

    try:
        # The accumulator owns its data; a second copy of every force output
        # is unnecessary. Broadcasting is a read-only view.
        return np.broadcast_to(array, target_shape)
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
    active = state.active

    if not np.any(active):
        return np.zeros_like(state.positions, dtype=float)

    # Acceleration functions see only particles still participating in the
    # simulation. This prevents escaped particles from affecting interactions.
    all_active = bool(np.all(active))
    selection = slice(None) if all_active else active

    def readonly(array):
        view = array.view()
        view.flags.writeable = False
        return view

    active_state = VerletState(
        active=readonly(active if all_active else np.ones(np.count_nonzero(active), dtype=bool)),
        positions=readonly(state.positions[selection]),
        velocities=readonly(state.velocities[selection]),
        accelerations=readonly(state.accelerations[selection]),
    )

    active_total = np.zeros_like(active_state.positions, dtype=float)

    for acceleration in accelerations:
        active_total += _evaluate_acceleration(
            acceleration,
            active_state,
            time,
        )

    if all_active:
        return active_total
    total = np.zeros_like(state.positions, dtype=float)
    total[active] = active_total
    return total


# ----------------------------------- Preparation compatibility and state creation
def _resolve_initial_state(
    model: VerletModel,
    config: VerletConfig,
    *,
    initial_state: Optional[VerletInitialState] = None,
    position_fn: Optional[VerletInitialFunction] = None,
    velocity_fn: Optional[VerletInitialFunction] = None,
) -> VerletInitialState:
    """Translate legacy choices into the single explicit preparation contract."""
    if initial_state is not None:
        if not isinstance(initial_state, VerletInitialState):
            raise TypeError("initial_state must be a VerletInitialState")
        if position_fn is not None or velocity_fn is not None:
            raise ValueError("Use initial_state or position_fn/velocity_fn, not both")
        if config.num_points is not None and initial_state.num_points != config.num_points:
            raise ValueError("initial_state.num_points must match config.num_points")
        # Explicit preparation replaces both legacy model initializers.
        return initial_state
    position_fn = model.position_fn if position_fn is None else position_fn
    velocity_fn = model.velocity_fn if velocity_fn is None else velocity_fn
    if position_fn is None or velocity_fn is None:
        raise ValueError(
            "Supply initial_state=VerletInitialState(positions=..., velocities=...), "
            "or both position_fn and velocity_fn on the model or at run time"
        )

    if config.num_points is None:
        raise ValueError(
            "Legacy initializers require config.num_points; prefer "
            "initial_state=VerletInitialState.from_functions(num_points, position_fn=..., velocity_fn=...)"
        )
    return VerletInitialState.from_functions(
        config.num_points, position_fn=position_fn, velocity_fn=velocity_fn,
    )


def _init_state(model: VerletModel, initial_state: VerletInitialState) -> VerletState:
    """Create the mutable run state from validated preparation, on every path."""
    positions = initial_state.positions.copy()
    state = VerletState(
        active=np.ones(initial_state.num_points, dtype=bool),
        positions=positions,
        velocities=initial_state.velocities.copy(),
        accelerations=np.zeros_like(positions),
    )
    state.accelerations = _evaluate_accelerations(model.accelerations, state, 0.0)
    return state


# ----------------------------------- Stepper
@dataclass
class VerletStepperVelocity:
    """Second-order Velocity-Verlet for position/time-dependent accelerations."""

    accelerations: Sequence[VerletAcceleration]

    def step(
        self,
        state: VerletState,
        context: SimulationContext,
    ) -> None:
        active = state.active

        if not np.any(active):
            return

        selection = slice(None) if np.all(active) else active
        dt = _verlet_config(context).dt
        time = _verlet_time(context)

        state.velocities[selection] += (
            0.5 * state.accelerations[selection] * dt
        )

        state.positions[selection] += state.velocities[selection] * dt

        new_accelerations = _evaluate_accelerations(
            self.accelerations,
            state,
            time,
        )

        state.velocities[selection] += (
            0.5 * new_accelerations[selection] * dt
        )

        state.accelerations[selection] = new_accelerations[selection]
        state.accelerations[~active] = 0.0


@dataclass
class VerletStepperMidpoint:
    """Explicit second-order Runge–Kutta on (position, velocity).

    Acceleration callbacks must be deterministic and read-only. Actions run only
    after the complete step, and can implement discrete kicks separately.
    """

    accelerations: Sequence[VerletAcceleration]

    def step(self, state: VerletState, context: SimulationContext) -> None:
        active = state.active
        if not np.any(active):
            return
        selection = slice(None) if np.all(active) else active
        dt = _verlet_config(context).dt
        time = _verlet_time(context)
        midpoint = _copy_state(state)
        midpoint.positions[selection] += 0.5 * dt * state.velocities[selection]
        midpoint.velocities[selection] += 0.5 * dt * state.accelerations[selection]
        acceleration = _evaluate_accelerations(self.accelerations, midpoint, time - 0.5 * dt)
        state.positions[selection] += dt * midpoint.velocities[selection]
        state.velocities[selection] += dt * acceleration[selection]
        state.accelerations = _evaluate_accelerations(self.accelerations, state, time)


# ----------------------------------- Built-in quantities
def _position(state: VerletState, time: float) -> np.ndarray:
    return state.positions


def _velocity(state: VerletState, time: float) -> np.ndarray:
    return state.velocities


def _escaped(state: VerletState, time: float) -> np.ndarray:
    return ~state.active


# ----------------------------------- Result
@dataclass
class VerletResult(SimulationResult[VerletState]):
    """Common simulation result with particle-history convenience properties."""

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
    accelerations: Sequence[VerletAcceleration],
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
                accelerations,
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
    *,
    initial_state: Optional[VerletInitialState] = None,
    position_fn: Optional[VerletInitialFunction] = None,
    velocity_fn: Optional[VerletInitialFunction] = None,
    record: Union[str, Sequence[str]] = ("position", "velocity", "escaped"),
    quantities: Sequence[SimulationQuantity] = (),
    actions: Sequence[VerletAction] = (),
    stop_conditions: Sequence[VerletConditionFunction] = (),
    on_progress: Optional[Callable[[SimulationProgress], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    progress_interval_s: float = 0.1,
    provenance: Optional[RunProvenance] = None,
    recording_directory: Optional[Union[str, Path]] = None,
    checkpoint_interval: int = 1,
    recording: Optional[RecordingPolicy] = None,
) -> VerletResult:
    """Run a direct or adapted model through the shared SimulationRunner.

    Supply ``initial_state=VerletInitialState(positions=..., velocities=...)``.
    Its shape supplies the particle count; config.num_points can be omitted.
    It works with either integration method and overrides both model initializers.
    Combining it with run-time position_fn/velocity_fn is an error. Initial
    accelerations are computed from the model; all particles start active at t=0.

    Run-time initializers override those on the model when supplied. Quantities,
    actions and stopping conditions extend those on the model. In each category,
    model entries precede run-time additions. ``record`` selects automatic position,
    velocity and escape histories (all three by default; () disables them).
    All quantity names must be distinct. The model is not modified.
    Progress and cancellation are checked between complete steps. Cancelled runs
    return partial recordings. Physical parameters and units can be supplied in
    ``provenance``; initial arrays and numerical configuration are captured automatically.
    ``recording_directory`` writes histories to memory-mapped NPY files in a new
    directory; otherwise they use RAM. ``recording`` replaces save_every with a
    shared RecordingPolicy; its condition receives (state, context). Known
    schedules preallocate storage; event/change schedules grow as needed.
    Use method='midpoint' in the configuration for velocity-dependent
    accelerations such as damping. checkpoint_interval sets disk commit cadence
    in saved frames (default 1), without changing which observations are selected.
    """
    if not isinstance(config, VerletConfig):
        raise TypeError("config must be a VerletConfig")
    if not isinstance(model, VerletModel):
        raise TypeError("model must be a VerletModel; adapt physical models before running")
    automatic_quantities = {
        "position": verlet_quantity("position", _position),
        "velocity": verlet_quantity("velocity", _velocity),
        "escaped": verlet_quantity("escaped", _escaped),
    }
    selected = (record,) if isinstance(record, str) else tuple(record)
    if any(not isinstance(name, str) or name not in automatic_quantities for name in selected):
        raise ValueError("record may contain only 'position', 'velocity', and 'escaped'")
    run_quantities = [automatic_quantities[name] for name in selected]
    run_quantities.extend((*model.quantities, *quantities))
    _validate_quantities(run_quantities)
    preparation = _resolve_initial_state(
        model, config, initial_state=initial_state,
        position_fn=position_fn, velocity_fn=velocity_fn,
    )
    state = _init_state(model, preparation)
    stepper_type = (
        VerletStepperMidpoint if config.method == "midpoint" else VerletStepperVelocity
    )
    stepper = stepper_type(model.accelerations)
    runner = SimulationRunner(
        config=config,
        stepper=stepper,
        actions=[_runner_action(action, model.accelerations) for action in (*model.actions, *actions)],
        stop_conditions=[
            _runner_stop_condition(condition)
            for condition in (*model.stop_conditions, *stop_conditions)
        ],
        quantities=run_quantities,
        recording=recording,
    )
    metadata = make_run_metadata(
        config,
        backend={"name": "xscript", "solver": config.method},
        preparation={"positions": state.positions, "velocities": state.velocities},
        provenance=provenance,
        callbacks={
            "accelerations": model.accelerations,
            "quantities": run_quantities,
            "actions": [*model.actions, *actions],
            "stop_conditions": [*model.stop_conditions, *stop_conditions],
        },
        recording=runner.recording_policy,
        storage={"mode": "disk" if recording_directory is not None else "ram",
                 "checkpoint_interval": checkpoint_interval},
    )

    outcome = runner.run(
        state,
        on_progress=on_progress,
        should_cancel=should_cancel,
        progress_interval_s=progress_interval_s,
        recording_directory=recording_directory,
        checkpoint_interval=checkpoint_interval,
    )

    return VerletResult(
        step_history=outcome.step_history,
        hist_time=outcome.step_history.astype(float) * config.dt,
        quantity_history=outcome.quantity_history,
        final_state=_copy_state(state),
        steps_completed=outcome.steps_completed,
        finish_reason=outcome.finish_reason,
        metadata=metadata,
    )


__all__ = [
    "VerletAdapter",
    "VerletConfig",
    "VerletInitialState",
    "VerletModel",
    "VerletResult",
    "VerletState",
    "when",
    "verlet_quantity",
    "verlet_escape",
    "verlet_run_sim",
]
