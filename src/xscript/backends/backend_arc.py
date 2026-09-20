
from xscript.constants import EA0, HBAR, PI
from xscript.convert import convert_hz_to_ev

from xscript.atoms import AtomicLevel, AtomicTransition, MatrixElement, MatrixElementKind


class BackendArc:

    def __init__(self, arc_atom):
        self._arc_atom  = arc_atom

    # --- Lifetime
    def lifetime_s( self, level: AtomicLevel, *,
                    temperature_k: float = 0.0,
                    include_levels_up_to: int = 0,
                    ) -> float: 
        if temperature_k == 0:
            return self._arc_atom.getStateLifetime(level.n, level.l, level.j)
        return self._arc_atom.getStateLifetime(     level.n, level.l, level.j,
                                                    temperature=temperature_k,
                                                    includeLevelsUpTo=include_levels_up_to )

    # --- Hyperfine
    def hfs_coefficients_hz(self, level: AtomicLevel) -> tuple[float, float]:
        a_hz, b_hz = self._arc_atom.getHFSCoefficients( level.n, level.l, level.j)
        return a_hz, 0.0 if b_hz is None else b_hz

    def hyperfine_shift_hz(self, level: AtomicLevel) -> float:
        if level.f is None:
            raise ValueError("Hyperfine shift requires a level with F")
        a_hz, b_hz = self.hfs_coefficients_hz(level)
        return self._arc_atom.getHFSEnergyShift( level.j, level.f, a_hz, b_hz,)


    # --- Energy
    def energy_ev(self, level: AtomicLevel) -> float:
        """  If level also has F: returns fine-structure energy + hyperfine shift"""

        energy_ev = self._arc_atom.getEnergy(level.n, level.l, level.j)

        if level.f is not None:
            energy_ev += convert_hz_to_ev(
                    self.hyperfine_shift_hz(level)
                )
        return energy_ev


    def energy_transition_ev(self, transition: AtomicTransition) -> float:
        ''' Returns Transition energy in EV'''
        E_initial_eV    = self.energy_ev(transition.initial)
        E_final_eV      = self.energy_ev(transition.final)
        return E_final_eV - E_initial_eV

    # --- Saturation intensity
    def saturation_intensity_w_m2( self, transition: AtomicTransition ) -> float:
        """Saturation intensity from ARC in W/m^2 for a hyperfine transition."""
        g = transition.initial
        e = transition.final

        if (not g.is_hyperfine_sublevel) or (not e.is_hyperfine_sublevel):
            raise ValueError("Ground and Excited state need to be hyperfine sublevel.")

        return self._arc_atom.getSaturationIntensity(
            g.n, g.l, g.j, g.f, g.mf,
            e.n, e.l, e.j, e.f, e.mf,
        )

    # ------------------------------------------------- Dipole

    def dipole(
        self,
        initial: AtomicLevel,
        final: AtomicLevel,
        q: int,
    ) -> float:
        if initial.mj is None or final.mj is None:
            raise ValueError("dipole() needs mj for both levels")

        return self._arc_atom.getDipoleMatrixElement(
            initial.n,
            initial.l,
            initial.j,
            initial.mj,
            final.n,
            final.l,
            final.j,
            final.mj,
            q,
        )

    def dipole_hyperfine(
        self,
        initial: AtomicLevel,
        final: AtomicLevel,
        q: int,
    ) -> float:
        if initial.f is None or initial.mf is None:
            raise ValueError("dipole_hyperfine() needs f and mf for initial level")

        if final.f is None or final.mf is None:
            raise ValueError("dipole_hyperfine() needs f and mf for final level")

        return self._arc_atom.getDipoleMatrixElementHFS(
            initial.n,
            initial.l,
            initial.j,
            initial.f,
            initial.mf,
            final.n,
            final.l,
            final.j,
            final.f,
            final.mf,
            q,
        )

    def dipole_for_transition(
        self,
        transition: AtomicTransition,
    ) -> float:
        if transition.q is None:
            raise ValueError("Dipole transition needs q")

        initial = transition.initial
        final = transition.final

        if initial.f is not None and final.f is not None:
            return self.dipole_hyperfine(initial, final, transition.q)

        if initial.f is None and final.f is None:
            return self.dipole(initial, final, transition.q)

        raise ValueError(
            "Both levels must either be fine-structure or hyperfine levels"
        )

    def dipole_matrix_element(
        self,
        transition: AtomicTransition,
    ) -> MatrixElement:
        value = self.dipole_for_transition(transition)

        return MatrixElement(
            name=f"d_{transition.display_name}",
            transition=transition,
            kind=MatrixElementKind.DIPOLE,
            value_au=value,
        )


    # ------------------------------------------------- Reduced Matrix Element

    def reduced_matrix_element_fj_factor(
        self,
        initial: AtomicLevel,
        final: AtomicLevel,
    ) -> float:
        if initial.f is None or final.f is None:
            raise ValueError("Both levels must include f")

        from arc import Wigner6j

        nuclear_spin = self._arc_atom.I

        if abs(final.f - initial.f) >= 2:
            return 0.0

        if round(abs(final.j - initial.j)) >= 2:
            return 0.0

        return (
            (-1.0) ** (initial.j + nuclear_spin + final.f + 1.0)
            * ((2.0 * initial.f + 1.0) * (2.0 * final.f + 1.0)) ** 0.5
            * Wigner6j(
                initial.f,
                1,
                final.f,
                final.j,
                nuclear_spin,
                initial.j,
            )
        )

    def reduced_matrix_element_j_Cm(
        self,
        initial: AtomicLevel,
        final: AtomicLevel,
    ) -> float:
        value_au = self._arc_atom.getReducedMatrixElementJ(
            initial.n,
            initial.l,
            initial.j,
            final.n,
            final.l,
            final.j,
        )

        return value_au * EA0

    def j_half_hyperfine_splitting_rad_s(
        self,
        level: AtomicLevel,
    ) -> float:
        if level.j != 0.5:
            raise ValueError("Only valid for J=1/2 levels")

        a_hz, _ = self.hfs_coefficients_hz(level.level_fine_structure)

        return 2 * PI * (level.j + self._arc_atom.I) * a_hz

    def hyperfine_rabi_leg_rad_s(
        self,
        electric_field_v_m: float,
        reduced_j_Cm: float,
        initial: AtomicLevel,
        final: AtomicLevel,
        q: int,
    ) -> float:
        if q not in {-1, 0, 1}:
            raise ValueError("q must be -1, 0, or +1")

        if initial.f is None or initial.mf is None:
            raise ValueError("initial must include f and mf")

        if final.f is None or final.mf is None:
            raise ValueError("final must include f and mf")

        fj_factor = self.reduced_matrix_element_fj_factor(initial, final)

        spherical_factor = self._arc_atom.getSphericalDipoleMatrixElement(
            initial.f,
            initial.mf,
            final.f,
            final.mf,
            q,
        )

        return (
            electric_field_v_m
            * reduced_j_Cm
            * spherical_factor
            * fj_factor
            / HBAR
        )

# ----------------------------------------------------------------- Binding 

from xscript.backends.registry import BackendName, register_backend


def _create_rb85_arc_backend() -> BackendArc:
    from arc import Rubidium85 as ArcRubidium85
    return BackendArc(ArcRubidium85())

def _create_rb85_arc_backend() -> BackendArc:
    try:
        from arc import Rubidium85 as ArcRubidium85
    except ImportError as exc:
        raise ImportError(
            'ARC backend is not installed. '
            'Install it with: pip install "xscript[arc]" '
            '(requires Python 3.10+).'
        ) from exc

    return BackendArc(ArcRubidium85())


def _create_rb87_arc_backend() -> BackendArc:
    try:
        from arc import Rubidium87 as ArcRubidium87
    except ImportError as exc:
        raise ImportError(
            'ARC backend is not installed. '
            'Install it with: pip install "xscript[arc]" '
            '(requires Python 3.10+).'
        ) from exc

    return BackendArc(ArcRubidium87())



def install_arc_bindings() -> None:

    from xscript.atoms import RB85
    from xscript.atoms import RB87

    register_backend(RB85, BackendName.ARC, _create_rb85_arc_backend)
    register_backend(RB87, BackendName.ARC, _create_rb87_arc_backend)