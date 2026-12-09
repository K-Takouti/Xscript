"""Shared simulation contracts and run control, independent of concrete solvers."""

from __future__ import annotations

from dataclasses import dataclass, field
from numbers import Integral
from pathlib import Path
from time import monotonic
from typing import Callable, Generic, Iterator, Literal, Optional, Protocol, Sequence, TypeVar, Union

import numpy as np

from xscript.runtime.simulations.recorder import _HistoryRecorder


# ----------------------------------- State
class SimulationState:
    """Base mutable state of a simulation."""

    @property
    def is_finished(self) -> bool:
        """Whether the simulation has naturally finished."""
        return False


# ----------------------------------- Configuration
@dataclass(frozen=True)
class SimulationConfig:
    """Configuration for an iterative simulation."""

    num_steps: int
    save_every: int = 10

    def __post_init__(self) -> None:
        for name, value in (("num_steps", self.num_steps), ("save_every", self.save_every)):
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral):
                raise TypeError(f"{name} must be an integer")

        if self.num_steps < 0:
            raise ValueError("num_steps must be non-negative")

        if self.save_every <= 0:
            raise ValueError("save_every must be positive")
        object.__setattr__(self, "num_steps", int(self.num_steps))
        object.__setattr__(self, "save_every", int(self.save_every))


# ----------------------------------- Context
@dataclass
class SimulationContext:
    """Runtime information for one simulation step."""

    config: SimulationConfig
    step_number: int
    _quantity_cache: dict[int, object] = field(
        default_factory=dict,
        repr=False,
    )

    def invalidate_quantities(self) -> None:
        self._quantity_cache.clear()

    def evaluate_quantity(
        self,
        quantity: SimulationQuantity,
        state: SimulationState,
    ) -> object:
        key = id(quantity)

        if key not in self._quantity_cache:
            self._quantity_cache[key] = quantity.function(state, self)

        return self._quantity_cache[key]


# ----------------------------------- Quantities
@dataclass(frozen=True)
class SimulationQuantity:
    """Named derived value of the current simulation state."""

    name: str
    function: Callable[[SimulationState, SimulationContext], object]
    record: bool = True

    def value(
        self,
        state: SimulationState,
        context: SimulationContext,
    ) -> object:
        return context.evaluate_quantity(self, state)


def quantity(
    name: str,
    function: Callable[[SimulationState, SimulationContext], object],
    *,
    record: bool = True,
) -> SimulationQuantity:
    return SimulationQuantity(
        name=name,
        function=function,
        record=record,
    )


# ----------------------------------- Recording policy
@dataclass(frozen=True)
class RecordingPolicy:
    """Select saved checkpoints; any configured criterion can request a save.

    ``every`` saves periodically by step number; ``steps`` supplies explicit
    checkpoints. ``condition(state, context)`` saves at each checkpoint where
    it returns True, independently of stopping. Callbacks must be read-only.
    ``quantity`` names a run quantity (including record=False quantities), and
    ``change`` is a positive absolute threshold in that quantity's units. A save
    occurs when any component changes by at least this amount since the last
    saved checkpoint, regardless of which criterion caused that previous save.

    Supplying a policy replaces config.save_every. An empty policy saves only
    the initial and final checkpoints, which are always retained. Policies are
    reusable across runs; comparison state belongs to the runner.
    """

    every: Optional[int] = None
    steps: Sequence[int] = ()
    condition: Optional[Callable[[SimulationState, SimulationContext], bool]] = None
    quantity: Optional[str] = None
    change: Optional[float] = None

    def __post_init__(self) -> None:
        steps = tuple(self.steps)
        for name, value in (("every", self.every), *(("step", step) for step in steps)):
            if name == "every" and value is None:
                continue
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral):
                raise TypeError(f"Recording {name} must be an integer")
            if value < (1 if name == "every" else 0):
                raise ValueError(f"Recording {name} is out of range")
        object.__setattr__(self, "steps", tuple(sorted(set(int(step) for step in steps))))
        if self.every is not None:
            object.__setattr__(self, "every", int(self.every))
        if self.condition is not None and not callable(self.condition):
            raise TypeError("Recording condition must be callable")
        if (self.quantity is None) != (self.change is None):
            raise ValueError("Recording quantity and change must be supplied together")
        if self.quantity is not None:
            if not isinstance(self.quantity, str) or not self.quantity:
                raise ValueError("Recording quantity must be a non-empty name")
            threshold = np.asarray(self.change)
            if (
                threshold.ndim != 0 or threshold.dtype.kind not in "iuf"
                or not np.isfinite(threshold) or threshold <= 0
            ):
                raise ValueError("Recording change must be a finite positive scalar")
            object.__setattr__(self, "change", float(threshold))

    @classmethod
    def at_times(
        cls, times_s: Sequence[float], *, dt_s: float, start_time_s: float = 0.0,
        **criteria,
    ) -> RecordingPolicy:
        """Map physical times to the first checkpoint at or after each time.

        Supply the run's checkpoint spacing and start time (Verlet starts at 0).
        For logarithmic recording, pass np.geomspace(first_time, last_time, count).
        Coincident checkpoints are deduplicated; result.hist_time holds the actual
        sampled times. This does not change integration or resolve events between
        checkpoints. Other policy criteria can be supplied as keyword arguments.
        """
        if not np.isfinite(dt_s) or dt_s <= 0 or not np.isfinite(start_time_s):
            raise ValueError("Recording dt_s must be positive and start_time_s finite")
        times = np.asarray(times_s, dtype=float)
        if times.ndim != 1 or not np.all(np.isfinite(times)):
            raise ValueError("Recording times must be a finite one-dimensional sequence")
        if np.any(times < start_time_s):
            raise ValueError("Recording times cannot precede start_time_s")
        scaled = (times - start_time_s) / dt_s
        if not np.all(np.isfinite(scaled)):
            raise ValueError("Recording times exceed the representable checkpoint range")
        nearest = np.rint(scaled)
        # Avoid rounding an aligned time up because of floating-point arithmetic.
        tolerance = 8 * np.finfo(float).eps * np.abs(scaled)
        aligned = np.abs(scaled - nearest) <= tolerance
        steps = np.where(aligned, nearest, np.ceil(scaled))
        return cls(steps=tuple(int(step) for step in steps), **criteria)


class _RecordingSchedule:
    """Per-run selection state and capacity bounds for a reusable policy."""

    def __init__(self, policy, config, quantities):
        self.policy = policy
        self.steps = frozenset(policy.steps)
        if any(step > config.num_steps for step in self.steps):
            raise ValueError("Recording steps cannot exceed config.num_steps")
        self.quantity = None
        self.reference = None
        if policy.quantity is not None:
            self.quantity = next((q for q in quantities if q.name == policy.quantity), None)
            if self.quantity is None:
                raise ValueError(f"Unknown recording quantity {policy.quantity!r}")

        capacity = 1 + (config.num_steps > 0)  # Initial and final, including early stops.
        if policy.every is not None and config.num_steps:
            capacity += (config.num_steps - 1) // policy.every
        capacity += sum(
            0 < step < config.num_steps
            and (policy.every is None or step % policy.every != 0)
            for step in self.steps
        )
        dynamic = policy.condition is not None or self.quantity is not None
        self.max_capacity = config.num_steps + 1 if dynamic else capacity
        self.capacity = min(self.max_capacity, max(16, capacity)) if dynamic else capacity

    def _value(self, state, context):
        value = np.asarray(self.quantity.value(state, context))
        if value.dtype.kind not in "biufc" or not np.all(np.isfinite(value)):
            raise ValueError("Change-based recording requires finite numerical quantities")
        if self.reference is not None and value.shape != self.reference.shape:
            raise ValueError("The change-based recording quantity changed shape")
        # Avoid unsigned subtraction and integer overflow in differences.
        return value.astype(np.result_type(value.dtype, float), copy=False)

    def should_record(self, state, context):
        step = context.step_number
        requested = step in self.steps or (
            self.policy.every is not None and step % self.policy.every == 0
        )
        if self.policy.condition is not None:
            result = np.asarray(self.policy.condition(state, context), dtype=bool)
            if result.ndim != 0:
                raise ValueError("Recording conditions must return one Boolean value")
            requested |= bool(result)
        if self.quantity is not None:
            value = self._value(state, context)
            requested |= bool(np.any(np.abs(value - self.reference) >= self.policy.change))
        return requested

    def recorded(self, state, context):
        if self.quantity is not None:
            self.reference = self._value(state, context).copy()


# ----------------------------------- Conditional composition
@dataclass(frozen=True)
class SimulationConditional:
    """Conditionally apply an effect."""

    condition: Callable
    effect: object


def when(condition: Callable, effect: object) -> SimulationConditional:
    return SimulationConditional(condition, effect)


# ----------------------------------- Stepper
class SimulationStepper(Protocol):
    """Object capable of advancing a simulation state by one step."""

    def step(
        self,
        state: SimulationState,
        context: SimulationContext,
    ) -> None:
        ...


# ----------------------------------- Runner
SimulationFinishReason = Literal["completed", "stopped", "cancelled"]


@dataclass(frozen=True)
class SimulationProgress:
    """Small checkpoint notification, safe to send to another process."""

    steps_completed: int
    total_steps: int
    finish_reason: Optional[SimulationFinishReason] = None

    @property
    def fraction(self) -> float:
        return self.steps_completed / self.total_steps if self.total_steps else 1.0


@dataclass
class SimulationOutcome:
    """Shared runner output, including why integration ended.

    Existing three-value unpacking remains supported. Read ``finish_reason``
    as an attribute to distinguish completion, a stopping condition and cancellation.
    """

    step_history: np.ndarray
    quantity_history: dict[str, np.ndarray]
    steps_completed: int
    finish_reason: SimulationFinishReason

    def __iter__(self) -> Iterator[object]:
        yield self.step_history
        yield self.quantity_history
        yield self.steps_completed


StateT = TypeVar("StateT", bound=SimulationState)


@dataclass
class SimulationResult(Generic[StateT]):
    """Common public result for a simulation family, compatible with save_run.

    The family supplies physical checkpoint times and its final runtime state.
    Histories contain only requested numerical quantities; they are not restart
    files. A family may subclass this to provide convenient named properties.
    """

    step_history: np.ndarray
    hist_time: np.ndarray
    quantity_history: dict[str, np.ndarray]
    final_state: StateT
    steps_completed: int
    finish_reason: SimulationFinishReason = "completed"
    metadata: dict = field(default_factory=dict)


def _validate_quantities(quantities: Sequence[SimulationQuantity]) -> None:
    """Shared quantity contract, also used before family-specific initialization."""
    if any(not isinstance(item, SimulationQuantity) for item in quantities):
        raise TypeError("quantities must contain SimulationQuantity objects")
    if any(not callable(item.function) for item in quantities):
        raise TypeError("quantity functions must be callable")
    names = [item.name for item in quantities]

    if any(not isinstance(name, str) or not name for name in names):
        raise ValueError("Quantity names must be non-empty strings")

    if len(names) != len(set(names)):
        raise ValueError("Quantity names must be unique")


@dataclass
class SimulationRunner:
    """Generic iterative simulation loop."""

    config: SimulationConfig
    stepper: SimulationStepper
    actions: Sequence[Callable] = ()
    stop_conditions: Sequence[Callable] = ()
    quantities: Sequence[SimulationQuantity] = ()
    recording: Optional[RecordingPolicy] = None

    @property
    def recording_policy(self) -> RecordingPolicy:
        """Effective recording selection, shared by execution and run metadata."""
        if self.recording is None:
            return RecordingPolicy(every=self.config.save_every)
        if not isinstance(self.recording, RecordingPolicy):
            raise TypeError("recording must be a RecordingPolicy")
        return self.recording

    def _apply_actions(
        self,
        state: SimulationState,
        context: SimulationContext,
    ) -> None:
        for action in self.actions:
            changed = action(state, context)

            if changed is not False:
                context.invalidate_quantities()

    def _stop_reason(
        self,
        state: SimulationState,
        context: SimulationContext,
    ) -> Optional[SimulationFinishReason]:
        if state.is_finished:
            return "completed"

        for condition in self.stop_conditions:
            result = np.asarray(
                condition(state, context),
                dtype=bool,
            )

            if result.ndim != 0:
                raise ValueError(
                    "stop conditions must return one Boolean value"
                )

            if bool(result):
                return "stopped"

        return None

    def _checkpoint_reason(
        self,
        state: SimulationState,
        context: SimulationContext,
        should_cancel: Optional[Callable[[], bool]],
    ) -> Optional[SimulationFinishReason]:
        if should_cancel is not None and should_cancel():
            return "cancelled"
        reason = self._stop_reason(state, context)
        if reason is not None:
            return reason
        if context.step_number >= self.config.num_steps:
            return "completed"
        return None

    def _record(
        self,
        state: SimulationState,
        context: SimulationContext,
        recorder: _HistoryRecorder,
        schedule: _RecordingSchedule,
    ) -> None:
        recorder.append(context.step_number, {
            item.name: item.value(state, context)
            for item in self.quantities if item.record
        })
        schedule.recorded(state, context)

    def run(
        self,
        state: SimulationState,
        *,
        on_progress: Optional[Callable[[SimulationProgress], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        progress_interval_s: float = 0.1,
        recording_directory: Optional[Union[str, Path]] = None,
        checkpoint_interval: int = 1,
    ) -> SimulationOutcome:
        """Run in the calling thread, mutating ``state`` in place.

        Cancellation is cooperative, checked between complete steps. Initial and
        final checkpoints are recorded, including for a cancelled run. Progress
        is throttled by wall time; initial and terminal notifications are always
        delivered. Callbacks must not mutate simulation state. Exceptions propagate.

        ``recording`` replaces config.save_every when supplied. Its criteria are
        checked after step actions, independently of stopping and cancellation.
        Known schedules are preallocated; event/change schedules grow as needed.
        Set recording_directory to a new run directory to use memory-mapped NPY
        buffers instead of RAM. checkpoints.json
        records the valid prefix; use save_run afterwards for a portable archive.
        Quantities must remain numerical with a constant shape. checkpoint_interval
        counts saved frames between disk commits, independently of the recording
        schedule. Completion and cooperative cancellation commit all pending frames.
        A process crash can lose up to checkpoint_interval - 1 uncommitted frames.
        """
        if not isinstance(self.config, SimulationConfig):
            raise TypeError("config must be a SimulationConfig")
        if not callable(getattr(self.stepper, "step", None)):
            raise TypeError("stepper must provide step(state, context)")
        for name, callbacks in (("actions", self.actions), ("stop_conditions", self.stop_conditions)):
            if any(not callable(callback) for callback in callbacks):
                raise TypeError(f"{name} must contain callables")
        for name, callback in (("on_progress", on_progress), ("should_cancel", should_cancel)):
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} must be callable")
        if not isinstance(state, SimulationState):
            raise TypeError("state must inherit from SimulationState")
        if not np.isfinite(progress_interval_s) or progress_interval_s < 0:
            raise ValueError("progress_interval_s must be finite and nonnegative")

        _validate_quantities(self.quantities)

        schedule = _RecordingSchedule(self.recording_policy, self.config, self.quantities)
        recorder = _HistoryRecorder(
            schedule.capacity, recording_directory, max_capacity=schedule.max_capacity,
            checkpoint_interval=checkpoint_interval,
        )

        steps_completed = 0
        last_saved_step = 0

        context = SimulationContext(
            config=self.config,
            step_number=0,
        )

        self._record(
            state,
            context,
            recorder,
            schedule,
        )

        reason = self._checkpoint_reason(state, context, should_cancel)
        last_progress_time = monotonic()
        if on_progress is not None and reason is None:
            on_progress(SimulationProgress(0, self.config.num_steps))
            if should_cancel is not None and should_cancel():
                reason = "cancelled"

        while reason is None:
            context = SimulationContext(self.config, steps_completed + 1)
            self.stepper.step(state, context)
            context.invalidate_quantities()
            steps_completed = context.step_number
            self._apply_actions(state, context)

            if schedule.should_record(state, context):
                self._record(state, context, recorder, schedule)
                last_saved_step = steps_completed

            reason = self._checkpoint_reason(state, context, should_cancel)
            now = monotonic()
            if (
                on_progress is not None
                and reason is None
                and now - last_progress_time >= progress_interval_s
            ):
                on_progress(SimulationProgress(steps_completed, self.config.num_steps))
                last_progress_time = now
                # Only a delivered callback needs a second cancellation check.
                if should_cancel is not None and should_cancel():
                    reason = "cancelled"

        if last_saved_step != steps_completed:
            self._record(
                state,
                context,
                recorder,
                schedule,
            )

        step_history, quantity_history = recorder.finish()
        outcome = SimulationOutcome(
            step_history=step_history,
            quantity_history=quantity_history,
            steps_completed=steps_completed,
            finish_reason=reason,
        )
        if on_progress is not None:
            on_progress(SimulationProgress(steps_completed, self.config.num_steps, reason))
        return outcome


__all__ = [
    "SimulationState",
    "SimulationConfig",
    "SimulationContext",
    "SimulationQuantity",
    "RecordingPolicy",
    "SimulationConditional",
    "SimulationStepper",
    "SimulationRunner",
    "SimulationFinishReason",
    "SimulationProgress",
    "SimulationOutcome",
    "SimulationResult",
    "when",
    "quantity",
]
