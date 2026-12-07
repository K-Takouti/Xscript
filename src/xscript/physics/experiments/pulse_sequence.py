"""Simulate a physical pulse sequence through the existing two-level adapter."""

from __future__ import annotations

from numbers import Integral
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from xscript.physics.models import TwoLevelSystem


def run_pulse_experiment(
    system: TwoLevelSystem, *,
    num_steps: int = 1000, save_every: int = 1,
    on_progress=None, should_cancel=None,
):
    from xscript.physics.models import two_level_qutip
    from xscript.physics.pulses import PulseSequence
    from xscript.simulations import QutipConfig, RunProvenance, qutip_run_sim

    if isinstance(num_steps, bool) or not isinstance(num_steps, Integral) or num_steps < 1:
        raise ValueError("num_steps must be a positive integer for a pulse experiment")
    drive = system.rabi_rad_s
    if not isinstance(drive, PulseSequence):
        raise TypeError("A pulse experiment requires a physical PulseSequence drive")
    model = system.adapt(two_level_qutip)
    return qutip_run_sim(
        QutipConfig(
            num_steps=num_steps, dt_s=drive.duration_s / num_steps, save_every=save_every,
            solver_options={"atol": 1e-10, "rtol": 1e-9, "max_step": drive.max_step_s},
        ),
        model, initial_state=model.states["ground"], record=["population_g", "population_e"],
        on_progress=on_progress, should_cancel=should_cancel,
        provenance=RunProvenance(
            model="TwoLevelSystem with physical pulses",
            recipe="xscript.physics.experiments.pulse_sequence:run_pulse_experiment",
            details={"model_inputs": system},
            notes="Physical single-channel pulse sequence; motion and other levels are omitted.",
        ),
    )
