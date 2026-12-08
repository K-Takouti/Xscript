from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from xscript.physics.constants import C, EPSILON_0, PI
from xscript.physics.units import convert_um_to_m, convert_nm_to_hz, convert_nm_to_m
from xscript.tools.tools_math import math_check_positive


# --------------------------------------------------
# Base Laser
# --------------------------------------------------

@dataclass(init=False)
class DeviceLaser(ABC):
    """Abstract dataclass representing a laser."""

    name: str
    wavelength_nm: float = field(metadata={"label": "Wavelength", "unit": "nm"})
    power_mw: float = field(metadata={"label": "Power", "unit": "mW"})
    polarization: Optional[int] = None

    def __init__(
        self,
        *,
        name: str,
        wavelength_nm: float,
        power_mw: float,
        polarization: Optional[int] = None,
    ):
        self.name = name
        self.wavelength_nm = wavelength_nm
        self.power_mw = power_mw
        self.polarization = polarization
        self.__post_init__()

    def __post_init__(self):
        math_check_positive(
            wavelength_nm=self.wavelength_nm,
            power_mw=self.power_mw,
        )
        if (
            self.polarization is not None
            and self.polarization not in {-1, 0, 1}
        ):
            raise ValueError(
                "polarization must be -1 for sigma-, 0 for pi, or +1 for sigma+"
            )

    @property
    def wavelength_m(self) -> float:
        """Return the wavelength in meters."""
        return convert_nm_to_m(self.wavelength_nm)

    @property
    def omega(self) -> float:
        """Return the angular frequency in rad/s."""
        return 2 * PI * C / self.wavelength_m

    @property
    def frequency_hz(self) -> float:
        """Return the frequency in Hz."""
        return convert_nm_to_hz(self.wavelength_nm)

    @property
    def power_w(self) -> float:
        """Return the power in watts."""
        return self.power_mw * 1e-3

    @property
    def q(self) -> Optional[int]:
        """Return the polarization."""
        return self.polarization

    @property
    def electric_field_amplitude_v_m(self) -> float:
        """Return the peak electric-field amplitude in V/m."""
        return np.sqrt(2 * self.intensity_peak_w_m2 / (C * EPSILON_0))

    @property
    @abstractmethod
    def intensity_peak_w_m2(self) -> float:
        ...

    @abstractmethod
    def intensity_w_m2(self, *args: float, **kwargs: float) -> float:
        """Return the intensity at the supplied coordinates."""
        ...

    def intensity_cartesian_w_m2(self, x_m, y_m, z_m):
        """Intensity in beam-frame Cartesian coordinates, with the focus at (0,0,0).

        Coordinates may be broadcastable arrays. Profiles used in composed
        spatial calculations implement this interface; legacy native-coordinate
        methods remain available separately.
        """
        raise NotImplementedError(f"{type(self).__name__} has no Cartesian intensity profile")

    def intensity_gradient_cartesian_w_m3(self, x_m, y_m, z_m):
        """Return (dI/dx, dI/dy, dI/dz), each broadcastable to the coordinates."""
        raise NotImplementedError(f"{type(self).__name__} has no Cartesian intensity gradient")

    @property
    def intensity_curvature_cartesian_m_inv2(self) -> tuple[float, float, float]:
        """Return -diag(Hessian(I))/I(0) at a stationary focus in principal axes.

        Smooth profiles can provide this capability for a harmonic trap
        approximation. Profiles with undefined curvature need not implement it.
        """
        raise NotImplementedError(f"{type(self).__name__} has no focus-curvature model")


# --------------------------------------------------
# Gaussian
# --------------------------------------------------

@dataclass(init=False)
class DeviceLaserGaussian(DeviceLaser):

    waist_um: float = field(default=1.0, metadata={"label": "Beam waist", "unit": "µm"})

    def __init__(
        self,
        waist_um: float = 1.0,
        *,
        name: str,
        wavelength_nm: float,
        power_mw: float,
        polarization: Optional[int] = None,
    ):
        self.waist_um = waist_um
        super().__init__(
            name=name,
            wavelength_nm=wavelength_nm,
            power_mw=power_mw,
            polarization=polarization,
        )

    def __post_init__(self):
        super().__post_init__()
        math_check_positive(self.waist_um)

    @property
    def waist_m(self) -> float:
        return convert_um_to_m(self.waist_um)

    @property
    def rayleigh_range_m(self) -> float:
        """Return the Rayleigh range in a medium with refractive index n."""
        return PI * self.waist_m**2 / self.wavelength_m

    def beam_radius_m(self, z_m):
        """Return the Gaussian beam radius w(z)."""
        return self.waist_m * np.sqrt(
            1 + (z_m / self.rayleigh_range_m) ** 2
        )

    # --- Intensity
    @property
    def intensity_peak_w_m2(self) -> float:
        """Return the intensity at rho = z = 0."""
        return 2 * self.power_w / (PI * self.waist_m**2)

    def intensity_w_m2(self, rho_m, z_m):
        """Return Gaussian-beam intensity I(rho,z) in W/m²."""
        w_z = self.beam_radius_m(z_m)
        return (
            2 * self.power_w / (PI * w_z**2)
            * np.exp(-2 * rho_m**2 / w_z**2)
        )

    def intensity_cartesian_w_m2(self, x_m, y_m, z_m):
        return self.intensity_w_m2(np.hypot(x_m, y_m), z_m)

    def intensity_gradient_cartesian_w_m3(self, x_m, y_m, z_m):
        intensity = self.intensity_cartesian_w_m2(x_m, y_m, z_m)
        width_squared = self.beam_radius_m(z_m)**2
        radius_squared = np.asarray(x_m)**2 + np.asarray(y_m)**2
        return (
            -4 * np.asarray(x_m) / width_squared * intensity,
            -4 * np.asarray(y_m) / width_squared * intensity,
            2 * np.asarray(z_m) / (self.rayleigh_range_m**2 + np.asarray(z_m)**2)
            * (2 * radius_squared / width_squared - 1) * intensity,
        )

    @property
    def intensity_curvature_cartesian_m_inv2(self):
        return 4 / self.waist_m**2, 4 / self.waist_m**2, 2 / self.rayleigh_range_m**2

    def intensity_radial_w_m2(self, rho_m):
        """Return I(rho,z=0) in W/m²."""
        return self.intensity_w_m2(rho_m=rho_m, z_m=0.0)

    def intensity_axial_w_m2(self, z_m):
        """Return I(rho=0,z) in W/m²."""
        return self.intensity_w_m2(rho_m=0, z_m=z_m)

    # --- Intensity gradient
    def intensity_gradient_cylindrical_w_m3(self, rho_m, z_m):
        """Return (dI/drho, dI/dz) in W/m³."""

        w_z = self.beam_radius_m(z_m)
        z_r = self.rayleigh_range_m
        intensity = self.intensity_w_m2(rho_m, z_m)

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

    # --- Intensity approximation
    def intensity_harmonic_approx_w_m2(self, rho_m, z_m):
        """
        Return the second-order Gaussian intensity approximation near the focus.

        Valid for rho << waist and |z| << Rayleigh range.
        """
        return self.intensity_peak_w_m2 * (
            1
            - 2 * rho_m**2 / self.waist_m**2
            - z_m**2 / self.rayleigh_range_m**2
        )


# --------------------------------------------------
# Elliptical Gaussian
# --------------------------------------------------

@dataclass(init=False)
class DeviceLaserGaussianElliptical(DeviceLaser):
    """Elliptical Gaussian beam with coincident x- and y-waists at z = 0."""

    waist_x_um: float = field(metadata={"label": "X beam waist", "unit": "µm"})
    waist_y_um: float = field(metadata={"label": "Y beam waist", "unit": "µm"})

    def __init__(
        self,
        *,
        name: str,
        wavelength_nm: float,
        power_mw: float,
        polarization: Optional[int] = None,
        waist_x_um: float,
        waist_y_um: float,
    ):
        self.waist_x_um = waist_x_um
        self.waist_y_um = waist_y_um
        super().__init__(
            name=name,
            wavelength_nm=wavelength_nm,
            power_mw=power_mw,
            polarization=polarization,
        )

    def __post_init__(self):
        super().__post_init__()
        math_check_positive(self.waist_x_um)
        math_check_positive(self.waist_y_um)

    # --- Waist
    @property
    def waist_x_m(self) -> float:
        return convert_um_to_m(self.waist_x_um)

    @property
    def waist_y_m(self) -> float:
        return convert_um_to_m(self.waist_y_um)

    # --- Rayleigh range
    @property
    def rayleigh_range_x_m(self) -> float:
        return PI * self.waist_x_m**2 / self.wavelength_m

    @property
    def rayleigh_range_y_m(self) -> float:
        return PI * self.waist_y_m**2 / self.wavelength_m

    # --- Beam radius
    def beam_radius_x_m(self, z_m):
        """Return the Gaussian beam radius along x at position z."""
        return self.waist_x_m * np.sqrt(
            1.0 + (z_m / self.rayleigh_range_x_m) ** 2
        )

    def beam_radius_y_m(self, z_m):
        """Return the Gaussian beam radius along y at position z."""
        return self.waist_y_m * np.sqrt(
            1.0 + (z_m / self.rayleigh_range_y_m) ** 2
        )

    # --- Intensity
    @property
    def intensity_peak_w_m2(self) -> float:
        """Return the intensity at x = y = z = 0."""
        return 2.0 * self.power_w / (PI * self.waist_x_m * self.waist_y_m)

    def intensity_w_m2(self, x_m, y_m, z_m):
        """Return the beam intensity I(x,y,z) in W/m²."""
        w_x = self.beam_radius_x_m(z_m)
        w_y = self.beam_radius_y_m(z_m)

        return (
            2.0 * self.power_w
            / (PI * w_x * w_y)
            * np.exp(
                -2.0 * x_m**2 / w_x**2
                -2.0 * y_m**2 / w_y**2
            )
        )

    def intensity_cartesian_w_m2(self, x_m, y_m, z_m):
        return self.intensity_w_m2(x_m, y_m, z_m)

    @property
    def intensity_curvature_cartesian_m_inv2(self):
        return (
            4 / self.waist_x_m**2, 4 / self.waist_y_m**2,
            1 / self.rayleigh_range_x_m**2 + 1 / self.rayleigh_range_y_m**2,
        )

    def intensity_transverse_w_m2(self, x_m, y_m):
        """Return I(x,y,z=0) in W/m²."""
        return self.intensity_w_m2(
            x_m=x_m,
            y_m=y_m,
            z_m=0.0,
        )

    def intensity_x_w_m2(self, x_m):
        """Return I(x,y=0,z=0) in W/m²."""
        return self.intensity_w_m2(
            x_m=x_m,
            y_m=0.0,
            z_m=0.0,
        )

    def intensity_y_w_m2(self, y_m):
        """Return I(x=0,y,z=0) in W/m²."""
        return self.intensity_w_m2(
            x_m=0.0,
            y_m=y_m,
            z_m=0.0,
        )

    def intensity_axial_w_m2(self, z_m):
        """Return I(x=0,y=0,z) in W/m²."""
        return self.intensity_w_m2(
            x_m=0.0,
            y_m=0.0,
            z_m=z_m,
        )

    # --- Gradient
    def intensity_gradient_cartesian_w_m3(self, x_m, y_m, z_m):
        """Return (dI/dx, dI/dy, dI/dz) in W/m³."""
        w_x = self.beam_radius_x_m(z_m)
        w_y = self.beam_radius_y_m(z_m)

        z_rx = self.rayleigh_range_x_m
        z_ry = self.rayleigh_range_y_m

        intensity = self.intensity_w_m2(x_m=x_m, y_m=y_m, z_m=z_m)

        dI_dx = -4.0 * x_m / w_x**2 * intensity
        dI_dy = -4.0 * y_m / w_y**2 * intensity

        x_contribution = (
            z_m / (z_rx**2 + z_m**2)
            * (4.0 * x_m**2 / w_x**2 - 1.0)
        )

        y_contribution = (
            z_m / (z_ry**2 + z_m**2)
            * (4.0 * y_m**2 / w_y**2 - 1.0)
        )

        dI_dz = (
            x_contribution + y_contribution
        ) * intensity

        return dI_dx, dI_dy, dI_dz

    # --- Harmonic approximation
    def intensity_harmonic_approx_w_m2(self, x_m, y_m, z_m):
        """
        Return the second-order intensity approximation near the focus.

        Valid for:
            |x| << waist_x
            |y| << waist_y
            |z| << both Rayleigh ranges
        """
        axial_coefficient = 0.5 * (
            1.0 / self.rayleigh_range_x_m**2
            + 1.0 / self.rayleigh_range_y_m**2
        )

        return self.intensity_peak_w_m2 * (
            1.0
            - 2.0 * x_m**2 / self.waist_x_m**2
            - 2.0 * y_m**2 / self.waist_y_m**2
            - axial_coefficient * z_m**2
        )


# --------------------------------------------------
# Flat Top
# --------------------------------------------------

@dataclass(init=False)
class DeviceLaserFlatTop(DeviceLaser):

    area_um2: float = 1.0
    uniformity: Optional[float] = None
    side_length_um: Optional[float] = None

    def __init__(
        self,
        area_um2: float = 1.0,
        uniformity: Optional[float] = None,
        side_length_um: Optional[float] = None,
        *,
        name: str,
        wavelength_nm: float,
        power_mw: float,
        polarization: Optional[int] = None,
    ):
        self.area_um2 = area_um2
        self.uniformity = uniformity
        self.side_length_um = side_length_um
        super().__init__(
            name=name,
            wavelength_nm=wavelength_nm,
            power_mw=power_mw,
            polarization=polarization,
        )

    def __post_init__(self):
        super().__post_init__()
        math_check_positive(area_um2=self.area_um2)

    @property
    def area_m2(self) -> float:
        return self.area_um2 * 1e-12

    @property
    def intensity_peak_w_m2(self) -> float:
        return self.power_w / self.area_m2

    def intensity_w_m2(self, *args: float, **kwargs: float) -> float:
        """Return the uniform flat-top intensity in W/m²."""
        return self.intensity_peak_w_m2


# --------------------------------------------------
# Laser Reports
# --------------------------------------------------

def _polarization_label(q: Optional[int]) -> str:
    if q == +1:
        return "σ+ circular polarization (q = +1)"
    if q == -1:
        return "σ- circular polarization (q = -1)"
    if q == 0:
        return "π linear polarization (q = 0)"
    return "not specified"


def laser_report(laser: DeviceLaser) -> None:
    """Print a detailed laser configuration report."""

    print("\n--- Laser Configuration ---")
    print(f"Name:              {laser.name}")
    print(f"Type:              {type(laser).__name__}")
    print(f"Wavelength:        {laser.wavelength_nm:.6f} nm")
    print(f"Omega :            {laser.omega:.6f} rad/s")
    print(f"Power:             {laser.power_mw:.6f} mW")
    print(f"Polarization:      {_polarization_label(laser.polarization)}")

    if isinstance(laser, DeviceLaserGaussian):
        print("Beam profile:      Gaussian")
        print(f"Waist w0:          {laser.waist_um:.6f} µm")
        print("Intensity formula: I0 = 2P / (π w0²)")

    elif isinstance(laser, DeviceLaserFlatTop):
        print("Beam profile:      Flat-top")
        print(f"Area:              {laser.area_um2:.6f} µm²")
        print("Intensity formula: I = P / A")

    elif isinstance(laser, DeviceLaserGaussianElliptical):
        print("Beam profile:      Gaussian Elliptical")
        print(
            f"Waists wx, wy:     "
            f"{laser.waist_x_um:.6f}, {laser.waist_y_um:.6f} µm"
        )
        print("Intensity formula: I0 = 2P / (π wx wy)")

    else:
        print("Beam profile:      unknown DeviceLaser subclass")

    print(f"Intensity:         {laser.intensity_peak_w_m2:.6e} W/m²")




# ----------------
__all__ = [
    "DeviceLaserGaussian",
    "DeviceLaserFlatTop",
    "DeviceLaserGaussianElliptical",
]
