from __future__ import annotations

from enum import Enum
from fractions import Fraction
from math import isfinite
from numbers import Integral, Real
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar, Optional, Union, cast

from xscript.physics.constants import EA0

from xscript.physics.atoms.backends.registry import BackendName, create_backend

if TYPE_CHECKING:
    from xscript.physics.atoms.backends.base import AtomBackend, AtomAlkaliBackend

# -------------------------------------------------- Helpers
def _half_integer_label(x: Union[float, int]) -> str:
    frac = Fraction(x).limit_denominator()
    return (
        f"{frac.numerator}/{frac.denominator}"
        if frac.denominator != 1
        else str(frac.numerator)
    )


def _quantum_label(name: str, value: Optional[Union[float, int]]) -> Optional[str]:
    if value is None:
        return None
    return f"{name}={_half_integer_label(value)}"


# ------------------------------------------------- Atomic Level
@dataclass(frozen=True)
class AtomicLevel:
    """Quantum Level address.

    Supported initialisation:
        AtomicLevel(n, l, j)                       -> fine-structure manifold
        AtomicLevel(n, l, j, mj=...)               -> fine-structure magnetic sublevel
        AtomicLevel(n, l, j, f=..., I=...)         -> hyperfine manifold
        AtomicLevel(n, l, j, f=..., mf=..., I=...) -> hyperfine magnetic sublevel
    """

    # --- Quantum Numbers
    n: int
    l: int
    j: Union[float, int]
    mj: Optional[Union[float, int]] = None
    f: Optional[Union[float, int]] = None
    mf: Optional[Union[float, int]] = None
    I: Optional[Union[float, int]] = None

    def __post_init__(self):
        for name in ("n", "l"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, Integral):
                raise TypeError(f"{name} must be an integer")
        for name in ("j", "mj", "f", "mf", "I"):
            value = getattr(self, name)
            if value is None and name != "j":
                continue
            if isinstance(value, bool) or not isinstance(value, Real):
                raise TypeError(f"{name} must be a real integer or half-integer")
            if not isfinite(value) or not float(2 * value).is_integer():
                raise ValueError(f"{name} must be a finite integer or half-integer")
        if self.I is not None and self.I < 0:
            raise ValueError("I must be non-negative")
        self._check_qn_n()
        self._check_qn_l()
        self._check_qn_j()
        self._check_qn_mj()
        self._check_qn_f()
        self._check_qn_mf()

    # --- Checkers
    def _check_qn_n(self):
        """Check quantum number n."""
        if self.n <= 0:
            raise ValueError("n must be positive")

    def _check_qn_l(self):
        """Check quantum number l."""
        if self.l < 0 or self.l >= self.n:
            raise ValueError("l must satisfy 0 <= l < n")

    def _check_qn_j(self):
        """Check quantum number j."""
        if self.j < 0:
            raise ValueError("j must be non-negative")
        if self.j not in self.allowed_j_values:
            raise ValueError("j must be l ± 1/2")

    def _check_qn_mj(self):
        """Check quantum number mj."""
        if self.mj is not None:
            if self.mj not in self.allowed_mj_values:
                raise ValueError("mj is not an allowed value for this j")
            if self.f is not None:
                raise ValueError("Use either mj or hyperfine f/mf, not both")

    def _check_qn_f(self):
        """Check quantum number f."""
        if self.f is not None:
            if self.f not in self.allowed_f_values:
                raise ValueError("f is not allowed for this j and I")

    def _check_qn_mf(self):
        """Check quantum number mf."""
        if self.mf is not None:
            if self.f is None:
                raise ValueError("mf requires f")
            if self.mf not in self.allowed_mf_values:
                raise ValueError("mf is not an allowed value for this f")

    # --- Level type
    @property
    def is_fine_manifold(self) -> bool:
        return self.mj is None and self.f is None and self.mf is None

    @property
    def is_fine_sublevel(self) -> bool:
        return self.mj is not None

    @property
    def is_hyperfine_manifold(self) -> bool:
        return (
            self.f is not None
            and self.I is not None
            and self.mf is None
        )

    @property
    def is_hyperfine_sublevel(self) -> bool:
        return (
            self.f is not None
            and self.I is not None
            and self.mf is not None
        )

    # --- Labeling the level
    @property
    def label_orbital(self) -> str:
        letters = {0: "S", 1: "P", 2: "D", 3: "F", 4: "G", 5: "H"}
        return letters.get(self.l, f"l={self.l}")

    @property
    def label_fine(self) -> str:
        return f"{self.n}{self.label_orbital}{_half_integer_label(self.j)}"

    @property
    def label_magnetic(self) -> str:
        parts = [self.label_fine, _quantum_label("mj", self.mj)]
        return ", ".join(part for part in parts if part is not None)

    @property
    def label_hyperfine(self) -> str:
        parts = [
            self.label_fine,
            _quantum_label("F", self.f),
            _quantum_label("mF", self.mf),
        ]
        return ", ".join(part for part in parts if part is not None)

    @property
    def label(self) -> str:
        if self.f is not None:
            return self.label_hyperfine
        if self.mj is not None:
            return self.label_magnetic
        return self.label_fine

    # --- Allowed Values
    @property
    def allowed_j_values(self) -> list[float]:
        return [abs(self.l - 0.5), self.l + 0.5]

    @property
    def allowed_mj_values(self) -> list[float]:
        return [-self.j + k for k in range(int(2 * self.j) + 1)]

    @property
    def allowed_f_values(self) -> list[float]:
        if self.I is None:
            raise ValueError("Hyperfine Level requires a nuclear spin I")
        f_min = abs(self.j - self.I)
        f_max = self.j + self.I
        return [f_min + k for k in range(int(f_max - f_min) + 1)]

    @property
    def allowed_mf_values(self) -> list[float]:
        if self.f is None:
            raise ValueError("Allowed mf values require f")
        return [-self.f + k for k in range(int(2 * self.f) + 1)]

    # --- Derived Levels
    @property
    def level_fine_structure(self) -> "AtomicLevel":
        """Return the fine-structure level without magnetic or hyperfine labels."""
        return AtomicLevel(self.n, self.l, self.j)

    @property
    def levels_mj(self) -> dict[int, "AtomicLevel"]:
        """Return all fine-structure magnetic sublevels mj for this level."""
        return {
            mj: AtomicLevel(self.n, self.l, self.j, mj=mj)
            for mj in self.allowed_mj_values
        }

    @property
    def levels_f(self) -> dict[int, "AtomicLevel"]:
        """Return all allowed hyperfine manifolds f for this fine-structure level."""
        if not self.is_fine_manifold:
            raise ValueError("levels_f needs a fine-structure AtomicLevel")
        return {
            f: AtomicLevel(self.n, self.l, self.j, f=f, I=self.I)
            for f in self.allowed_f_values
        }

    @property
    def levels_mf(self) -> dict[int, "AtomicLevel"]:
        """Return all magnetic sublevels mf for this hyperfine manifold."""
        if not self.is_hyperfine_manifold:
            raise ValueError("levels_mf needs a hyperfine manifold AtomicLevel")
        return {
            mf: AtomicLevel(self.n, self.l, self.j, f=self.f, mf=mf, I=self.I)
            for mf in self.allowed_mf_values
        }

    # --- Printing
    def __str__(self) -> str:
        return self.label


# ------------------------------------------------- Atomic Levels Pair
@dataclass(frozen=True)
class AtomicSplitting:
    """Separation between two atomic levels."""

    level_a: AtomicLevel
    level_b: AtomicLevel


@dataclass(frozen=True)
class AtomicTransition:
    """Transition between an initial and final atomic levels."""

    initial: AtomicLevel
    final: AtomicLevel
    name: Optional[str] = None
    q: Optional[int] = None  # Spherical polarization component: -1, 0, or +1

    @property
    def display_name(self) -> str:
        return self.name if self.name else self.label

    @property
    def label(self) -> str:
        return f"Init: {self.initial.label} -->> Final: {self.final.label}"


from xscript.physics.units import *


@dataclass(frozen=True)
class AtomicLine:
    transition: AtomicTransition
    wavelength_nm: float
    linewidth_hz: float

    def __post_init__(self) -> None:
        for name in ("wavelength_nm", "linewidth_hz"):
            value = getattr(self, name)
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")

    @property
    def wavelength_m(self) -> float:
        return convert_nm_to_m(self.wavelength_nm)

    @property
    def frequency_hz(self) -> float:
        return convert_nm_to_hz(self.wavelength_nm)

    @property
    def omega_rad_s(self) -> float:
        return convert_nm_to_rad_s(self.wavelength_nm)

    @property
    def gamma_rad_s(self) -> float:
        """Linewidth as angular frequency in rad/s."""
        return convert_hz_to_rad_s(self.linewidth_hz)


# ------------------------------------------------- Atomic Transition Kinds
class MatrixElementKind(Enum):
    """Available operator types for matrix elements."""

    DIPOLE = "dipole"


# ------------------------------------------------- Matrix Element
@dataclass(frozen=True)
class MatrixElement:
    """Computed coupling strength associated with a transition."""

    name: str
    transition: AtomicTransition
    kind: MatrixElementKind
    value_au: float

    def __post_init__(self):
        if self.kind is MatrixElementKind.DIPOLE:
            self._check_electric_dipole_rules()
            self._check_dipole_q()

    def _check_electric_dipole_rules(self):
        initial = self.transition.initial
        final = self.transition.final

        # --- orbital selection rule
        if abs(final.l - initial.l) != 1:
            raise ValueError("Dipole transition must satisfy Δl = ±1")

        # --- fine-structure angular momentum rule
        delta_j = abs(final.j - initial.j)

        if delta_j > 1:
            raise ValueError("Dipole transition must satisfy Δj = 0, ±1")

        if initial.j == 0 and final.j == 0:
            raise ValueError("Dipole transition cannot have j=0 -> j=0")

        # --- hyperfine angular momentum rule
        if initial.f is not None and final.f is not None:
            delta_f = abs(final.f - initial.f)

            if delta_f > 1:
                raise ValueError("Dipole transition must satisfy ΔF = 0, ±1")

            if initial.f == 0 and final.f == 0:
                raise ValueError("Dipole transition cannot have F=0 -> F=0")

    def _check_dipole_q(self):
        q = self.transition.q
        initial = self.transition.initial
        final = self.transition.final

        if q is None:
            return

        if q not in {-1, 0, 1}:
            raise ValueError("Dipole q must be -1, 0, or +1")

        if initial.mj is not None and final.mj is not None:
            if abs((final.mj - initial.mj) - q) > 1e-12:
                raise ValueError(
                    "Dipole transition must satisfy mj_final - mj_initial = q"
                )

        if initial.mf is not None and final.mf is not None:
            if abs((final.mf - initial.mf) - q) > 1e-12:
                raise ValueError(
                    "Dipole transition must satisfy mF_final - mF_initial = q"
                )

    @property
    def value_Cm(self) -> float:
        if self.kind is not MatrixElementKind.DIPOLE:
            raise ValueError("value_Cm is only valid for dipole matrix elements")
        return self.value_au * EA0


# ------------------------------------------------ Atom
@dataclass(frozen=True)
class Atom:

    # --- Physics
    name: ClassVar[str]
    mass_kg: ClassVar[float]
    mass_u: ClassVar[float]
    I: ClassVar[float]

    # --- Backend
    default_backend: ClassVar[Optional[BackendName]] = None

    backend: Optional[Union[BackendName, str]] = field(
        default=None,
        repr=False,
        compare=False,
    )

    _backend: Optional[AtomBackend] = field(
        init=False,
        default=None,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        selected = (
            self.default_backend
            if self.backend is None
            else BackendName(self.backend)
        )
        object.__setattr__(self, "backend", selected)

    def _get_backend(self) -> AtomBackend:
        if self.backend is None:
            raise RuntimeError("No backend configured")

        if self._backend is None:
            instance = create_backend(type(self), self.backend)
            object.__setattr__(self, "_backend", instance)

        return self._backend

    # --- Physics
    def level(
        self,
        n: int,
        l: int,
        j: Union[float, int],
        *,
        mj: Optional[Union[float, int]] = None,
        f: Optional[Union[float, int]] = None,
        mf: Optional[Union[float, int]] = None,
    ) -> AtomicLevel:
        """
        Supported:
            AtomicLevel(n, l, j)
                -> fine-structure manifold
            AtomicLevel(n, l, j, mj=...)
                -> fine-structure magnetic sublevel
            AtomicLevel(n, l, j, f=..., I=...)
                -> hyperfine manifold
            AtomicLevel(n, l, j, f=..., mf=..., I=...)
                -> hyperfine magnetic sublevel
        """
        return AtomicLevel(
            n=n,
            l=l,
            j=j,
            mj=mj,
            f=f,
            mf=mf,
            I=self.I,
        )


# ------------------------------------------------ Alkali Atom
@dataclass(frozen=True)
class AtomAlkali(Atom):

    D1: ClassVar[AtomicLine]
    D2: ClassVar[AtomicLine]

    # --- Backend
    def _get_backend(self) -> AtomAlkaliBackend:
        return cast("AtomAlkaliBackend", Atom._get_backend(self))

    # --- Energy
    def energy_ev(self, level: AtomicLevel) -> float:
        return self._get_backend().energy_ev(level)

    def energy_transition_ev(self, transition: AtomicTransition) -> float:
        return self._get_backend().energy_transition_ev(transition)

    # --- Hyperfine
    def hfs_coefficients_hz(self, level: AtomicLevel) -> tuple[float, float]:
        return self._get_backend().hfs_coefficients_hz(level)

    def hyperfine_shift_hz(self, level: AtomicLevel) -> float:
        return self._get_backend().hyperfine_shift_hz(level)

    def j_half_hyperfine_splitting_rad_s(self, level: AtomicLevel) -> float:
        return self._get_backend().j_half_hyperfine_splitting_rad_s(level)

    # --- Lifetime
    def lifetime_s(
        self,
        level: AtomicLevel,
        temperature_k: float = 0,
        include_levels_up_to: int = 0,
    ) -> float:
        return self._get_backend().lifetime_s(
            level,
            temperature_k=temperature_k,
            include_levels_up_to=include_levels_up_to,
        )

    # --- Saturation
    def saturation_intensity_w_m2(
        self,
        transition: AtomicTransition,
    ) -> float:
        return self._get_backend().saturation_intensity_w_m2(transition)

    # --- Dipole
    def dipole(
        self,
        initial: AtomicLevel,
        final: AtomicLevel,
        q: int,
    ) -> float:
        return self._get_backend().dipole(initial, final, q)

    def dipole_hyperfine(
        self,
        initial: AtomicLevel,
        final: AtomicLevel,
        q: int,
    ) -> float:
        return self._get_backend().dipole_hyperfine(initial, final, q)

    def dipole_for_transition(
        self,
        transition: AtomicTransition,
    ) -> float:
        return self._get_backend().dipole_for_transition(transition)

    def dipole_matrix_element(
        self,
        transition: AtomicTransition,
    ) -> MatrixElement:
        return self._get_backend().dipole_matrix_element(transition)

    # --- Reduced matrix elements
    def reduced_matrix_element_fj_factor(
        self,
        initial: AtomicLevel,
        final: AtomicLevel,
    ) -> float:
        """Return the angular factor between two hyperfine-resolved levels."""
        return self._get_backend().reduced_matrix_element_fj_factor(
            initial,
            final,
        )

    def reduced_matrix_element_j_Cm(
        self,
        initial: AtomicLevel,
        final: AtomicLevel,
    ) -> float:
        return self._get_backend().reduced_matrix_element_j_Cm(
            initial,
            final,
        )

    # --- Rabi
    def hyperfine_rabi_leg_rad_s(
        self,
        electric_field_v_m: float,
        reduced_j_Cm: float,
        initial: AtomicLevel,
        final: AtomicLevel,
        q: int,
    ) -> float:
        return self._get_backend().hyperfine_rabi_leg_rad_s(
            electric_field_v_m,
            reduced_j_Cm,
            initial,
            final,
            q,
        )
