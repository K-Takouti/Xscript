from dataclasses import dataclass

from xscript.atoms.models import AtomAlkali, AtomicLine, AtomicLevel, AtomicTransition
from xscript.backends.registry import BackendName



# ------------ TODO PLaceHolder for NOW


@dataclass(frozen=True)
class RB87(AtomAlkali):

    # --- Backend 
    default_backend = BackendName.ARC

    # --- Nature 
    name                    = "Rubidium 87" 
    mass_kg                 = 0
    mass_u                  = 0.0         
    I = 0

    # --- Some Imporant Levels 

    level_5S1_2         = AtomicLevel(5, 0, 0.5)          # 5S1/2
    level_5P1_2         = AtomicLevel(5, 1, 0.5)          # 5P1/2
    level_5P3_2         = AtomicLevel(5, 1, 1.5)          # 5P3/2

    # -----------------------------
    # D2 Line 
    # -----------------------------
    D2 = AtomicLine(
        transition           = AtomicTransition ( initial= level_5S1_2 , final=level_5P3_2),
        wavelength_nm        = 0,
        linewidth_hz         = 0,
    )


    # -----------------------------
    # Table 4  - D1 Line 
    # -----------------------------
    D1 = AtomicLine(
        transition           = AtomicTransition ( initial= level_5S1_2 , final=level_5P1_2),
        wavelength_nm        = 0,
        linewidth_hz         = 0,
    )  


