from dataclasses import dataclass
from numpy import sqrt


from xscript.constants import PI, C
from xscript.convert import convert_nm_to_rad

from .device_laser import DeviceLaserGaussian
from xscript.atoms.models import Atom
from xscript.tools.tools_math import math_check_negative,math_check_nonzero,math_check_positive


################################################### ###################################################
#                                           Optical Tweezer                                           #
################################################### ###################################################


@dataclass(frozen=True)
class DeviceOpticalTweezer:

    laser   : DeviceLaserGaussian
    atom    : Atom


    # ------------------------------------------------------ Classical - Alkali
    def trap_coefficient_alkali_j_m2_w(
        self,
        lambda_d1_f_nm: float,
        lambda_d2_f_nm: float,
        gamma_d1_rad_s: float,
        gamma_d2_rad_s: float,
        g_f: float | None = None,
        m_f: float | None = None,
    ):
        """Line-specific D1/D2 form derived from Grimm Eq. (19)."""

        if self.laser.q is None:
            raise ValueError("Polarization must be specified")
        
        if self.laser.q == 0:
            polarization_factor = 0.0
        else:
            if g_f is None or m_f is None:
                raise ValueError("g_f and m_f are required for circular polarization")

            polarization_factor = self.laser.q * g_f * m_f


        math_check_positive(lambda_d1_f_nm)
        math_check_positive(lambda_d2_f_nm)
        math_check_positive(gamma_d1_rad_s)
        math_check_positive(gamma_d2_rad_s)

        omega_d1 = convert_nm_to_rad(lambda_d1_f_nm)
        omega_d2 = convert_nm_to_rad(lambda_d2_f_nm)

        delta_d1 = self.laser.omega - omega_d1
        delta_d2 = self.laser.omega - omega_d2

        math_check_nonzero( delta_d1=delta_d1, delta_d2=delta_d2)


        d2_term = (
            gamma_d2_rad_s / omega_d2**3
            * (2.0 + polarization_factor)
            / delta_d2
        )

        d1_term = (
            gamma_d1_rad_s / omega_d1**3
            * (1.0 - polarization_factor)
            / delta_d1
        )

        return PI * C**2 / 2.0 * (d2_term + d1_term)


    def trap_potential_alkali(
        self,
        rho_m,
        z_m,
        lambda_d1_f_nm: float,
        lambda_d2_f_nm: float,
        gamma_d1_rad_s: float,
        gamma_d2_rad_s: float,
        g_f=0.0,
        m_f=0.0,
    ):
        coefficient = self.trap_coefficient_alkali_j_m2_w(
            lambda_d1_f_nm,
            lambda_d2_f_nm,
            gamma_d1_rad_s,
            gamma_d2_rad_s,
            g_f,
            m_f,
        )

        return coefficient * self.laser.intensity_w_m2(rho_m, z_m)


    def trap_force_alkali_n(
        self,
        rho_m,
        z_m,
        lambda_d1_f_nm: float,
        lambda_d2_f_nm: float,
        gamma_d1_rad_s: float,
        gamma_d2_rad_s: float,
        g_f=0.0,
        m_f=0.0,
    ):
        """Return (F_rho, F_z) in newtons."""

        coefficient = self.trap_coefficient_alkali_j_m2_w(
            lambda_d1_f_nm,
            lambda_d2_f_nm,
            gamma_d1_rad_s,
            gamma_d2_rad_s,
            g_f,
            m_f,
        )

        dI_drho, dI_dz = self.laser.intensity_gradient_cylindrical_w_m3(rho_m, z_m)

        force_rho_n = - coefficient * dI_drho
        force_z_n   = - coefficient * dI_dz

        return force_rho_n, force_z_n



    # ------------------------------------------------------ Trap Frequency - Appro
    def trap_frequency_radial(self, trap_depth_j) -> float:
        """Radial angular frequency for a stable red-detuned trap."""
        math_check_negative(trap_depth_j)
        return sqrt( 4.0 * abs(trap_depth_j) / (self.atom.mass_kg * self.laser.waist_m**2) )


    def trap_frequency_axial(self, trap_depth_j) -> float:
        """Axial angular frequency for a stable red-detuned trap."""
        math_check_negative(trap_depth_j)
        return sqrt( 2.0 * abs(trap_depth_j) / (self.atom.mass_kg  * self.laser.rayleigh_range_m**2) )

                    
 # --- OLD 

     # ------------------------------------------------------ Classical - Simple

  
    # def trap_coefficient_classical_j_m2_w(
    #     self,
    #     transition_wavelength_nm: float,
    #     gamma_rad_s: float,
    # ):
    #     """Return C such that U(rho,z) = C I(rho,z)."""

    #     math_check_positive(transition_wavelength_nm)
    #     math_check_positive(gamma_rad_s)

    #     omega_0 = convert_nm_to_rad(transition_wavelength_nm)
    #     detuning = self.laser.omega - omega_0

    #     math_check_nonzero(detuning=detuning)

    #     return (
    #         3.0 * pi * c**2
    #         / (2.0 * omega_0**3)
    #         * gamma_rad_s
    #         / detuning
    #     )


    # def trap_potential_classical(
    #     self,
    #     rho_m,
    #     z_m,
    #     transition_wavelength_nm: float,
    #     gamma_rad_s: float,
    # ):
    #     coefficient = self.trap_coefficient_classical_j_m2_w(
    #         transition_wavelength_nm,
    #         gamma_rad_s,
    #     ) 

    #     return coefficient * self.laser.intensity_w_m2(rho_m, z_m)


    # def trap_force_classical_n(
    #     self,
    #     rho_m,
    #     z_m,
    #     transition_wavelength_nm: float,
    #     gamma_rad_s: float,
    # ):
    #     """Return (F_rho, F_z) in newtons."""

    #     coefficient = self.trap_coefficient_classical_j_m2_w(
    #         transition_wavelength_nm,
    #         gamma_rad_s,
    #     )

    #     dI_drho, dI_dz  =  self.laser.intensity_gradient_cylindrical_w_m3(rho_m, z_m)

    #     force_rho_n     = - coefficient * dI_drho
    #     force_z_n       = - coefficient * dI_dz

    #     return force_rho_n, force_z_n