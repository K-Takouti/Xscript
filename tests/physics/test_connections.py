"""Connections validate physical meaning before invoking expensive backends."""

from dataclasses import replace
from math import pi

import numpy as np
import pytest

from xscript.physics.atoms import RB85
from xscript.physics.devices import DeviceLaserGaussian, DeviceMOT
from xscript.physics.devices.magnet import MagneticFieldSource
from xscript.physics.conventions import DetuningConvention, detuning_hz, detuning_rad_s
from xscript.physics.experiments import default_laser_experiment


@pytest.mark.parametrize("polarization", [-1, 0, None, True])
def test_polarization_conflicts_fail_before_backend_access(polarization):
    experiment = default_laser_experiment()
    laser = replace(experiment.laser, polarization=polarization)
    with pytest.raises(ValueError, match="must match transition.q"):
        replace(experiment, laser=laser)
    assert experiment.atom._backend is None


def test_mutated_device_is_revalidated_at_build_time():
    experiment = default_laser_experiment()
    experiment.laser.polarization = -1
    with pytest.raises(ValueError, match="must match transition.q"):
        experiment.build_model()
    assert experiment.atom._backend is None


def test_connections_can_be_checked_without_building_or_loading_atomic_backend():
    experiment = default_laser_experiment()
    experiment.validate_connections()
    assert experiment.atom._backend is None
    experiment.laser.polarization = -1
    with pytest.raises(ValueError, match=r"laser.q=-1, transition.q=1"):
        experiment.validate_connections()
    assert experiment.atom._backend is None


def test_transition_requires_polarization_and_matching_species():
    experiment = default_laser_experiment()
    with pytest.raises(ValueError, match="transition.q"):
        replace(experiment, transition=replace(experiment.transition, q=None))
    from xscript.physics.atoms import RB87
    with pytest.raises(ValueError, match="nuclear spin"):
        replace(experiment, atom=RB87())


class ZeroField(MagneticFieldSource):
    def field_t(self, position_m):
        return np.zeros(3)


def test_mot_preserves_legacy_sign_and_explicitly_connects_to_two_level_convention():
    atom = RB85()
    laser = DeviceLaserGaussian(name="cooling", wavelength_nm=790, power_mw=1, polarization=1)
    mot = DeviceMOT(atom, atom.D2, ZeroField(), (laser,))
    old = laser.frequency_hz - atom.D2.frequency_hz
    assert mot.cooling_detuning_hz(laser) == old
    canonical = mot.cooling_detuning_rad_s(
        laser, convention=DetuningConvention.ATOM_MINUS_LASER,
    )
    assert canonical == pytest.approx(-2*pi*old)
    assert canonical == detuning_rad_s(atom.D2.frequency_hz, laser.frequency_hz)
    assert mot.cooling_detunings_rad_s == pytest.approx((-canonical,))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 1j, True])
def test_detuning_rejects_invalid_frequencies(bad):
    with pytest.raises(ValueError, match="finite real"):
        detuning_hz(bad, 1.0)
    with pytest.raises(ValueError, match="finite real"):
        detuning_hz(1.0, bad)
