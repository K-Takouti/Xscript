"""Physical experiment compositions and explicit simulation recipes."""

import sys as _sys

from .pulses import run_pulse_experiment
from .pulses import sequence as pulse_sequence

# Keep old imports working without leaving concrete implementations at this level.
_sys.modules[f"{__name__}.pulse_sequence"] = pulse_sequence


def __getattr__(name):
    # Importing drive envelopes must not load other models or optional backends.
    if name in {"LaserDrivenAtom", "default_laser_experiment", "run_laser_experiment"}:
        from . import laser_driven_atom
        value = getattr(laser_driven_atom, name)
        globals()[name] = value
        return value
    if name in {"run_two_level_experiment", "run_harmonic_experiment"}:
        from . import runs
        value = getattr(runs, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "LaserDrivenAtom", "default_laser_experiment", "run_laser_experiment",
    "run_pulse_experiment",
    "run_two_level_experiment", "run_harmonic_experiment",
]
