"""Simulate a physical pulse sequence through the existing two-level adapter."""

from __future__ import annotations

from numbers import Integral
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from xscript.physics.models import TwoLevelSystem


def run_pulse_experiment(
    system: TwoLevelSystem, *,
    num_steps: int = 1000, save_every: int = 1, steps_per_pulse: int = 20,
    on_progress=None, should_cancel=None, **run_options,
):
    """Run the drive, bounding integration steps independently of observation times.

    ``steps_per_pulse`` limits the solver's maximum step to the shortest pulse
    duration divided by this value. This numerical policy belongs to the run,
    not to the physical envelope.
    """
    from xscript.runtime.simulations import QutipConfig, RunProvenance
    from ..runs import run_two_level_experiment

    from .envelopes import PulseSequence

    for name, value in (("num_steps", num_steps), ("steps_per_pulse", steps_per_pulse)):
        if isinstance(value, bool) or not isinstance(value, Integral) or value < 1:
            raise ValueError(f"{name} must be a positive integer for a pulse experiment")
    drive = system.rabi_rad_s
    if not isinstance(drive, PulseSequence):
        raise TypeError("A pulse experiment requires a physical PulseSequence drive")
    return run_two_level_experiment(
        system,
        QutipConfig(
            num_steps=num_steps, dt_s=drive.duration_s / num_steps, save_every=save_every,
            solver_options={
                "atol": 1e-10, "rtol": 1e-9,
                "max_step": min(p.duration_s for p in drive.pulses) / steps_per_pulse,
            },
        ),
        on_progress=on_progress, should_cancel=should_cancel,
        provenance=RunProvenance(
            model="TwoLevelSystem with physical pulses",
            recipe="xscript.physics.experiments.pulses.sequence:run_pulse_experiment",
            details={"model_inputs": system},
            notes="Physical single-channel pulse sequence; motion and other levels are omitted.",
        ),
        **run_options,
    )
