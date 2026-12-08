"""Blueprint for authors adding a simulation family; no registry changes needed.

Run with: python examples/extensions/decay.py
For ordinary simulation usage, start with examples/simulations instead.
This example groups the pieces in one file so their boundaries are visible.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, isfinite
from pathlib import Path
from typing import Callable, Optional, Sequence, Union

from xscript.physics import ModelAdapter, PhysicalExperiment, PhysicalModel
from xscript.runtime.simulations import (
    RecordingPolicy, RunProvenance, SimulationConfig, SimulationContext,
    SimulationProgress, SimulationResult, SimulationRunner, SimulationState,
    make_run_metadata, quantity,
)


# Physics: dN/dt = -rate_s * N, with independent loss channels adding rates.
@dataclass(frozen=True)
class DecayModel(PhysicalModel):
    rate_s: float

    def __post_init__(self):
        if not isfinite(self.rate_s) or self.rate_s < 0:
            raise ValueError("rate_s must be finite and nonnegative")


@dataclass(frozen=True)
class LossExperiment(PhysicalExperiment[DecayModel]):
    background: DecayModel
    induced: DecayModel

    def build_model(self) -> DecayModel:
        return DecayModel(rate_s=self.background.rate_s + self.induced.rate_s)


# Simulation inputs: numerical choices, translated dynamics, and preparation.
@dataclass(frozen=True)
class DecayConfig(SimulationConfig):
    dt_s: float = 0.01

    def __post_init__(self):
        super().__post_init__()
        if not isfinite(self.dt_s) or self.dt_s <= 0:
            raise ValueError("dt_s must be finite and positive")


@dataclass(frozen=True)
class DecayDynamics:
    rate_s: float


class DecayAdapter(ModelAdapter[DecayModel, DecayDynamics]):
    def adapt(self, model: DecayModel) -> DecayDynamics:
        return DecayDynamics(rate_s=model.rate_s)


decay_adapter = DecayAdapter()


@dataclass(frozen=True)
class DecayInitialState:
    amount: float

    def __post_init__(self):
        if not isfinite(self.amount) or self.amount < 0:
            raise ValueError("amount must be finite and nonnegative")


# Runtime: fresh mutable state for each run, advanced by one checkpoint.
@dataclass
class DecayState(SimulationState):
    amount: float


@dataclass
class DecayStepper:
    model: DecayDynamics
    dt_s: float

    def step(self, state: DecayState, context: SimulationContext) -> None:
        # Exact evolution for this equation; other families use their integrator.
        state.amount *= exp(-self.model.rate_s * self.dt_s)


def decay_run_sim(
    config: DecayConfig,
    model: DecayDynamics,
    *,
    initial_state: DecayInitialState,
    recording: Optional[RecordingPolicy] = None,
    stop_conditions: Sequence[Callable[[DecayState, SimulationContext], bool]] = (),
    on_progress: Optional[Callable[[SimulationProgress], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    progress_interval_s: float = 0.1,
    recording_directory: Optional[Union[str, Path]] = None,
    checkpoint_interval: int = 1,
    provenance: Optional[RunProvenance] = None,
) -> SimulationResult[DecayState]:
    """Prepare, advance, and return a scientific result in the calling thread."""
    if not isinstance(config, DecayConfig) or not isinstance(model, DecayDynamics):
        raise TypeError("Supply DecayConfig and an adapted DecayDynamics model")
    if not isinstance(initial_state, DecayInitialState):
        raise TypeError("initial_state must be a DecayInitialState")
    # Validate direct numerical inputs too; users may bypass the physical adapter.
    if not isfinite(model.rate_s) or model.rate_s < 0:
        raise ValueError("rate_s must be finite and nonnegative")
    state = DecayState(amount=initial_state.amount)
    policy = recording if recording is not None else RecordingPolicy(every=config.save_every)
    metadata = make_run_metadata(
        config,
        backend={"name": "exact_exponential", "time_unit": "s"},
        preparation={"amount": initial_state.amount},
        provenance=provenance if provenance is not None else RunProvenance(
            model="DecayModel", details={"model_inputs": model},
            recipe="examples/extensions/decay.py:decay_run_sim",
        ),
        callbacks={"stop_conditions": stop_conditions}, recording=policy,
        storage={"mode": "disk" if recording_directory is not None else "ram",
                 "checkpoint_interval": checkpoint_interval},
    )
    runner = SimulationRunner(
        config, DecayStepper(model, config.dt_s), stop_conditions=stop_conditions,
        quantities=[quantity("amount", lambda state, context: state.amount)],
        recording=policy,
    )
    outcome = runner.run(
        state, on_progress=on_progress, should_cancel=should_cancel,
        progress_interval_s=progress_interval_s, recording_directory=recording_directory,
        checkpoint_interval=checkpoint_interval,
    )
    return SimulationResult(
        step_history=outcome.step_history,
        hist_time=outcome.step_history * config.dt_s,
        quantity_history=outcome.quantity_history, final_state=state,
        steps_completed=outcome.steps_completed, finish_reason=outcome.finish_reason,
        metadata=metadata,
    )


def main() -> None:
    experiment = LossExperiment(background=DecayModel(0.2), induced=DecayModel(0.3))
    model = experiment.build_model().adapt(decay_adapter)
    config = DecayConfig(num_steps=100, dt_s=0.01, save_every=10)
    initial = DecayInitialState(amount=100.0)
    result = decay_run_sim(config, model, initial_state=initial)
    print(f"Amount after {result.hist_time[-1]:g} s: {result.final_state.amount:.3f}")


if __name__ == "__main__":
    main()
