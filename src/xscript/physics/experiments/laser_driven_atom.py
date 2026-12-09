"""Build and simulate a two-level atom driven by an attenuated laser field."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Union

from ..base_model import PhysicalExperiment
from ..conventions import detuning_rad_s
from ..models import TwoLevelSystem

if TYPE_CHECKING:
    from qutip import Qobj

    from xscript.runtime.simulations import QutipConfig, QutipInitialState, QutipResult
    from xscript.physics.atoms import AtomAlkali, AtomicTransition
    from xscript.physics.devices import DeviceLaserGaussian
    from xscript.physics.models import OpticalAttenuation


@dataclass(frozen=True)
class LaserDrivenAtom(PhysicalExperiment[TwoLevelSystem]):
    """Selected atomic transition and optical inputs; motion and other levels are omitted."""

    atom: AtomAlkali
    transition: AtomicTransition
    laser: DeviceLaserGaussian
    attenuation: OpticalAttenuation

    def __post_init__(self) -> None:
        self.validate_connections()

    def validate_connections(self) -> None:
        """Check transition, species and polarization without calling the atomic backend.

        Call after editing a mutable laser to check the connections separately.
        Construction and build_model() also perform these checks automatically.
        """
        from xscript.physics.atoms.models import AtomicTransition

        if not isinstance(self.transition, AtomicTransition):
            raise TypeError("transition must be an AtomicTransition")
        q = self.transition.q
        if q is None or isinstance(q, bool) or q not in (-1, 0, 1):
            raise ValueError("transition.q must select a pure polarization: -1, 0, or +1")
        laser_q = self.laser.q
        if laser_q is None or isinstance(laser_q, bool) or laser_q != q:
            raise ValueError(
                "laser.polarization must match transition.q for this single-channel model "
                f"(laser.q={laser_q!r}, transition.q={q!r}); select matching pure polarization"
            )
        nuclear_spin = getattr(self.atom, "I", None)
        for name in ("initial", "final"):
            level = getattr(self.transition, name)
            if level.I is not None and nuclear_spin is not None and level.I != nuclear_spin:
                raise ValueError(
                    f"transition.{name}.I must match the selected atom's nuclear spin "
                    f"(transition I={level.I!r}, atom I={nuclear_spin!r})"
                )

    def build_model(self) -> TwoLevelSystem:
        from xscript.physics.units import convert_ev_to_hz

        # Devices can be mutable; revalidate immediately before using their values.
        self.validate_connections()
        transition_hz = convert_ev_to_hz(self.atom.energy_transition_ev(self.transition))
        matrix_element = self.atom.dipole_matrix_element(self.transition)
        field_v_m = self.attenuation.transmit_field(self.laser.electric_field_amplitude_v_m)
        return TwoLevelSystem.from_field(
            matrix_element=matrix_element, electric_field_v_m=field_v_m,
            detuning_rad_s=detuning_rad_s(transition_hz, self.laser.frequency_hz),
        )


def default_laser_experiment() -> LaserDrivenAtom:
    """Nominal Rb85 optical inputs for the selected two-level approximation."""
    from xscript.physics.atoms import AtomicTransition, RB85
    from xscript.physics.devices import DeviceLaserGaussian
    from xscript.physics.models import OpticalAttenuation

    atom = RB85()
    return LaserDrivenAtom(
        atom, AtomicTransition(
            initial=atom.level(n=5, l=0, j=0.5, f=3, mf=3),
            final=atom.level(n=5, l=1, j=1.5, f=4, mf=4), q=1,
        ),
        DeviceLaserGaussian(
            name="Drive", wavelength_nm=atom.D2.wavelength_nm,
            power_mw=0.01, waist_um=30.0, polarization=1,
        ),
        OpticalAttenuation(power_transmission=0.5),
    )


def run_laser_experiment(
    experiment: LaserDrivenAtom, config: QutipConfig,
    *, initial_state: Union[QutipInitialState, Qobj, str] = "ground",
    provenance=None, on_progress=None, should_cancel=None, **run_options,
) -> QutipResult:
    """Build validated inputs, record their sources, and run a two-level experiment.

    Additional preparation/recording/storage choices are forwarded to
    run_two_level_experiment; callers may select a different initial state.
    """
    from xscript.runtime.simulations import RunParameter, RunProvenance
    from xscript.runtime.simulations.provenance import (
        attach_physical_provenance, snapshot_physical_provenance,
    )
    from .runs import run_two_level_experiment

    physical = experiment.build_model()
    backend = getattr(experiment.atom, "backend", None)
    source = str(backend) if backend is not None else type(experiment.atom).__qualname__
    parameters = {
        "rabi_rad_s": RunParameter(physical.rabi_rad_s, "rad/s", f"{source} dipole + laser field"),
        "detuning_rad_s": RunParameter(physical.detuning_rad_s, "rad/s", f"{source} + laser frequency"),
        "decay_rate_s": RunParameter(physical.decay_rate_s, "1/s", "coherent-model assumption"),
        "dephasing_rate_s": RunParameter(physical.dephasing_rate_s, "1/s", "coherent-model assumption"),
    }
    inputs = {
        "atom_type": f"{type(experiment.atom).__module__}.{type(experiment.atom).__qualname__}",
        "atomic_backend": source,
        "detuning_convention": physical.detuning_convention.value,
        "transition": experiment.transition, "laser": experiment.laser,
        "attenuation": experiment.attenuation,
    }
    automatic = RunProvenance(
        model="LaserDrivenAtom -> TwoLevelSystem", parameters=parameters,
        recipe="xscript.physics.experiments.laser_driven_atom:run_laser_experiment",
        details={"inputs": inputs},
        notes="Selected two-level transition; other levels and motion are omitted.",
    )
    captured = snapshot_physical_provenance(automatic)
    result = run_two_level_experiment(
        physical, config, initial_state=initial_state, on_progress=on_progress,
        should_cancel=should_cancel, provenance=automatic if provenance is None else provenance,
        **run_options,
    )
    return attach_physical_provenance(result, captured)

