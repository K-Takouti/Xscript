from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

from xscript.physics.constants import MU_0
from xscript.tools.tools_math import (
    math_check_nonzero,
    math_check_positive,
)


################################################### ###################################################
#                                           Coil Calibration                                          #
################################################### ###################################################


@dataclass(frozen=True)
class CoilCalibration:
    """
    Experimental calibration of a coil along the z axis.

    g_per_a is the measured conversion factor between coil current
    and magnetic field at the calibration position.
    """

    g_per_a: float
    resistance_ohm: float

    def __post_init__(self):
        math_check_nonzero(
            g_per_a=self.g_per_a,
        )

        math_check_positive(
            resistance_ohm=self.resistance_ohm,
        )

    def field_z_g(self, current_a: float) -> float:
        """Return calibrated z-field in gauss."""
        return current_a * self.g_per_a

    def current_for_field_z_a(self, field_z_g: float) -> float:
        """Return current required for the requested z-field."""
        return field_z_g / self.g_per_a

    def required_voltage_v(self, current_a: float) -> float:
        """Return required steady-state voltage magnitude."""
        return abs(current_a) * self.resistance_ohm

    def check_voltage_v(
        self,
        current_a: float,
        available_voltage_v: float,
    ) -> float:
        """
        Check whether the available voltage is sufficient.

        Returns the required voltage if sufficient.
        """

        math_check_positive(
            available_voltage_v=available_voltage_v,
        )

        required_voltage_v = self.required_voltage_v(
            current_a=current_a,
        )

        if available_voltage_v < required_voltage_v:
            raise ValueError(
                f"Voltage too low: {available_voltage_v:.3f} V supplied, "
                f"but at least {required_voltage_v:.3f} V is required."
            )

        return required_voltage_v


################################################### ###################################################
#                                        Magnetic Field Source                                        #
################################################### ###################################################


class MagneticFieldSource(ABC):

    @abstractmethod
    def field_t(
        self,
        position_m: tuple[float, float, float],
    ) -> np.ndarray:
        """Return magnetic field vector [Bx, By, Bz] in tesla."""
        ...


################################################### ###################################################
#                                           Circular Coil                                              #
################################################### ###################################################


@dataclass(frozen=True)
class CircularCoil(MagneticFieldSource):
    """
    Ideal circular current loop centered on the z axis.

    The current may be positive or negative to represent opposite
    magnetic-field directions.
    """

    radius_m: float
    current_a: float
    turns: int = 1
    center_z_m: float = 0.0

    def __post_init__(self):
        if not isinstance(self.turns, int):
            raise TypeError(
                "turns must be an integer"
            )

        math_check_positive(
            radius_m=self.radius_m,
            turns=self.turns,
        )

    def field_per_current_axial_t_a(
        self,
        z_m: float,
    ) -> float:
        """Return Bz / I on the coil axis in T/A."""

        relative_z_m = z_m - self.center_z_m

        return (
            MU_0
            * self.turns
            * self.radius_m**2
            / (
                2.0
                * (
                    self.radius_m**2
                    + relative_z_m**2
                ) ** 1.5
            )
        )

    def field_axial_t(
        self,
        z_m: float,
    ) -> float:
        """Return Bz on the coil axis in tesla."""

        return (
            self.current_a
            * self.field_per_current_axial_t_a(
                z_m=z_m,
            )
        )

    def field_t(
        self,
        position_m: tuple[float, float, float],
    ) -> np.ndarray:
        """Return magnetic field vector on the coil axis."""

        x_m, y_m, z_m = position_m

        if (
            not np.isclose(x_m, 0.0)
            or not np.isclose(y_m, 0.0)
        ):
            raise ValueError(
                "This coil model currently supports only points on its axis"
            )

        return np.array(
            [
                0.0,
                0.0,
                self.field_axial_t(
                    z_m=z_m,
                ),
            ]
        )


################################################### ###################################################
#                                           Coil Assembly                                              #
################################################### ###################################################


@dataclass(frozen=True)
class CoilAssembly(MagneticFieldSource):
    """Collection of circular coils whose magnetic fields are summed."""

    coils: tuple[CircularCoil, ...]

    def __post_init__(self):
        if not all(
            isinstance(coil, CircularCoil)
            for coil in self.coils
        ):
            raise TypeError(
                "coils must contain only CircularCoil instances"
            )

    def field_t(
        self,
        position_m: tuple[float, float, float],
    ) -> np.ndarray:
        """Return the total magnetic field in tesla."""

        total_field_t = np.zeros(3)

        for coil in self.coils:
            total_field_t += coil.field_t(
                position_m=position_m,
            )

        return total_field_t


__all__ = [
    "CoilCalibration",
    "MagneticFieldSource",
    "CircularCoil",
    "CoilAssembly",
]   