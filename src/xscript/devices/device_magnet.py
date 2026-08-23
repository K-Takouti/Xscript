from abc import ABC, abstractmethod
import numpy as np
from dataclasses import dataclass


from xscript.constants import MU_0
from xscript.tools.tools_math import math_check_positive


''' TODO GPT based, to check and improve for real use '''


################################################### ###################################################
#                                        MagneticFieldSource                                             #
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
#                                                Coils                                                #
################################################### ###################################################



@dataclass(frozen=True)
class CircularCoil(MagneticFieldSource):

    radius_m    : float
    current_a   : float
    turns       : int       = 1
    center_z_m  : float     = 0.0

    def __post_init__(self):
        if not isinstance(self.turns, int):
            raise TypeError("turns must be an integer")

        math_check_positive(
            radius_m    = self.radius_m,
            turns       = self.turns,
        )


    def field_axial_t(self, z_m: float) -> float:
        """Return Bz on the coil axis."""

        relative_z_m = z_m - self.center_z_m

        return (
            MU_0
            * self.turns
            * self.current_a
            * self.radius_m**2
            / (
                2.0
                * (self.radius_m**2 + relative_z_m**2) ** 1.5
            )
        )

    def field_t(
        self,
        position_m: tuple[float, float, float],
    ) -> np.ndarray:

        x_m, y_m, z_m = position_m

        if not np.isclose(x_m, 0.0) or not np.isclose(y_m, 0.0):
            raise ValueError(
                "This coil model currently supports only points on its axis"
            )

        return np.array([
            0.0,
            0.0,
            self.field_axial_t(z_m),
        ])
    


################################################### ###################################################
#                                             Coils Assembly                                          #
################################################### ###################################################

@dataclass(frozen=True)
class CoilAssembly(MagneticFieldSource):

    coils: tuple[CircularCoil, ...]

    def field_t(
        self,
        position_m: tuple[float, float, float],
    ) -> np.ndarray:

        total_field_t = np.zeros(3)

        for coil in self.coils:
            total_field_t += coil.field_t(position_m)

        return total_field_t