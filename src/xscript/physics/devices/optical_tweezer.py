from dataclasses import dataclass
from typing import Optional
from math import isclose, isfinite

from numpy import sqrt

from xscript.physics.constants import PI, C, H, EPSILON_0, HBAR

from xscript.physics.devices.laser import (
    DeviceLaser,
    DeviceLaserGaussian,
)
from xscript.physics.atoms.models import AtomAlkali, AtomicLine, AtomicLevel
from xscript.tools.tools_math import (
    math_check_negative,
    math_check_nonzero,
)


################################################### ###################################################
#                                           Optical Tweezer                                           #
################################################### ###################################################


@dataclass(frozen=True)
class DeviceOpticalTweezer:

    atom    : AtomAlkali
    laser   : DeviceLaser
    

    def __post_init__(self) -> None:

        if not isinstance(self.laser, DeviceLaser):
            raise TypeError("laser must implement DeviceLaser")

        if not isinstance(self.atom, AtomAlkali):
            raise TypeError(
                "atom must be an AtomAlkali instance"
            )

        for line_name in ("D1", "D2"):
            line = getattr(
                self.atom,
                line_name,
                None,
            )

            if not isinstance(line, AtomicLine):
                raise TypeError(
                    f"{type(self.atom).__name__} must define "
                    f"{line_name} as an AtomicLine"
                )

    # ------------------------------------------------------ Helpers

    def _polarization_factor(
        self,
        *,
        g_f: Optional[float],
        m_f: Optional[float],
    ) -> float:
        q = self.laser.q

        if q is None:
            raise ValueError(
                "Laser polarization must be specified"
            )

        if q == 0:
            return 0.0

        if g_f is None or m_f is None:
            raise ValueError(
                "g_f and m_f are required for circular polarization"
            )

        return q * g_f * m_f

    # ------------------------------------------------------ Classical - Alkali

    def trap_coefficient_alkali_j_m2_w(
        self,
        *,
        g_f: Optional[float] = None,
        m_f: Optional[float] = None,
    ) -> float:
        """Return C such that U = C I."""

        polarization_factor = self._polarization_factor(
            g_f=g_f,
            m_f=m_f,
        )

        omega_d1 = self.atom.D1.omega_rad_s
        omega_d2 = self.atom.D2.omega_rad_s

        delta_d1 = self.laser.omega - omega_d1
        delta_d2 = self.laser.omega - omega_d2

        math_check_nonzero(
            delta_d1=delta_d1,
            delta_d2=delta_d2,
        )

        d2_term = (
            self.atom.D2.gamma_rad_s
            / omega_d2**3
            * (2.0 + polarization_factor)
            / delta_d2
        )

        d1_term = (
            self.atom.D1.gamma_rad_s
            / omega_d1**3
            * (1.0 - polarization_factor)
            / delta_d1
        )

        return (
            PI
            * C**2
            / 2.0
            * (d2_term + d1_term)
        )

    # ------------------------------------------------------ Potential

    def trap_potential_cartesian_j(
        self, position_m: tuple, *, g_f: Optional[float] = None, m_f: Optional[float] = None,
    ):
        """Potential in beam-frame (x,y,z) meters, supporting broadcastable arrays."""
        coefficient = self.trap_coefficient_alkali_j_m2_w(g_f=g_f, m_f=m_f)
        return coefficient * self.laser.intensity_cartesian_w_m2(*position_m)

    def trap_force_cartesian_n(
        self, position_m: tuple, *, g_f: Optional[float] = None, m_f: Optional[float] = None,
    ):
        """Return (Fx,Fy,Fz) = -grad(U) through the beam's Cartesian interface."""
        coefficient = self.trap_coefficient_alkali_j_m2_w(g_f=g_f, m_f=m_f)
        return tuple(-coefficient * derivative for derivative in
                     self.laser.intensity_gradient_cartesian_w_m3(*position_m))

    def trap_potential_alkali(
        self,
        coordinates: tuple,
        *,
        g_f: Optional[float] = None,
        m_f: Optional[float] = None,
    ):
        """Return the alkali trap potential in joules.

        Coordinates:
            DeviceLaserGaussian:
                (rho_m, z_m)

            DeviceLaserGaussianElliptical:
                (x_m, y_m, z_m)
        """

        coefficient = self.trap_coefficient_alkali_j_m2_w(
            g_f=g_f,
            m_f=m_f,
        )

        return (
            coefficient
            * self.laser.intensity_w_m2(
                *coordinates
            )
        )

    def trap_potential_minimum_alkali_j(
        self,
        *,
        g_f: Optional[float] = None,
        m_f: Optional[float] = None,
    ) -> float:
        """Return the trap potential at the beam focus in joules.

        For an attractive optical trap this value is negative.
        """

        coefficient = self.trap_coefficient_alkali_j_m2_w(
            g_f=g_f,
            m_f=m_f,
        )

        return (
            coefficient
            * self.laser.intensity_peak_w_m2
        )

    # ------------------------------------------------------ Force

    def trap_force_alkali_n(
        self,
        coordinates: tuple,
        *,
        g_f: Optional[float] = None,
        m_f: Optional[float] = None,
    ):
        """Return the force components in newtons.

        Supported lasers:

            DeviceLaserGaussian:
                coordinates = (rho_m, z_m)
                returns (F_rho, F_z)

            DeviceLaserGaussianElliptical:
                coordinates = (x_m, y_m, z_m)
                returns (F_x, F_y, F_z)
        """

        # Only the circular Gaussian uses the legacy (rho, z) convention.
        # Elliptical and custom profiles share the Cartesian implementation.
        if not isinstance(self.laser, DeviceLaserGaussian):
            return self.trap_force_cartesian_n(coordinates, g_f=g_f, m_f=m_f)
        coefficient = self.trap_coefficient_alkali_j_m2_w(g_f=g_f, m_f=m_f)
        gradient = self.laser.intensity_gradient_cylindrical_w_m3(*coordinates)
        return tuple(-coefficient * derivative for derivative in gradient)

    # ------------------------------------------------------ Harmonic approximation

    def _trap_frequency(
        self, curvature_m_inv2: float, *, g_f: Optional[float], m_f: Optional[float]
    ) -> float:
        """Use the potential curvature per unit depth for one principal axis."""
        minimum_j = self.trap_potential_minimum_alkali_j(g_f=g_f, m_f=m_f)
        math_check_negative(trap_minimum_j=minimum_j)
        return sqrt(abs(minimum_j) * curvature_m_inv2 / self.atom.mass_kg)

    def _curvatures(self):
        values = tuple(self.laser.intensity_curvature_cartesian_m_inv2)
        if len(values) != 3 or any(not isfinite(value) or value < 0 for value in values):
            raise ValueError("Beam focus curvatures must be three finite nonnegative scalars")
        return values

    def trap_frequency_radial(
        self, *, g_f: Optional[float] = None, m_f: Optional[float] = None
    ) -> float:
        """Return radial angular frequency for equal transverse focus curvatures."""
        x, y, _ = self._curvatures()
        if not isclose(x, y, rel_tol=1e-12, abs_tol=0.0):
            raise ValueError("A radial frequency requires equal x and y curvatures")
        return self._trap_frequency(x, g_f=g_f, m_f=m_f)

    def trap_frequency_x(
        self, *, g_f: Optional[float] = None, m_f: Optional[float] = None
    ) -> float:
        """Return the principal x angular frequency in rad/s."""
        return self._trap_frequency(self._curvatures()[0], g_f=g_f, m_f=m_f)

    def trap_frequency_y(
        self, *, g_f: Optional[float] = None, m_f: Optional[float] = None
    ) -> float:
        """Return the principal y angular frequency in rad/s."""
        return self._trap_frequency(self._curvatures()[1], g_f=g_f, m_f=m_f)

    def trap_frequency_axial(
        self, *, g_f: Optional[float] = None, m_f: Optional[float] = None
    ) -> float:
        """Return the principal z angular frequency in rad/s."""
        return self._trap_frequency(self._curvatures()[2], g_f=g_f, m_f=m_f)


    # ------------------------------------------------------ Hyperfine-resolved AC Stark shift


    def _hyperfine_light_shift_from_field_j(
        self,
        electric_field_v_m: float,
        *,
        f: float,
        m_f: float,
    ) -> float:
        """Return the hyperfine-resolved ground-state AC Stark shift in joules.

        The shift is evaluated in the rotating-wave approximation by summing
        the off-resonant couplings to every allowed excited hyperfine state
        of the D1 and D2 manifolds:

            U_g = sum_e hbar * |Omega_ge|^2 / (4 * Delta_ge)

        with Delta_ge = omega_laser - omega_ge.

        The laser polarization is taken from ``laser.q`` and must be one pure
        spherical component q = -1, 0, or +1.
        """

        q = self.laser.q
        if q is None:
            raise ValueError(
                "Laser polarization must be specified for hyperfine light shifts"
            )

        ground_base = self.atom.D1.transition.initial
        ground = AtomicLevel(
            n=ground_base.n,
            l=ground_base.l,
            j=ground_base.j,
            f=f,
            mf=m_f,
            I=self.atom.I,
        )

        total_shift_j = 0.0

        for line in (self.atom.D1, self.atom.D2):
            excited_base = line.transition.final

            reduced_j_c_m = self.atom.reduced_matrix_element_j_Cm(
                ground_base,
                excited_base,
            )

            for f_excited in excited_base.allowed_f_values:
                m_f_excited = m_f + q

                if not (-f_excited <= m_f_excited <= f_excited):
                    continue

                excited = AtomicLevel(
                    n=excited_base.n,
                    l=excited_base.l,
                    j=excited_base.j,
                    f=f_excited,
                    mf=m_f_excited,
                    I=self.atom.I,
                )

                omega_rabi_rad_s = self.atom.hyperfine_rabi_leg_rad_s(
                    electric_field_v_m=electric_field_v_m,
                    reduced_j_Cm=reduced_j_c_m,
                    initial=ground,
                    final=excited,
                    q=q,
                )

                transition_frequency_hz = (
                    line.frequency_hz
                    + self.atom.hyperfine_shift_hz(excited)
                    - self.atom.hyperfine_shift_hz(ground)
                )

                detuning_rad_s = (
                    2.0
                    * PI
                    * (
                        self.laser.frequency_hz
                        - transition_frequency_hz
                    )
                )

                math_check_nonzero(
                    detuning_rad_s=detuning_rad_s,
                )

                total_shift_j += (
                    HBAR
                    * abs(omega_rabi_rad_s) ** 2
                    / (4.0 * detuning_rad_s)
                )

        return float(total_shift_j)

    def light_shift_hyperfine_j(
        self,
        coordinates: tuple,
        *,
        f: float,
        m_f: float,
    ) -> float:
        """Return the hyperfine-resolved AC Stark shift at ``coordinates``.

        The return value is the shift of the selected |F,mF> ground state in
        joules.
        """

        intensity_w_m2 = self.laser.intensity_w_m2(*coordinates)
        electric_field_v_m = sqrt(
            2.0 * intensity_w_m2 / (C * EPSILON_0)
        )

        return self._hyperfine_light_shift_from_field_j(
            electric_field_v_m,
            f=f,
            m_f=m_f,
        )

    def light_shift_hyperfine_focus_j(
        self,
        *,
        f: float,
        m_f: float,
    ) -> float:
        """Return the hyperfine-resolved AC Stark shift at the beam focus."""

        return self._hyperfine_light_shift_from_field_j(
            self.laser.electric_field_amplitude_v_m,
            f=f,
            m_f=m_f,
        )

    def differential_hyperfine_light_shift_hz(
        self,
        coordinates: tuple,
        *,
        f_lower: float,
        f_upper: float,
        m_f: float,
    ) -> float:
        """Return the differential light shift of a Delta-mF=0 transition.

        Sign convention:

            delta_nu = (U_upper - U_lower) / h

        A positive value increases the transition frequency.
        """

        lower_shift_j = self.light_shift_hyperfine_j(
            coordinates,
            f=f_lower,
            m_f=m_f,
        )
        upper_shift_j = self.light_shift_hyperfine_j(
            coordinates,
            f=f_upper,
            m_f=m_f,
        )

        return float(
            (upper_shift_j - lower_shift_j) / H
        )

    def differential_hyperfine_light_shift_focus_hz(
        self,
        *,
        f_lower: float,
        f_upper: float,
        m_f: float,
    ) -> float:
        """Return the differential hyperfine light shift at the beam focus."""

        lower_shift_j = self.light_shift_hyperfine_focus_j(
            f=f_lower,
            m_f=m_f,
        )
        upper_shift_j = self.light_shift_hyperfine_focus_j(
            f=f_upper,
            m_f=m_f,
        )

        return float(
            (upper_shift_j - lower_shift_j) / H
        )

# ---------------------------------------
__all__ = [
    "DeviceOpticalTweezer",
]



