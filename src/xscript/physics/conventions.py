"""Explicit frequency-detuning conventions shared by physical compositions."""

from enum import Enum
from math import isfinite, pi
from numbers import Real
from typing import Union


class DetuningConvention(str, Enum):
    ATOM_MINUS_LASER = "atom_minus_laser"
    LASER_MINUS_ATOM = "laser_minus_atom"


def detuning_hz(
    transition_frequency_hz: float,
    laser_frequency_hz: float,
    *,
    convention: Union[DetuningConvention, str] = DetuningConvention.ATOM_MINUS_LASER,
) -> float:
    """Return signed detuning in Hz; the default matches TwoLevelSystem.

    The historical MOT convention is LASER_MINUS_ATOM. Select it explicitly
    when connecting a calculation using that convention to another component.
    """
    convention = DetuningConvention(convention)
    for name, value in (("transition_frequency_hz", transition_frequency_hz),
                        ("laser_frequency_hz", laser_frequency_hz)):
        if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value):
            raise ValueError(f"{name} must be a finite real scalar")
    difference = float(transition_frequency_hz - laser_frequency_hz)
    if not isfinite(difference):
        raise ValueError("Detuning exceeds the finite frequency range")
    return difference if convention is DetuningConvention.ATOM_MINUS_LASER else -difference


def detuning_rad_s(
    transition_frequency_hz: float,
    laser_frequency_hz: float,
    *,
    convention: Union[DetuningConvention, str] = DetuningConvention.ATOM_MINUS_LASER,
) -> float:
    """Return signed angular detuning in rad/s from two frequencies in Hz."""
    value = 2 * pi * detuning_hz(
        transition_frequency_hz, laser_frequency_hz, convention=convention,
    )
    if not isfinite(value):
        raise ValueError("Detuning exceeds the finite angular-frequency range")
    return value


__all__ = ["DetuningConvention", "detuning_hz", "detuning_rad_s"]
