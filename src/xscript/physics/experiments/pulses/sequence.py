"""Simulate a physical pulse sequence through the existing two-level adapter."""

from __future__ import annotations

from dataclasses import replace
from math import isfinite
from numbers import Integral, Real
from typing import TYPE_CHECKING, Optional, Union

if TYPE_CHECKING:
    from qutip import Qobj

    from xscript.physics.models import TwoLevelSystem
    from xscript.runtime.simulations import QutipConfig, QutipInitialState, QutipResult


def run_pulse_experiment(
    system: TwoLevelSystem, config: Optional[QutipConfig] = None, *,
    initial_state: Union[QutipInitialState, Qobj, str] = "ground",
    num_steps: Optional[int] = None, save_every: Optional[int] = None, steps_per_pulse: int = 20,
    provenance=None, on_progress=None, should_cancel=None, **run_options,
) -> QutipResult:
    """Run the drive, bounding integration steps independently of observation times.

    ``steps_per_pulse`` limits the solver's maximum step to the shortest pulse
    duration divided by this value. This numerical policy belongs to the run,
    not to the physical envelope.

    Supply config to choose the observation window and solver options explicitly.
    Otherwise num_steps (default 1000) and save_every (default 1) build a config
    covering the whole sequence. Do not mix config with these shortcut arguments.
    A copy of the config caps max_step while preserving a user's tighter bound.
    An explicitly supplied native solver remains authoritative, as in qutip_run_sim.
    """
    from xscript.runtime.simulations import QutipConfig, RunProvenance
    from ..runs import run_two_level_experiment

    from .envelopes import PulseSequence

    if (isinstance(steps_per_pulse, bool) or not isinstance(steps_per_pulse, Integral)
            or steps_per_pulse < 1):
        raise ValueError("steps_per_pulse must be a positive integer for a pulse experiment")
    drive = system.rabi_rad_s
    if not isinstance(drive, PulseSequence):
        raise TypeError("A pulse experiment requires a physical PulseSequence drive")
    if config is None:
        num_steps = 1000 if num_steps is None else num_steps
        save_every = 1 if save_every is None else save_every
        if isinstance(num_steps, bool) or not isinstance(num_steps, Integral) or num_steps < 1:
            raise ValueError("num_steps must be a positive integer for a pulse experiment")
        config = QutipConfig(
            num_steps=num_steps, dt_s=drive.duration_s / num_steps, save_every=save_every,
            solver_options={"atol": 1e-10, "rtol": 1e-9},
        )
    elif not isinstance(config, QutipConfig):
        raise TypeError("config must be a QutipConfig")
    elif num_steps is not None or save_every is not None:
        raise ValueError("Use config or num_steps/save_every, not both")
    bound = min(p.duration_s for p in drive.pulses) / steps_per_pulse
    requested = config.solver_options.get("max_step", 0)
    if isinstance(requested, bool) or not isinstance(requested, Real) or not isfinite(requested):
        raise ValueError("max_step must be a finite nonnegative scalar")
    if requested < 0:
        raise ValueError("max_step must be a finite nonnegative scalar")
    effective = replace(config, solver_options={
        **config.solver_options, "max_step": min(bound, requested) if requested else bound,
    })
    if provenance is None:
        provenance = RunProvenance(
            model="TwoLevelSystem with physical pulses",
            recipe="xscript.physics.experiments.pulses.sequence:run_pulse_experiment",
            details={"model_inputs": system},
            notes="Physical single-channel pulse sequence; motion and other levels are omitted.",
        )
    return run_two_level_experiment(
        system, effective, initial_state=initial_state,
        on_progress=on_progress, should_cancel=should_cancel, provenance=provenance,
        **run_options,
    )
