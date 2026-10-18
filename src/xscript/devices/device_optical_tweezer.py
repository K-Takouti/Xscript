from dataclasses import dataclass
from typing import Optional, Union

from numpy import sqrt

from xscript.constants import PI, C, H, EPSILON_0, HBAR

from xscript.devices.device_laser import (
    DeviceLaserGaussian,
    DeviceLaserGaussianElliptical,
)
from xscript.atoms.models import AtomAlkali, AtomicLine, AtomicLevel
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
    laser   : Union[
                DeviceLaserGaussian,
                DeviceLaserGaussianElliptical,
            ]
    

    def __post_init__(self) -> None:

        if not isinstance(
            self.laser,
            (
                DeviceLaserGaussian,
                DeviceLaserGaussianElliptical,
            ),
        ):
            raise TypeError(
                "laser must be DeviceLaserGaussian or "
                "DeviceLaserGaussianElliptical"
            )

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

        coefficient = self.trap_coefficient_alkali_j_m2_w(
            g_f=g_f,
            m_f=m_f,
        )

        if isinstance(
            self.laser,
            DeviceLaserGaussian,
        ):
            dI_drho, dI_dz = (
                self.laser
                .intensity_gradient_cylindrical_w_m3(
                    *coordinates
                )
            )

            return (
                -coefficient * dI_drho,
                -coefficient * dI_dz,
            )

        if isinstance(
            self.laser,
            DeviceLaserGaussianElliptical,
        ):
            dI_dx, dI_dy, dI_dz = (
                self.laser
                .intensity_gradient_cartesian_w_m3(
                    *coordinates
                )
            )

            return (
                -coefficient * dI_dx,
                -coefficient * dI_dy,
                -coefficient * dI_dz,
            )

        raise TypeError(
            "Unsupported laser type"
        )

    # ------------------------------------------------------ Harmonic approximation

    def trap_frequency_radial(
        self,
        *,
        g_f: Optional[float] = None,
        m_f: Optional[float] = None,
    ) -> float:
        """Return radial angular trap frequency in rad/s.

        Supported laser:
            DeviceLaserGaussian
        """

        if not isinstance(
            self.laser,
            DeviceLaserGaussian,
        ):
            raise TypeError(
                "trap_frequency_radial requires "
                "DeviceLaserGaussian"
            )

        trap_minimum_j = (
            self.trap_potential_minimum_alkali_j(
                g_f=g_f,
                m_f=m_f,
            )
        )

        math_check_negative(
            trap_minimum_j
        )

        return sqrt(
            4.0
            * abs(trap_minimum_j)
            / (
                self.atom.mass_kg
                * self.laser.waist_m**2
            )
        )

    def trap_frequency_x(
        self,
        *,
        g_f: Optional[float] = None,
        m_f: Optional[float] = None,
    ) -> float:
        """Return x angular trap frequency in rad/s.

        Supported laser:
            DeviceLaserGaussianElliptical
        """

        if not isinstance(
            self.laser,
            DeviceLaserGaussianElliptical,
        ):
            raise TypeError(
                "trap_frequency_x requires "
                "DeviceLaserGaussianElliptical"
            )

        trap_minimum_j = (
            self.trap_potential_minimum_alkali_j(
                g_f=g_f,
                m_f=m_f,
            )
        )

        math_check_negative(
            trap_minimum_j
        )

        return sqrt(
            4.0
            * abs(trap_minimum_j)
            / (
                self.atom.mass_kg
                * self.laser.waist_x_m**2
            )
        )

    def trap_frequency_y(
        self,
        *,
        g_f: Optional[float] = None,
        m_f: Optional[float] = None,
    ) -> float:
        """Return y angular trap frequency in rad/s.

        Supported laser:
            DeviceLaserGaussianElliptical
        """

        if not isinstance(
            self.laser,
            DeviceLaserGaussianElliptical,
        ):
            raise TypeError(
                "trap_frequency_y requires "
                "DeviceLaserGaussianElliptical"
            )

        trap_minimum_j = (
            self.trap_potential_minimum_alkali_j(
                g_f=g_f,
                m_f=m_f,
            )
        )

        math_check_negative(
            trap_minimum_j
        )

        return sqrt(
            4.0
            * abs(trap_minimum_j)
            / (
                self.atom.mass_kg
                * self.laser.waist_y_m**2
            )
        )

    def trap_frequency_axial(
        self,
        *,
        g_f: Optional[float] = None,
        m_f: Optional[float] = None,
    ) -> float:
        """Return axial angular trap frequency in rad/s.

        Supported lasers:
            DeviceLaserGaussian
            DeviceLaserGaussianElliptical
        """

        trap_minimum_j = (
            self.trap_potential_minimum_alkali_j(
                g_f=g_f,
                m_f=m_f,
            )
        )

        math_check_negative(
            trap_minimum_j
        )

        if isinstance(
            self.laser,
            DeviceLaserGaussian,
        ):
            return sqrt(
                2.0
                * abs(trap_minimum_j)
                / (
                    self.atom.mass_kg
                    * self.laser.rayleigh_range_m**2
                )
            )

        if isinstance(
            self.laser,
            DeviceLaserGaussianElliptical,
        ):
            return sqrt(
                abs(trap_minimum_j)
                / self.atom.mass_kg
                * (
                    1.0
                    / self.laser.rayleigh_range_x_m**2
                    + 1.0
                    / self.laser.rayleigh_range_y_m**2
                )
            )

        raise TypeError(
            "Unsupported laser type"
        )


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



