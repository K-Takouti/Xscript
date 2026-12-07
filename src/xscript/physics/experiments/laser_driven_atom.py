"""Build and simulate a two-level atom driven by an attenuated laser field."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..base_model import PhysicalExperiment
from ..models import TwoLevelSystem

if TYPE_CHECKING:
    from xscript.atoms import AtomAlkali, AtomicTransition
    from xscript.devices import DeviceLaserGaussian
    from xscript.physics.models import OpticalAttenuation


@dataclass(frozen=True)
class LaserDrivenAtom(PhysicalExperiment[TwoLevelSystem]):
    """Selected atomic transition and optical inputs; motion and other levels are omitted."""

    atom: AtomAlkali
    transition: AtomicTransition
    laser: DeviceLaserGaussian
    attenuation: OpticalAttenuation

    def build_model(self) -> TwoLevelSystem:
        from xscript.convert import convert_ev_to_hz, convert_hz_to_rad_s
        from xscript.physics.models import TwoLevelSystem

        transition_hz = convert_ev_to_hz(self.atom.energy_transition_ev(self.transition))
        matrix_element = self.atom.dipole_matrix_element(self.transition)
        field_v_m = self.attenuation.transmit_field(self.laser.electric_field_amplitude_v_m)
        return TwoLevelSystem.from_field(
            matrix_element=matrix_element, electric_field_v_m=field_v_m,
            detuning_rad_s=convert_hz_to_rad_s(transition_hz - self.laser.frequency_hz),
        )


def default_laser_experiment() -> LaserDrivenAtom:
    """Nominal Rb85 optical inputs for the selected two-level approximation."""
    from xscript.atoms import AtomicTransition, RB85
    from xscript.devices import DeviceLaserGaussian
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
    experiment: LaserDrivenAtom, config,
    *, on_progress=None, should_cancel=None,
):
    from xscript.physics.models import two_level_qutip
    from xscript.simulations import RunParameter, RunProvenance, qutip_run_sim

    physical = experiment.build_model()
    model = physical.adapt(two_level_qutip)
    parameters = {
        "rabi_rad_s": RunParameter(physical.rabi_rad_s, "rad/s", "ARC dipole + laser field"),
        "detuning_rad_s": RunParameter(physical.detuning_rad_s, "rad/s", "ARC + laser frequency"),
        "decay_rate_s": RunParameter(physical.decay_rate_s, "1/s", "coherent-model assumption"),
        "dephasing_rate_s": RunParameter(physical.dephasing_rate_s, "1/s", "coherent-model assumption"),
    }
    inputs = {
        "atom_type": f"{type(experiment.atom).__module__}.{type(experiment.atom).__qualname__}",
        "transition": experiment.transition, "laser": experiment.laser,
        "attenuation": experiment.attenuation,
    }
    return qutip_run_sim(
        config, model, initial_state=model.states["ground"],
        record=["population_g", "population_e"], on_progress=on_progress,
        should_cancel=should_cancel,
        provenance=RunProvenance(
            model="LaserDrivenAtom -> TwoLevelSystem", parameters=parameters,
            recipe="xscript.physics.experiments.laser_driven_atom:run_laser_experiment",
            details={"inputs": inputs},
            notes="Selected two-level transition; other levels and motion are omitted.",
        ),
    )

