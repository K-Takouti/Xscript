"""Rb87 data from Steck, Rubidium 87 D Line Data, revision 2.3.4 (2025).

Tables 2–4: https://steck.us/alkalidata/rubidium87numbers.pdf
Wavelengths are vacuum values; linewidth_hz is Gamma/(2*pi).
"""

from dataclasses import dataclass

from xscript.physics.atoms.models import AtomAlkali, AtomicLevel, AtomicLine, AtomicTransition
from xscript.physics.atoms.backends.registry import BackendName


@dataclass(frozen=True)
class RB87(AtomAlkali):
    default_backend = BackendName.ARC

    name = "Rubidium 87"
    mass_kg = 1.44316089500e-25
    mass_u = 86.909180520
    I = 3 / 2

    level_5S1_2 = AtomicLevel(5, 0, 0.5, I=I)
    level_5P1_2 = AtomicLevel(5, 1, 0.5, I=I)
    level_5P3_2 = AtomicLevel(5, 1, 1.5, I=I)

    D2 = AtomicLine(
        transition=AtomicTransition(initial=level_5S1_2, final=level_5P3_2),
        wavelength_nm=780.241209686,
        linewidth_hz=6.0666e6,
    )
    D1 = AtomicLine(
        transition=AtomicTransition(initial=level_5S1_2, final=level_5P1_2),
        wavelength_nm=794.978851156,
        linewidth_hz=5.7500e6,
    )
