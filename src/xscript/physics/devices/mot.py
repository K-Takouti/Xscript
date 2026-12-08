from dataclasses import dataclass

import numpy as np

from xscript.physics.constants import PI
from xscript.physics.atoms.models import AtomAlkali, AtomicLine
from xscript.physics.devices.laser import DeviceLaser
from xscript.physics.devices.magnet import MagneticFieldSource
from xscript.tools.tools_math import math_check_positive
from xscript.physics.conventions import DetuningConvention, detuning_hz


# TODO Check Me 

################################################### ###################################################
#                                                MOT                                                  #
################################################### ###################################################


@dataclass(frozen=True)
class DeviceMOT:
    """
    Magneto-optical trap configuration.

    This first implementation contains the experimental components and
    provides magnetic-field and laser-detuning calculations.

    A full MOT scattering-force model can be added later.
    """

    atom: AtomAlkali

    cooling_line: AtomicLine

    magnetic_field_source: MagneticFieldSource

    cooling_lasers: tuple[DeviceLaser, ...]

    repump_lasers: tuple[DeviceLaser, ...] = ()


    def __post_init__(self):

        if not isinstance(self.atom, AtomAlkali):
            raise TypeError(
                "atom must be an AtomAlkali instance"
            )

        if not isinstance(self.cooling_line, AtomicLine):
            raise TypeError(
                "cooling_line must be an AtomicLine"
            )

        if not isinstance(
            self.magnetic_field_source,
            MagneticFieldSource,
        ):
            raise TypeError(
                "magnetic_field_source must implement MagneticFieldSource"
            )

        if len(self.cooling_lasers) == 0:
            raise ValueError(
                "At least one cooling laser must be supplied"
            )

        if not all(
            isinstance(laser, DeviceLaser)
            for laser in self.cooling_lasers
        ):
            raise TypeError(
                "cooling_lasers must contain only DeviceLaser instances"
            )

        if not all(
            isinstance(laser, DeviceLaser)
            for laser in self.repump_lasers
        ):
            raise TypeError(
                "repump_lasers must contain only DeviceLaser instances"
            )


    # ------------------------------------------------------ Magnetic field

    def magnetic_field_t(
        self,
        position_m: tuple[float, float, float],
    ) -> np.ndarray:
        """Return the MOT magnetic field vector in tesla."""

        return self.magnetic_field_source.field_t(
            position_m=position_m,
        )


    def magnetic_field_magnitude_t(
        self,
        position_m: tuple[float, float, float],
    ) -> float:
        """Return |B| in tesla."""

        return float(
            np.linalg.norm(
                self.magnetic_field_t(
                    position_m=position_m,
                )
            )
        )


    def magnetic_field_gradient_z_t_m(
        self,
        position_m: tuple[float, float, float],
        step_m: float = 1e-6,
    ) -> np.ndarray:
        """
        Return dB/dz in T/m using a central finite difference.

        The returned vector is:
            [dBx/dz, dBy/dz, dBz/dz]
        """

        math_check_positive(
            step_m=step_m,
        )

        x_m, y_m, z_m = position_m

        field_plus_t = self.magnetic_field_t(
            position_m=(
                x_m,
                y_m,
                z_m + step_m,
            )
        )

        field_minus_t = self.magnetic_field_t(
            position_m=(
                x_m,
                y_m,
                z_m - step_m,
            )
        )

        return (
            field_plus_t
            - field_minus_t
        ) / (2.0 * step_m)


    # ------------------------------------------------------ Cooling transition

    @property
    def cooling_transition_frequency_hz(self) -> float:
        """Return the cooling transition frequency in Hz."""

        return self.cooling_line.frequency_hz


    # ------------------------------------------------------ Cooling laser detuning

    def cooling_detuning_hz(
        self,
        laser: DeviceLaser,
        *,
        convention=DetuningConvention.LASER_MINUS_ATOM,
    ) -> float:
        """
        Return laser detuning from the cooling transition in Hz.

        delta = f_laser - f_transition

        Red detuning therefore gives delta < 0 by default, preserving the
        historical MOT API. Pass convention=DetuningConvention.ATOM_MINUS_LASER
        when supplying this value to TwoLevelSystem (then convert Hz to rad/s).
        """

        if laser not in self.cooling_lasers:
            raise ValueError(
                "laser is not part of this MOT cooling configuration"
            )

        return detuning_hz(
            self.cooling_transition_frequency_hz, laser.frequency_hz,
            convention=convention,
        )


    def cooling_detuning_rad_s(
        self,
        laser: DeviceLaser,
        *,
        convention=DetuningConvention.LASER_MINUS_ATOM,
    ) -> float:
        """Return angular detuning; select ATOM_MINUS_LASER for TwoLevelSystem."""

        return (
            2.0
            * PI
            * self.cooling_detuning_hz(
                laser=laser,
                convention=convention,
            )
        )


    @property
    def cooling_detunings_hz(self) -> tuple[float, ...]:
        """Return detuning of every cooling laser in Hz."""

        return tuple(
            self.cooling_detuning_hz(
                laser=laser,
            )
            for laser in self.cooling_lasers
        )


    @property
    def cooling_detunings_rad_s(self) -> tuple[float, ...]:
        """Return detuning of every cooling laser in rad/s."""

        return tuple(
            self.cooling_detuning_rad_s(
                laser=laser,
            )
            for laser in self.cooling_lasers
        )


__all__ = [
    "DeviceMOT",
]
