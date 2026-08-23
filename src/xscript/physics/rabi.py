from dataclasses import dataclass

from xscript.constants import *
from xscript.convert import *

from xscript.devices import DeviceLaserGaussian, DeviceLaserFlatTop
from xscript.atoms import MatrixElement, AtomicLevel, AtomAlkali

from numpy import exp


# -- TODO

@dataclass(frozen=True)
class ResultRaman:
    omega_rad_s: float
    ac_shift_rad_s: float | None = None
    scattering_probability: float | None = None

    @property
    def omega_Hz(self) -> float:
        return convert_rad_s_to_hz(self.omega_rad_s)

    @property
    def ac_shift_Hz(self) -> float | None:
        if self.ac_shift_rad_s is None:
            return None
        return convert_rad_s_to_hz(self.ac_shift_rad_s)

    @property
    def pi_time_s(self) -> float:
        return PI / abs(self.omega_rad_s)



################################################### ###################################################
#                                       Single Photon Process                                         #
################################################### ###################################################
def rabi_frequency( matrix_element: MatrixElement, laser: DeviceLaserGaussian | DeviceLaserFlatTop ) -> tuple[float, float]:
    """ Compute single-photon Rabi frequency in Hz for a resonantly driven atom.\\
    Works for fine-structure mj transitions and hyperfine F,mF transitions,
    provided the matrix element is the full coupled dipole matrix element.
    """
    d_Cm                    = matrix_element.value_Cm
    E_v_m                   = laser.electric_field_amplitude_v_m
    omega_rad_s             = d_Cm * E_v_m  / HBAR
    return convert_rad_s_to_hz(omega_rad_s)


################################################### ###################################################
#                                       TWo Photon Process                                            #
################################################### ###################################################
def two_photon_rabi_frequency_simple( omega_1_rad_s: float, omega_2_rad_s: float, detuning_mhz: float ) -> tuple[float, float]:
    """Compute effective two-photon Rabi frequency.
    return frequency in rad_s and in Hz """
    detuning_rad_s   = convert_mhz_to_rad_s(detuning_mhz)
    omega_eff_rad_s  = omega_1_rad_s * omega_2_rad_s / (2 * detuning_rad_s)
    return convert_rad_s_to_hz(omega_eff_rad_s)



# ------------------------------------------------- 
# DONE
# - Raman Rabi frequency
# - AC Stark shift
# - 5P scattering probability

# TODO
# - laser linewidth
# - Doppler effects
# - polarization errors
# - blockade interactions


# IDEA 
#     validate inputs
#     get electric fields from laser_a and laser_b
#     get reduced J matrix element
#     loop over allowed excited F
#     loop over allowed mF
#     compute the four single-photon legs
#     accumulate: OmegaR  AC0  AC1 Pe
#     return RamanResult(
#         omega_rad_s=abs(OmegaR),
#         ac_shift_rad_s=AC0 - AC1,
#         scattering_probability=Gamma * pi_time * Pe )

# Goal
# large Raman Rabi frequency
# small π-pulse time
# small scattering probability
# small/manageable differential AC Stark shift
# reasonable laser power / beam area
def _validate_raman_inputs(
    laser_a: DeviceLaserGaussian | DeviceLaserFlatTop,
    laser_b: DeviceLaserGaussian | DeviceLaserFlatTop,
    initial: AtomicLevel,
    final: AtomicLevel,
    intermediate: AtomicLevel,
) -> None:
    if laser_a.q is None or laser_b.q is None:
        raise ValueError("Both Raman lasers need polarization q")

    if not initial.is_hyperfine_sublevel:
        raise ValueError("initial must be a hyperfine sublevel: AtomicLevel(..., f=..., mf=...)")

    if not final.is_hyperfine_sublevel:
        raise ValueError("final must be a hyperfine sublevel: AtomicLevel(..., f=..., mf=...)")

    if not intermediate.is_fine_manifold:
        raise ValueError("intermediate must be a fine-structure AtomicLevel: AtomicLevel(n, l, j)")


def raman_rabi_frequency(   
                            laser_a: DeviceLaserGaussian | DeviceLaserFlatTop,
                            laser_b: DeviceLaserGaussian | DeviceLaserFlatTop,
                            initial: AtomicLevel,
                            final:   AtomicLevel,
                            intermediate: AtomicLevel,
                            atom : AtomAlkali, 
                            detuning_hz: float      ) -> ResultRaman:
    """Compute Raman Rabi frequency, differential AC Stark shift,
    and spontaneous scattering probability via one fine-structure intermediate AtomicLevel.
    """

    _validate_raman_inputs(laser_a, laser_b, initial, final, intermediate)

    detuning_rad_s = convert_hz_to_rad_s(detuning_hz)

    ground = initial.level_fine_structure

    electric_a_v_m = laser_a.electric_field_amplitude_v_m
    electric_b_v_m = laser_b.electric_field_amplitude_v_m

    reduced_j_Cm            = atom.reduced_matrix_element_j_Cm(ground, intermediate)
    omega_ground_hfs_rad_s  = atom.j_half_hyperfine_splitting_rad_s(ground)

    gamma_s_inv = convert_lifetime_to_decay_rate_hz(atom.lifetime_s(intermediate))

    omega_raman_rad_s = 0.0
    ac_initial_rad_s = 0.0
    ac_final_rad_s = 0.0
    excited_population = 0.0

    # Sum over all hyperfine AtomicLevels inside the intermediate fine-structure manifold.
    for excited_manifold in intermediate.levels_f:
        hf_shift_hz         = atom.hyperfine_shift_hz(excited_manifold)
        excited_hfs_rad_s   = convert_hz_to_rad_s(hf_shift_hz)

        for excited in excited_manifold.levels_mf:
            omega_a_initial = atom.hyperfine_rabi_leg_rad_s(
                electric_a_v_m, reduced_j_Cm, initial, excited, laser_a.q
            )
            omega_a_final = atom.hyperfine_rabi_leg_rad_s(
                electric_a_v_m, reduced_j_Cm, final, excited, laser_a.q
            )
            omega_b_initial = atom.hyperfine_rabi_leg_rad_s(
                electric_b_v_m, reduced_j_Cm, initial, excited, laser_b.q
            )
            omega_b_final = atom.hyperfine_rabi_leg_rad_s(
                electric_b_v_m, reduced_j_Cm, final, excited, laser_b.q
            )

            delta = detuning_rad_s - excited_hfs_rad_s

            ac_final_rad_s += (
                omega_b_final**2 / (4 * delta)
                + omega_a_final**2 / (4 * (delta + omega_ground_hfs_rad_s))
            )

            ac_initial_rad_s += (
                omega_a_initial**2 / (4 * delta)
                + omega_b_initial**2 / (4 * (delta - omega_ground_hfs_rad_s))
            )

            omega_raman_rad_s += (
                omega_a_initial * omega_b_final / (2 * delta)
            )

            excited_population += (
                0.5 * omega_a_initial**2 / (2 * delta**2)
                + 0.5 * omega_b_final**2 / (2 * delta**2)
                + 0.5 * omega_a_final**2 / (2 * (delta + omega_ground_hfs_rad_s)**2)
                + 0.5 * omega_b_initial**2 / (2 * (delta - omega_ground_hfs_rad_s)**2)
            )

    omega_raman_rad_s = abs(omega_raman_rad_s)

    if omega_raman_rad_s == 0:
        raise ZeroDivisionError(
            "Raman Rabi frequency is zero; cannot compute pi-pulse time"
        )

    pi_time_s = PI / omega_raman_rad_s

    return ResultRaman(     omega_rad_s     = omega_raman_rad_s,
                            ac_shift_rad_s  = ac_initial_rad_s - ac_final_rad_s,
                scattering_probability=gamma_s_inv * pi_time_s * excited_population,
    )


# ################################################### ###################################################
# #                                          Physics Reports                                            #
# ################################################### ###################################################


# ------------------------------------------------- Rabi Report TODO Use RESULT
def report_rabi_frequency(name: str, frequency_Hz: float) -> None:
    """Print one Rabi frequency."""
    print(f"{name:<20} Ω/2π = {convert_hz_to_mhz(frequency_Hz): .3f} MHz")


def report_two_photon_rabi( frequency_eff_Hz: float, detuning_Hz: float) -> None:
    """Print effective two-photon Rabi frequency and pi-pulse time."""

    pi_pulse_time_s = 1 / (2 * frequency_eff_Hz)

    print("\n--- Two-Photon Rabi Frequency ---")
    print(f"Detuning Δ/2π       = {convert_hz_to_ghz(detuning_Hz): .3f} GHz")
    print(f"Effective Ω/2π      = {convert_hz_to_mhz(frequency_eff_Hz): .3f} MHz")
    print(f"π-pulse time        = {convert_s_to_us(pi_pulse_time_s): .3f} µs")



