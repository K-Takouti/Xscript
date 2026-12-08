from xscript.physics.units import *
from xscript.tools import report_value
from xscript.physics.atoms.species.rb85 import RB85
from xscript.physics.devices.laser import *
from xscript.physics.devices.optical_tweezer import *

# --- Atom
atom =  RB85()

# --- Lasers
laser = DeviceLaserGaussian(
    name="test gaussian",
    wavelength_nm=805.0,
    power_mw=10.0,
    waist_um=1.0,
    polarization=0,
)

laser_elliptical = DeviceLaserGaussianElliptical(
    name="test elliptical",
    wavelength_nm=850.0,
    power_mw=10.0,
    waist_x_um=1.0,
    waist_y_um=1.5,
    polarization=0,
)

# --- Dipol Traps
tweezer = DeviceOpticalTweezer(
    laser=laser,
    atom=RB85(),
)

tweezer_elliptical = DeviceOpticalTweezer(
    laser=laser_elliptical,
    atom=RB85(),
)

# --- Reporting
report_value(
    title       = "Gaussian",
    U_min       =   (tweezer.trap_potential_minimum_alkali_j()   , "J"      ),
    omega_r     =   (tweezer.trap_frequency_radial()             , "rad/s"  ),
    omega_z     =   (tweezer.trap_frequency_axial(), "rad/s"),
    force       =   (tweezer.trap_force_alkali_n( coordinates=(0.2e-6, 0.5e-6),) , "N"),
)

report_value(
    title   = "Elliptical",
    U_min   = (tweezer_elliptical.trap_potential_minimum_alkali_j(), "J"),
    omega_x = (tweezer_elliptical.trap_frequency_x(), "rad/s"),
    omega_y = (tweezer_elliptical.trap_frequency_y(), "rad/s"),
    omega_z = (tweezer_elliptical.trap_frequency_axial(), "rad/s"),
    force   = (tweezer_elliptical.trap_force_alkali_n(
            coordinates=(0.2e-6, 0.3e-6, 0.5e-6)),"N",),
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
        f"delta_nu={ convert_hz_to_khz(delta_nu_hz):+.6f} kHz"
    )

