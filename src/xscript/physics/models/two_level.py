"""A two-level physical model and its optional QuTiP conversion.

QuTiP is loaded only when the conversion function is called. The generic
backend does not need to know about this model or register its builder.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from numbers import Complex, Real
from typing import TYPE_CHECKING, Callable, ClassVar, Union

from xscript.runtime.backends.qutip import QutipAdapter
from xscript.physics.constants import HBAR
from xscript.physics.base_model import PhysicalModel
from xscript.physics.conventions import DetuningConvention

if TYPE_CHECKING:
    from xscript.physics.atoms import MatrixElement
    from xscript.runtime.backends.qutip import QutipModel


@dataclass(frozen=True)
class TwoLevelSystem(PhysicalModel):
    """A driven two-level system with optional Markovian decay and dephasing.

    Delta = omega_atom - omega_laser, in rad/s. Complex Rabi frequency carries
    the coupling phase. Supply a constant or a read-only function of time in
    seconds for ``rabi_rad_s``. ``decay_rate_s`` is the population decay rate
    from |e> to |g>. ``dephasing_rate_s`` is the additional pure-dephasing
    rate of the off-diagonal density-matrix elements. Both rates are in 1/s,
    without a factor of 2*pi. With no drive, coherences decay at
    decay_rate_s / 2 + dephasing_rate_s. Motion and other levels are omitted.
    """

    detuning_convention: ClassVar[DetuningConvention] = DetuningConvention.ATOM_MINUS_LASER
    rabi_rad_s: Union[complex, Callable[[float], complex]] = field(metadata={"unit": "rad/s"})
    detuning_rad_s: float = field(default=0.0, metadata={"unit": "rad/s"})
    decay_rate_s: float = field(default=0.0, metadata={"unit": "1/s"})
    dephasing_rate_s: float = field(default=0.0, metadata={"unit": "1/s"})

    def __post_init__(self) -> None:
        for name in ("detuning_rad_s", "decay_rate_s", "dephasing_rate_s"):
            value = getattr(self, name)
            if not isinstance(value, Real) or not isfinite(value):
                raise ValueError(f"{name} must be a finite real scalar")
            if name != "detuning_rad_s" and value < 0:
                raise ValueError(f"{name} must be nonnegative")
        if not callable(self.rabi_rad_s):
            _validate_rabi(self.rabi_rad_s)

    @classmethod
    def from_field(
        cls,
        *,
        matrix_element: MatrixElement,
        electric_field_v_m: complex,
        detuning_rad_s: float,
        decay_rate_s: float = 0.0,
        dephasing_rate_s: float = 0.0,
    ) -> TwoLevelSystem:
        """Use a selected dipole matrix element and local field: Omega = d*E/hbar.

        The field must be the component driving this matrix element's transition.
        The caller chooses the transition and the two-level approximation.
        """
        return cls(
            rabi_rad_s=matrix_element.value_Cm * electric_field_v_m / HBAR,
            detuning_rad_s=detuning_rad_s,
            decay_rate_s=decay_rate_s,
            dephasing_rate_s=dephasing_rate_s,
        )


def _validate_rabi(value: complex) -> complex:
    if not isinstance(value, Complex) or not (
        isfinite(value.real) and isfinite(value.imag)
    ):
        raise ValueError("rabi_rad_s must be a finite scalar, including at each drive evaluation")
    return value


def build_two_level_model(system: TwoLevelSystem) -> QutipModel:
    """Convert into a native Hamiltonian, collapse operators, states and observables.

    Uses the model's rotating-frame, rotating-wave approximation, with H/hbar
    in rad/s. State preparation, recording and stopping rules remain run choices.
    """
    import numpy as np

    from xscript.runtime.backends.qutip import QutipModel
    from xscript.runtime.backends.qutip.solver import _require_qutip

    qt = _require_qutip()
    ground = qt.basis(2, 0)
    excited = qt.basis(2, 1)
    p_ground, p_excited = ground.proj(), excited.proj()
    raising = excited * ground.dag()

    # H/hbar is in rad/s; delta = omega_atom - omega_laser.
    detuning = -system.detuning_rad_s / 2 * (p_ground - p_excited)
    if callable(system.rabi_rad_s):
        drive = system.rabi_rad_s

        def rabi_coefficient(t: float) -> complex:
            return _validate_rabi(drive(t))

        def conjugate_rabi_coefficient(t: float) -> complex:
            return np.conj(_validate_rabi(drive(t)))

        hamiltonian = qt.QobjEvo([
            detuning,
            [-raising / 2, rabi_coefficient],
            [-raising.dag() / 2, conjugate_rabi_coefficient],
        ])
    else:
        hamiltonian = detuning - (
            system.rabi_rad_s * raising + np.conj(system.rabi_rad_s) * raising.dag()
        ) / 2
    collapse_operators = []
    if system.decay_rate_s > 0:
        collapse_operators.append(np.sqrt(system.decay_rate_s) * raising.dag())
    if system.dephasing_rate_s > 0:
        # D[sqrt(gamma_phi/2) * sigma_z] damps coherence at gamma_phi.
        collapse_operators.append(
            np.sqrt(system.dephasing_rate_s / 2) * (p_excited - p_ground)
        )
    return QutipModel(
        hamiltonian=hamiltonian,
        c_ops=tuple(collapse_operators),
        states={"ground": ground, "excited": excited},
        observables={"population_g": p_ground, "population_e": p_excited},
    )


two_level_qutip = QutipAdapter(build_model=build_two_level_model)
"""Ready-to-use, stateless QuTiP adapter: ``system.adapt(two_level_qutip)``."""


__all__ = ["TwoLevelSystem", "build_two_level_model", "two_level_qutip"]
