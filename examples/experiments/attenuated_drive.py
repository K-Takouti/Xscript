"""Connect two existing physical models without writing an adapter or run wrapper.

Run: python examples/experiments/attenuated_drive.py
Building/inspecting the experiment needs only Xscript; running needs the qutip extra.
"""

from dataclasses import dataclass, replace
from math import pi

from xscript.physics import PhysicalExperiment
from xscript.physics.experiments import run_two_level_experiment
from xscript.physics.models import OpticalAttenuation, TwoLevelSystem
from xscript.runtime.simulations import QutipConfig


@dataclass(frozen=True)
class AttenuatedDrive(PhysicalExperiment[TwoLevelSystem]):
    """Attenuate a constant Rabi drive, preserving its phase and all other physics.

    Rabi frequency is proportional to electric-field amplitude. A transmitted
    power fraction T therefore scales the drive by sqrt(T). This example omits
    propagation and accepts a constant drive; pulse envelopes need their own
    explicit amplitude transformation.
    """

    drive: TwoLevelSystem
    attenuation: OpticalAttenuation

    def __post_init__(self):
        if not isinstance(self.drive, TwoLevelSystem):
            raise TypeError("drive must be a TwoLevelSystem")
        if not isinstance(self.attenuation, OpticalAttenuation):
            raise TypeError("attenuation must be an OpticalAttenuation")
        if callable(self.drive.rabi_rad_s):
            raise ValueError("AttenuatedDrive requires a constant rabi_rad_s")

    def build_model(self) -> TwoLevelSystem:
        # Use the dimensionless field transmission factor; the output stays rad/s.
        transmission = self.attenuation.transmit_field(1.0)
        return replace(self.drive, rabi_rad_s=self.drive.rabi_rad_s * transmission)


def main():
    experiment = AttenuatedDrive(
        drive=TwoLevelSystem(rabi_rad_s=2*pi*1e6),
        attenuation=OpticalAttenuation(power_transmission=0.25),
    )

    # Inspect the physical connection before choosing numerical settings.
    physical = experiment.build_model()
    print(f"Effective Rabi frequency: {physical.rabi_rad_s / (2*pi):g} Hz")

    # Pass the experiment directly. The recipe builds a fresh model for each run.
    result = run_two_level_experiment(
        experiment, QutipConfig(num_steps=100, dt_s=1e-8), initial_state="ground",
    )
    print(f"Final excited population: {result.quantity_history['population_e'][-1]:.6f}")


if __name__ == "__main__":
    main()
