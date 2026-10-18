from xscript.atoms.species.rb85 import RB85
from xscript.devices.device_laser import * 
from xscript.devices.device_optical_tweezer import * 

atom =  RB85()

# Circular Gaussian
laser = DeviceLaserGaussian(
    name="test gaussian",
    wavelength_nm=805.0,
    power_mw=10.0,
    waist_um=1.0,
    polarization=0,
)

tweezer = DeviceOpticalTweezer(
    laser=laser,
    atom=RB85(),
)




print("\nGaussian")
print("U_min [J]:", tweezer.trap_potential_minimum_alkali_j())
print("omega_r [rad/s]:", tweezer.trap_frequency_radial())
print("omega_z [rad/s]:", tweezer.trap_frequency_axial())
print(
    "force [N]:",
    tweezer.trap_force_alkali_n(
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



# ============================================================
# HYPERFINE-RESOLVED LIGHT SHIFT AT THE TRAP CENTER
# ============================================================

print("\nTweezer peak intensity:")
print(f"I0 = {laser.intensity_peak_w_m2:.6e} W/m^2")

print("\nDifferential F=2 -> F=3 light shifts at the focus:")

for mf in (-2, -1, 0, +1, +2):
    u_f2_j = tweezer.light_shift_hyperfine_focus_j(
        f=2,
        m_f=mf,
    )

    u_f3_j = tweezer.light_shift_hyperfine_focus_j(
        f=3,
        m_f=mf,
    )

    delta_nu_hz = tweezer.differential_hyperfine_light_shift_focus_hz(
        f_lower=2,
        f_upper=3,
        m_f=mf,
    )

    print(
        f"mF={mf:+d}: "
        f"U(F=2)={u_f2_j:.6e} J, "
        f"U(F=3)={u_f3_j:.6e} J, "
        f"delta_nu={delta_nu_hz / 1e3:+.6f} kHz"
    )

