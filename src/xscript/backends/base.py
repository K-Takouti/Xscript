from __future__ import annotations
from typing import Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from xscript.atoms.models import AtomicLevel, AtomicTransition, MatrixElement, MatrixElementKind


class AtomBackend(Protocol):
    pass 


class AtomAlkaliBackend(AtomBackend, Protocol):
    """Defines the contract that an alkali-atom backend must satisfy."""

    # --- Lifetime
    def lifetime_s( self, level: AtomicLevel, *,
        temperature_k: float = 0.0,
        include_levels_up_to: int = 0,
    ) -> float: ...

    # --- Energy
    def energy_ev(self, level: AtomicLevel) -> float: ...

    def energy_transition_ev(self, transition: AtomicTransition) -> float: ...


    # --- Hyperfine structure
    def hfs_coefficients_hz( self, level: AtomicLevel) -> tuple[float, float]: ...

    def hyperfine_shift_hz(self, level: AtomicLevel) -> float: ...


    # --- Saturation intensity
    def saturation_intensity_w_m2( self, transition: AtomicTransition ) -> float: ...

    # ------------------------------------------------- Dipole
    def dipole(self,initial: AtomicLevel, final: AtomicLevel, q: int)-> float: ...

    def dipole_hyperfine(self,initial: AtomicLevel, final: AtomicLevel, q: int)-> float: ...

    def dipole_for_transition(self,transition: AtomicTransition)-> float: ...

    def dipole_matrix_element(self,transition: AtomicTransition) -> MatrixElement: ...

    # ------------------------------------------------- Reduced Matrix Element
    def reduced_matrix_element_fj_factor(self, initial: AtomicLevel, final: AtomicLevel) -> float: ...

    def reduced_matrix_element_j_Cm(self, initial: AtomicLevel, final: AtomicLevel) -> float: ...

    def j_half_hyperfine_splitting_rad_s(self,AtomicLevel: AtomicLevel) -> float: ...

    def hyperfine_rabi_leg_rad_s( self,  electric_field_v_m: float, reduced_j_Cm: float,
                                    initial: AtomicLevel, final: AtomicLevel, q: int ) -> float: ...


