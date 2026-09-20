from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol, Sequence

import numpy as np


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
        if self.num_steps < 0:
            raise ValueError("num_steps must be non-negative")

        if self.save_every <= 0:
            raise ValueError("save_every must be positive")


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
@dataclass
class SimulationRunner:
    """Generic iterative simulation loop."""

    config: SimulationConfig
    stepper: SimulationStepper
    actions: Sequence[Callable] = ()
    stop_conditions: Sequence[Callable] = ()
    quantities: Sequence[SimulationQuantity] = ()

    def _validate_quantities(self) -> None:
        names = [item.name for item in self.quantities]

        if len(names) != len(set(names)):
            raise ValueError("Quantity names must be unique")

    def _apply_actions(
        self,
        state: SimulationState,
        context: SimulationContext,
    ) -> None:
        for action in self.actions:
            changed = action(state, context)

            if changed is not False:
                context.invalidate_quantities()

    def _should_stop(
        self,
        state: SimulationState,
        context: SimulationContext,
    ) -> bool:
        if state.is_finished:
            return True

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
                return True

        return False

    def _record(
        self,
        state: SimulationState,
        context: SimulationContext,
        step_history: list[int],
        quantity_history: dict[str, list[np.ndarray]],
    ) -> None:
        step_history.append(context.step_number)

        for item in self.quantities:
            if not item.record:
                continue

            value = item.value(state, context)
            quantity_history[item.name].append(
                np.array(value, copy=True)
            )

    def run(
        self,
        state: SimulationState,
    ) -> tuple[np.ndarray, dict[str, np.ndarray], int]:
        """Run the simulation, mutating ``state`` in place."""
        if not isinstance(state, SimulationState):
            raise TypeError("state must inherit from SimulationState")

        self._validate_quantities()

        step_history: list[int] = []
        quantity_history: dict[str, list[np.ndarray]] = {
            item.name: []
            for item in self.quantities
            if item.record
        }

        steps_completed = 0
        last_saved_step = 0

        context = SimulationContext(
            config=self.config,
            step_number=0,
        )

        self._record(
            state,
            context,
            step_history,
            quantity_history,
        )

        if not self._should_stop(state, context):
            for step_number in range(1, self.config.num_steps + 1):
                context = SimulationContext(
                    config=self.config,
                    step_number=step_number,
                )

                self.stepper.step(state, context)
                context.invalidate_quantities()

                steps_completed = step_number

                self._apply_actions(state, context)

                if step_number % self.config.save_every == 0:
                    self._record(
                        state,
                        context,
                        step_history,
                        quantity_history,
                    )
                    last_saved_step = step_number

                if self._should_stop(state, context):
                    break

        if last_saved_step != steps_completed:
            context = SimulationContext(
                config=self.config,
                step_number=steps_completed,
            )
            self._record(
                state,
                context,
                step_history,
                quantity_history,
            )

        return (
            np.asarray(step_history, dtype=int),
            {
                name: np.asarray(history)
                for name, history in quantity_history.items()
            },
            steps_completed,
        )


__all__ = [
    "SimulationState",
    "SimulationConfig",
    "SimulationContext",
    "SimulationQuantity",
    "SimulationConditional",
    "SimulationStepper",
    "SimulationRunner",
    "when",
    "quantity",
]
