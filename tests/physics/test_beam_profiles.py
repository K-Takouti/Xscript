"""Cartesian beam contracts agree with derivatives and legacy coordinates."""

import numpy as np
import pytest

from xscript.physics.atoms import RB87
from xscript.physics.devices import DeviceLaserGaussian, DeviceLaserGaussianElliptical, DeviceOpticalTweezer
from xscript.physics.devices.laser import DeviceLaser


def beams():
    common = dict(name="trap", wavelength_nm=1064, power_mw=10, polarization=0)
    return [DeviceLaserGaussian(waist_um=2, **common),
            DeviceLaserGaussianElliptical(waist_x_um=2, waist_y_um=3, **common)]


@pytest.mark.parametrize("beam", beams())
def test_cartesian_force_is_negative_potential_gradient(beam):
    trap = DeviceOpticalTweezer(RB87(), beam)
    position = np.array([0.3e-6, -0.5e-6, 2e-6])
    step = 1e-10
    numerical = []
    for axis in range(3):
        delta = np.zeros(3)
        delta[axis] = step
        numerical.append(-(trap.trap_potential_cartesian_j(position+delta)
                           - trap.trap_potential_cartesian_j(position-delta))/(2*step))
    np.testing.assert_allclose(trap.trap_force_cartesian_n(position), numerical, rtol=2e-7, atol=0)
    np.testing.assert_array_equal(trap.trap_force_cartesian_n((0., 0., 0.)), [0., 0., 0.])


@pytest.mark.parametrize("beam", beams())
def test_harmonic_frequencies_match_potential_curvature(beam):
    trap = DeviceOpticalTweezer(RB87(), beam)
    focus = trap.trap_potential_cartesian_j((0., 0., 0.))
    step = 1e-9
    for axis, frequency in enumerate((trap.trap_frequency_x(), trap.trap_frequency_y(),
                                      trap.trap_frequency_axial())):
        displacement = np.zeros(3)
        displacement[axis] = step
        curvature = (trap.trap_potential_cartesian_j(displacement)
                     - 2*focus + trap.trap_potential_cartesian_j(-displacement))/step**2
        assert frequency == pytest.approx(np.sqrt(curvature/trap.atom.mass_kg), rel=5e-6)


def test_gaussian_legacy_coordinates_and_vectorized_profiles_agree():
    circular, elliptical = beams()
    trap = DeviceOpticalTweezer(RB87(), circular)
    x = np.linspace(0, 3e-6, 7)
    np.testing.assert_allclose(trap.trap_potential_alkali((x, 1e-6)),
                               trap.trap_potential_cartesian_j((x, 0., 1e-6)))
    old_force = trap.trap_force_alkali_n((x, 1e-6))
    new_force = trap.trap_force_cartesian_n((x, 0., 1e-6))
    np.testing.assert_allclose(old_force, (new_force[0], new_force[2]), atol=0)
    trap = DeviceOpticalTweezer(RB87(), elliptical)
    np.testing.assert_allclose(trap.trap_force_alkali_n((x, 0., 1e-6)),
                               trap.trap_force_cartesian_n((x, 0., 1e-6)))
    with pytest.raises(ValueError, match="equal x and y"):
        trap.trap_frequency_radial()


class CustomBeam(DeviceLaser):
    """Independent profile implementation; no consumer registers or recognizes it."""

    @property
    def intensity_peak_w_m2(self):
        return 2e6

    def intensity_w_m2(self, x, y, z):
        return self.intensity_cartesian_w_m2(x, y, z)

    def intensity_cartesian_w_m2(self, x, y, z):
        return self.intensity_peak_w_m2*np.exp(-(x*x+y*y+z*z)/1e-12)

    def intensity_gradient_cartesian_w_m3(self, x, y, z):
        intensity = self.intensity_cartesian_w_m2(x, y, z)
        return tuple(-2*axis/1e-12*intensity for axis in (x, y, z))

    @property
    def intensity_curvature_cartesian_m_inv2(self):
        return (2e12,)*3


def test_new_beam_profile_needs_no_tweezer_or_gui_branch():
    beam = CustomBeam(name="custom", wavelength_nm=1064, power_mw=1, polarization=0)
    test_cartesian_force_is_negative_potential_gradient(beam)
    test_harmonic_frequencies_match_potential_curvature(beam)
    trap = DeviceOpticalTweezer(RB87(), beam)
    assert trap.trap_frequency_radial() == trap.trap_frequency_x()
    from types import SimpleNamespace

    from xscript.application.gui.binding import ExperimentSnapshot
    from xscript.application.gui.recipes import ProfileSettings, run_tweezer_profile
    view = run_tweezer_profile(
        SimpleNamespace(raise_if_cancelled=lambda: None, report_progress=lambda value: None),
        ExperimentSnapshot(trap, ProfileSettings(num_samples=17)),
    )
    assert view.x.shape == view.series["Potential"].shape == (17,)
