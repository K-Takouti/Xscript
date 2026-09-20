from xscript.atoms.species.rb85 import RB85
from xscript.devices.device_laser import * 
from xscript.devices.device_optical_tweezer import * 

# Circular Gaussian
laser_gaussian = DeviceLaserGaussian(
    name="test gaussian",
    wavelength_nm=850.0,
    power_mw=10.0,
    waist_um=1.0,
    polarization=0,
)

tweezer_gaussian = DeviceOpticalTweezer(
    laser=laser_gaussian,
    atom=RB85(),
)

print("\nGaussian")
print("U_min [J]:", tweezer_gaussian.trap_potential_minimum_alkali_j())
print("omega_r [rad/s]:", tweezer_gaussian.trap_frequency_radial())
print("omega_z [rad/s]:", tweezer_gaussian.trap_frequency_axial())
print(
    "force [N]:",
    tweezer_gaussian.trap_force_alkali_n(
        coordinates=(0.2e-6, 0.5e-6),
    ),
)

# Elliptical Gaussian
laser_elliptical = DeviceLaserGaussianElliptical(
    name="test elliptical",
    wavelength_nm=850.0,
    power_mw=10.0,
    waist_x_um=1.0,
    waist_y_um=1.5,
    polarization=0,
)

tweezer_elliptical = DeviceOpticalTweezer(
    laser=laser_elliptical,
    atom=RB85(),
)

print("\nElliptical")
print("U_min [J]:", tweezer_elliptical.trap_potential_minimum_alkali_j())
print("omega_x [rad/s]:", tweezer_elliptical.trap_frequency_x())
print("omega_y [rad/s]:", tweezer_elliptical.trap_frequency_y())
print("omega_z [rad/s]:", tweezer_elliptical.trap_frequency_axial())
print(
    "force [N]:",
    tweezer_elliptical.trap_force_alkali_n(
        coordinates=(0.2e-6, 0.3e-6, 0.5e-6),
    ),
)




from xscript.tools import plot_