from typing import Final
from scipy.constants import (
    c as _c,
    hbar as _hbar,
    h as _h,
    pi as _pi,
    epsilon_0 as _epsilon_0 , 
    mu_0 as _mu_0,
    elementary_charge as _elementary_charge,
    physical_constants as _physical_constants,
)



################################################### ###################################################
#                                        Constants Physics                                            #
################################################### ###################################################
C: Final[float] = _c
"""Speed of light in vacuum: exactly 299 792 458 m s⁻¹."""

HBAR: Final[float] = _hbar
"""Reduced Planck constant: 1.054571817e-34 J s."""

H: Final[float] = _h
"""Planck constant: exactly 6.62607015e-34 J s."""

K_B: Final[float] = _physical_constants["Boltzmann constant"][0]
"""Boltzmann constant: 1.380649e-23 J K⁻¹."""

EPSILON_0: Final[float] = _epsilon_0
"""The electric constant (vacuum permittivity): 8.8541878188e-12 F m⁻¹."""

MU_0: Final[float] = _mu_0
"""The magnetic constant (Vacuum permeability) 1.25663706127e-06  N A^-2"""

ELEMENTARY_CHARGE: Final[float] = _elementary_charge
"""Elementary charge: exactly 1.602176634e-19 C."""

EA0: Final[float] = _physical_constants["atomic unit of electric dipole moment"][0]
"""Atomic unit of electric dipole moment: approximately 8.478e-30 C m."""

BOHR_RADIUS: Final[float] = _physical_constants["Bohr radius"][0]
"""Bohr radius: approximately 5.292e-11 m."""

################################################### ###################################################
#                                         Constants MATH                                              # 
################################################### ###################################################
PI: Final[float] = _pi
"""You know, the 3.1415... number (scipy)"""

TWO_PI : Final[float] = 2 * _pi
""" 2 * PI """



################################################### ###################################################
#                                                 TEST                                                # 
################################################### ###################################################
if __name__ == "__main__":
    print(MU_0)
