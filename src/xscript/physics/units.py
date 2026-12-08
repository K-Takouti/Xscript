from xscript.physics.constants import *


# ------------------------------------------------- Energy
def convert_j_to_ev(energy_J: float) -> float:
    """Convert energy from J to eV."""
    return energy_J / ELEMENTARY_CHARGE

def convert_ev_to_j(energy_eV: float) -> float:
    """Convert energy from eV to J."""
    return energy_eV * ELEMENTARY_CHARGE

def convert_j_to_hz(energy_J: float) -> float:
    """Convert energy from J to frequency in Hz."""
    return energy_J / H

def convert_hz_to_j(frequency_Hz: float) -> float:
    """Convert frequency in Hz to energy in J."""
    return H * frequency_Hz

def convert_j_to_mu_k(energy_j: float) -> float:
    ''' Convert energy from joule to micro Kelvin'''
    return energy_j/ K_B * 1e6

def convert_mu_k_to_j(temperature_mu_k: float) -> float:
    ''' Convert energy from joule to µK'''
    return temperature_mu_k * K_B * 1e-6  

def convert_ev_to_hz(energy_eV: float) -> float:
    """Convert energy from eV to frequency in Hz."""
    return energy_eV * ELEMENTARY_CHARGE / H

def convert_hz_to_ev(frequency_Hz: float) -> float:
    """Convert frequency in Hz to energy in eV."""
    return convert_j_to_ev(convert_hz_to_j(frequency_Hz))

def convert_ev_to_mhz(energy_eV: float) -> float:
    """Convert energy from eV to frequency in Hz."""
    return convert_hz_to_mhz(convert_ev_to_hz(energy_eV))

# ------------------------------------------------- Wavelength
def convert_nm_to_m(wavelength_nm: float) -> float:
    """Convert wavelength from nm to m."""
    return wavelength_nm * 1e-9

def convert_m_to_nm(wavelength_m: float) -> float:
    """Convert wavelength from m to nm."""
    return wavelength_m * 1e9

def convert_um_to_m(length_um: float) -> float:
    """Convert length from µm to m."""
    return length_um * 1e-6

def convert_m_to_um(length_m: float) -> float:
    """Convert length from m to µm."""
    return length_m * 1e6

def convert_m_to_hz(wavelength_m: float) -> float:
    """Convert wavelength in m to frequency in Hz."""
    return C / wavelength_m

def convert_hz_to_m(frequency_Hz: float) -> float:
    """Convert frequency in Hz to wavelength in m."""
    return C / frequency_Hz

def convert_nm_to_hz(wavelength_nm: float) -> float:
    # """Convert wavelength in nm to frequency in Hz."""
    return C /  convert_nm_to_m(wavelength_nm)

def convert_hz_to_nm(frequency_Hz: float) -> float:
    """Convert frequency in Hz to wavelength in nm."""
    return  convert_m_to_nm (convert_hz_to_m(frequency_Hz))

def convert_nm_to_rad_s(wavelength_nm: float) -> float:
    """Convert wavelength in nm to frequency in rad/s."""
    return 2 * PI * C / convert_nm_to_m(wavelength_nm)


# -------------------------------------------------  Frequency / Angular 
def convert_hz_to_khz(frequency_Hz: float) -> float:
    """Convert frequency from Hz to KHz."""
    return frequency_Hz / 1e3

def convert_khz_to_hz(frequency_MHz: float) -> float:
    """Convert frequency from KHz to Hz."""
    return frequency_MHz * 1e3

def convert_hz_to_mhz(frequency_Hz: float) -> float:
    """Convert frequency from Hz to MHz."""
    return frequency_Hz / 1e6

def convert_mhz_to_hz(frequency_MHz: float) -> float:
    """Convert frequency from MHz to Hz."""
    return frequency_MHz * 1e6

def convert_hz_to_ghz(frequency_Hz: float) -> float:
    """Convert frequency from Hz to GHz."""
    return frequency_Hz / 1e9

def convert_ghz_to_hz(frequency_GHz: float) -> float:
    """Convert frequency from GHz to Hz."""
    return frequency_GHz * 1e9

def convert_ghz_to_nm(frequency_GHz: float) -> float:
    """Convert frequency from GHz to Hz."""
    return convert_hz_to_nm(convert_ghz_to_hz(frequency_GHz))

def convert_hz_to_thz(frequency_Hz: float) -> float:
    """Convert frequency from Hz to THz."""
    return frequency_Hz / 1e12

def convert_thz_to_hz(frequency_GHz: float) -> float:
    """Convert frequency from THz to Hz."""
    return frequency_GHz * 1e12

def convert_hz_to_rad_s(frequency_Hz: float) -> float:
    """Convert frequency in Hz to angular frequency in rad/s."""
    return 2 * PI * frequency_Hz

def convert_rad_s_to_hz(omega_rad_s: float) -> float:
    """Convert angular frequency in rad/s to frequency in Hz."""
    return omega_rad_s / (2 * PI)

def convert_mhz_to_rad_s(frequency_MHz : float) -> float:
    """Convert frequency in MHz to angular frequency in rad/s."""
    return convert_hz_to_rad_s(convert_mhz_to_hz(frequency_MHz))

def convert_mhz_to_nm(frequency_MHz : float) -> float:
    """Convert frequency in MHz to nano Meter"""
    return convert_hz_to_nm(convert_mhz_to_hz(frequency_MHz))



# ------------------------------------------------- Time
def convert_s_to_us(time_s: float) -> float:
    """Convert time from s to µs."""
    return time_s * 1e6

def convert_us_to_s(time_us: float) -> float:
    """Convert time from µs to s."""
    return time_us * 1e-6

def convert_lifetime_to_decay_rate_hz(lifetime_s: float) -> float:
    """Convert lifetime in s to decay rate in Hz."""
    return 1 / lifetime_s

def convert_decay_rate_hz_to_lifetime(decay_rate_Hz: float) -> float:
    """Convert decay rate in Hz to lifetime in s."""
    return 1 / decay_rate_Hz

# ------------------------------------------------- Laser Units
def convert_mw_to_w(power_mW: float) -> float:
    """Convert power from mW to W."""
    return power_mW * 1e-3

def convert_w_to_mw(power_W: float) -> float:
    """Convert power from W to mW."""
    return power_W * 1e3

def convert_mw_cm2_to_w_m2(intensity_mw_cm2: float) -> float:
    """Convert intensity from mW/cm² to W/m²."""
    return intensity_mw_cm2 * 10.0

def convert_w_m2_to_mw_cm2(intensity_w_m2: float) -> float:
    """Convert intensity from W/m² to mW/cm²."""
    return intensity_w_m2 / 10.0


# ------------------------------------------------- Magnetic Field
def convert_ut_to_gauss(field_uT: float) -> float:
    """Convert magnetic field from microtesla (µT) to gauss (G)."""
    return field_uT * 0.01


def convert_gauss_to_ut(field_G: float) -> float:
    """Convert magnetic field from gauss (G) to microtesla (µT)."""
    return field_G * 100