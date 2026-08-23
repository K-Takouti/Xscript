from dataclasses import dataclass

from xscript.constants import *
from xscript.convert import *

from xscript.tools import math_check_positive
from xscript.devices import DeviceLaserGaussian, DeviceLaserFlatTop

from numpy import exp


 # --- Define results 
@dataclass(frozen=True)
class ResultScattering:
    rate_hz: float
    photons: float
    probability: float
    phy_saturation_parameter: float



################################################### ###################################################
#                                             Scattering                                              #
################################################### ###################################################


def phy_saturation_parameter(   intensity_w_m2: float,
                            saturation_intensity_mw_cm2: float ) -> float:
    ''' Computes the saturation parameter s = I_laser / I_sat 
            - s << 1   weak drive
            - s ≈ 1    around saturation
            - s >> 1   strongly saturated 
    '''
    math_check_positive(intensity_w_m2 , saturation_intensity_mw_cm2 )
    return intensity_w_m2 / convert_mw_cm2_to_w_m2(saturation_intensity_mw_cm2)


def scatter_rate_hz(    intensity_w_m2: float, 
                                        detuning_hz: float,
                                        gamma_hz: float, 
                                        saturation_intensity_mw_cm2: float ) -> float:
    """
    Steady-state two-level photon scattering rate in Hz:

        - scattering rate = decay rate x steady-state excited population
        - R_sc = Gamma/2 * [ s / (1 + s + 4(Delta/Gamma)^2) ]
    """
    math_check_positive(gamma_hz)
    s = phy_saturation_parameter(intensity_w_m2, saturation_intensity_mw_cm2)
    return PI * gamma_hz * s / ( 1.0 + s + 4.0 * (detuning_hz / gamma_hz) ** 2)



def scatter_result(  laser: DeviceLaserFlatTop | DeviceLaserGaussian, 
                        pulse_time_s: float,
                        detuning_hz: float, 
                        gamma_hz: float,
                        saturation_intensity_mw_cm2: float  ) -> ResultScattering:
    """Estimate scattered photons using a constant steady-state rate.\\
    Probability = probability to scatter at least one photon.

        NOTE : Poisson statistics for a constant scattering rate.
            - N_phtons : expected number of scattered photons
            - 1 - exp(-N_photons) pobability of at least one scatterd
    """

    math_check_positive(pulse_time_s)

    s       = phy_saturation_parameter( laser.peak_intensity_w_m2, 
                                        saturation_intensity_mw_cm2 )
    
    rate_hz = scatter_rate_hz(   laser.peak_intensity_w_m2, 
                                        detuning_hz, 
                                        gamma_hz, 
                                        saturation_intensity_mw_cm2)

    N_photons = rate_hz * pulse_time_s
    probability_at_least_one = 1.0 - exp(-N_photons)

    return ResultScattering(    rate_hz              = rate_hz,
                                photons              = N_photons,
                                probability          = probability_at_least_one,
                                phy_saturation_parameter = s 
        )





# ################################################### ###################################################
# #                                          Physics Reports                                            #
# ################################################### ###################################################

# ------------------------------------------------- Rabi Report TODO Use RESULT CONFIG
def report_scattering(res : ResultScattering) -> None:
    
    print("\n--- Push-out scattering estimate ---")
    print(f"Saturation parameter s = {res.phy_saturation_parameter:.3f}  "
        f"(laser intensity divided by saturation intensity; s >> 1 means saturated)")

    print(f"Scattering rate R_sc   = {res.rate_hz / 1e6:.3f} MHz  "
        f"(average number of photons scattered per microsecond)")

    print(f"Scattered photons Nγ   = {res.photons:.3f}  "
        f"(expected number of photons scattered during the pulse)")

    print(f"Scatter probability P  = {res.probability:.6f}  "
        f"(probability to scatter at least one photon, not full push-out probability)")


