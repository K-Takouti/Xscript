"""Simple optical models with explicit physical inputs and outputs."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, sqrt

from xscript.physics.base_model import PhysicalModel


@dataclass(frozen=True)
class OpticalAttenuation(PhysicalModel):
    """Uniform scalar attenuation with no change to phase or polarization.

    ``power_transmission`` is the transmitted power fraction, between zero and
    one. This model omits diffraction, reflections and spatial dependence.
    It accepts a field from any source; it does not own or modify a laser device.
    """

    power_transmission: float

    def __post_init__(self) -> None:
        if not isfinite(self.power_transmission) or not 0 <= self.power_transmission <= 1:
            raise ValueError("power_transmission must be finite and between zero and one")

    def transmit_field(self, electric_field_v_m: complex) -> complex:
        """Return the transmitted field amplitude in V/m, preserving its phase."""
        return sqrt(self.power_transmission) * electric_field_v_m


__all__ = ["OpticalAttenuation"]
