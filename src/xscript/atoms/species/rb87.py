from dataclasses import dataclass

from xscript.atoms.models import AtomAlkali, AtomicLine
from xscript.backends.registry import BackendName



# ------------ TODO PLaceHolder for NOW


@dataclass(frozen=True , slots=True)
class RB87(AtomAlkali):

    # --- Backend 
    default_backend = BackendName.ARC

    # --- Nature 
    name                    = "Rubidium 87" 
    mass_kg                 = 0
    mass_u                  = 0.0         
    I = 0


    # -----------------------------
    # D2 Line 
    # -----------------------------
    D2 = AtomicLine(
        wavelength_m         = 0,
        linewidth_hz         = 0,
    )


    # -----------------------------
    # Table 4  - D1 Line 
    # -----------------------------
    D1 = AtomicLine(
        wavelength_m         = 0,
        linewidth_hz         = 0,
    )  


