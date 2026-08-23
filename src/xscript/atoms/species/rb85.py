from dataclasses import dataclass

from xscript.atoms.models import AtomAlkali, AtomicLine
from xscript.backends.registry import BackendName


# ---
@dataclass(frozen=True , slots=True)
class RB85(AtomAlkali):

    # --- Backend 
    default_backend = BackendName.ARC

    # --- Nature 
    name                    = "Rubidium 85" 
    mass_kg                 = 1.40999344065e-25     # kg  
    mass_u                  = 84.911789732          # u
    I = 5 / 2


    # -----------------------------
    # Table 2
    # -----------------------------
    energy_ionization_eV     = 4.177126695           # eV
    energy_ionization_cm_inv = 33690.79890           # cm^-1


    # -----------------------------
    # Table 3  - D2 Line 
    # -----------------------------
    D2 = AtomicLine(
        wavelength_m         = 780.241368271e-9,
        linewidth_hz         = 6.0666e6,
    )


    # -----------------------------
    # Table 4  - D1 Line 
    # -----------------------------
    D1 = AtomicLine(
        wavelength_m         = 794.979014933e-9,
        linewidth_hz         = 5.7500e6,
    )  


