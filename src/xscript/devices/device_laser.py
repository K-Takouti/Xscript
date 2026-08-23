from abc import ABC, abstractmethod
from dataclasses import dataclass
import numpy as np 

from xscript.constants import C, EPSILON_0, PI
from xscript.convert import convert_um_to_m, convert_nm_to_hz, convert_nm_to_m
from xscript.tools.tools_math import math_check_positive



################################################### ###################################################
#                                              Base Laser                                             #
################################################### ###################################################


@dataclass(frozen=True)
class DeviceLaser(ABC):
    ''' Abstract Dataclass representing a Laser'''

    name            : str
    wavelength_nm   : float
    power_mw        : float
    polarization    : int | None = None

    def __post_init__(self):
        math_check_positive(
            wavelength_nm = self.wavelength_nm,
            power_mw      = self.power_mw
        )
        if self.polarization is not None and self.polarization not in {-1, 0, 1}:
            raise ValueError("polarization must be -1 for sigma-, 0 for pi, or +1 for sigma+")

    # --- Wavelength and Freq
    @property
    def wavelength_m(self) -> float:
        ''' Returns the wavelength in meters'''
        return convert_nm_to_m(self.wavelength_nm)

    @property
    def omega(self) -> float:
        ''' Returns the angular frequency omega = 2.Pi.f '''
        return  2 * PI * C / self.wavelength_m 

    
    @property
    def frequency_hz(self) -> float:
        ''' Returns the frequency in Hz '''
        return convert_nm_to_hz(self.wavelength_nm)

    
    # --- Other Stuff
    @property
    def power_w(self) -> float:
        ''' Returns the power in Watt'''
        return self.power_mw * 1e-3

    @property
    def q(self) -> int | None:
        ''' Returns the polarization'''
        return self.polarization

    @property
    def electric_field_amplitude_v_m(self) -> float:
        return np.sqrt(2 * self.peak_intensity_w_m2 / (C * EPSILON_0))

    @property
    @abstractmethod
    def peak_intensity_w_m2(self) -> float:
        pass




################################################### ###################################################
#                                               Gaussian                                              #
################################################### ###################################################

@dataclass(frozen=True)
class DeviceLaserGaussian(DeviceLaser):

    waist_um: float = 1.0

    def __post_init__(self):
        super().__post_init__()
        math_check_positive(self.waist_um )

    @property
    def waist_m(self) -> float:
        return  convert_um_to_m(self.waist_um)

    @property
    def peak_intensity_w_m2(self) -> float:
        return 2 * self.power_w / ( PI * self.waist_m**2)

    @property
    def rayleigh_range_m(self) -> float :
        return PI*self.waist_m**2/ self.wavelength_m

    def beam_radius_m(self, z_m):
        """Return the Gaussian beam radius w(z)."""
        return self.waist_m * np.sqrt( 1 + (z_m / self.rayleigh_range_m) ** 2 )

    # ------------------------------------------------------  Intensity 
    def intensity_w_m2(self, rho_m, z_m):
        """Return Gaussian-beam intensity I(rho,z) in W/m²."""
        w_z = self.beam_radius_m(z_m)

        return 2 * self.power_w / (PI * w_z**2) * np.exp(-2 * rho_m**2 / w_z**2)

    def intensity_radial_w_m2(self, rho_m):
        """Return I(rho,z=0) in W/m²."""
        return self.intensity_w_m2(rho_m = rho_m, z_m=0.0)

    def intensity_axial_w_m2(self, z_m):
        """Return I(rho=0,z) in W/m²."""
        return self.intensity_w_m2(rho_m = 0, z_m = z_m)

    def intensity_gradient_cylindrical_w_m3(self, rho_m, z_m):
        """Return (dI/drho, dI/dz) in W/m³."""

        w_z         = self.beam_radius_m(z_m)
        z_r         = self.rayleigh_range_m
        intensity   = self.intensity_w_m2(rho_m, z_m)

        dI_drho = (
            -4.0 * rho_m / w_z**2
            * intensity
        )

        dI_dz = (
            2.0 * z_m / (z_r**2 + z_m**2)
            * (2.0 * rho_m**2 / w_z**2 - 1.0)
            * intensity
        )

        return dI_drho, dI_dz


    # --- Itemsity Harmonic Approx 

    def intensity_harmonic_approx_w_m2(self, rho_m , z_m):
        """
        Return the second-order Gaussian intensity approximation near the focus.

        Valid for rho << waist and |z| << Rayleigh range.
        """
        return (
            self.peak_intensity_w_m2 
            * ( 1   -  (2 * rho_m ** 2 / self.waist_m**2 )
                    -  ( z_m **2  / self.rayleigh_range_m**2)
                ))


################################################### ###################################################
#                                               Flat Top                                              #
################################################### ###################################################

@dataclass(frozen=True)
class DeviceLaserFlatTop(DeviceLaser):
    area_um2        : float        = 1.0
    uniformity      : float | None = None
    side_length_um  : float | None = None

    def __post_init__(self):
        super().__post_init__()
        math_check_positive(
            area_um2    =   self.area_um2   ,
            )

    @property
    def area_m2(self) -> float:
        return self.area_um2 * 1e-12

    @property
    def peak_intensity_w_m2(self) -> float:
        return self.power_w / self.area_m2
    




################################################### ###################################################
#                                            Laser Reports                                            #
################################################### ###################################################

# ------------------------------------------------- Laser
def _polarization_label(q: int | None) -> str:
    if q == +1:
        return "σ+ circular polarization (q = +1)"
    if q == -1:
        return "σ- circular polarization (q = -1)"
    if q == 0:
        return "π linear polarization (q = 0)"
    return "not specified"


def report_laser(laser: DeviceLaser) -> None:
    """Print a detailed laser configuration report."""

    print("\n--- Laser Configuration ---")
    print(f"Name:              {laser.name}")
    print(f"Type:              {type(laser).__name__}")
    print(f"Wavelength:        {laser.wavelength_nm:.6f} nm")
    print(f"Omega :            {laser.omega:.6f} rad^(-1)")
    print(f"Power:             {laser.power_mw:.6f} mW")
    print(f"Polarization:      {_polarization_label(laser.polarization)}")

    if isinstance(laser, DeviceLaserGaussian):
        print(f"Beam profile:      Gaussian")
        print(f"Waist w0:          {laser.waist_um:.6f} µm")
        print(f"Intensity formula: I0 = 2P / (π w0²)")

    elif isinstance(laser, DeviceLaserFlatTop):
        print(f"Beam profile:      Flat-top")
        print(f"Area:              {laser.area_um2:.6f} µm²")
        print(f"Intensity formula: I = P / A")

    else:
        print(f"Beam profile:      unknown DeviceLaser subclass")

    # print(f"Power SI:          {laser.power_w:.6e} W")
    # print(f"Wavelength SI:     {laser.wavelength_m:.6e} m")
    print(f"Intensity:         {laser.peak_intensity_w_m2:.6e} W/m²")
    # print(f"Electric field E0: {laser.electric_field_amplitude_v_m:.6e} V/m")