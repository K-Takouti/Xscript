from dataclasses import dataclass

from xscript.physics.atoms.models import AtomAlkali, AtomicLine, AtomicLevel, AtomicTransition
from xscript.physics.atoms.backends.registry import BackendName

import numpy as np


# --- TODO What about the other values from RB?
@dataclass(frozen=True)
class RB85(AtomAlkali):

    # --- Backend
    default_backend = BackendName.ARC

    # --- Nature
    name = "Rubidium 85"
    mass_kg = 1.40999344065e-25  # kg
    mass_u = 84.911789732       # u
    I = 5 / 2

    # --- Some Important Levels
    level_5S1_2 = AtomicLevel(5, 0, 0.5, I=I)  # 5S1/2
    level_5P1_2 = AtomicLevel(5, 1, 0.5, I=I)  # 5P1/2
    level_5P3_2 = AtomicLevel(5, 1, 1.5, I=I)  # 5P3/2

    # -----------------------------
    # Table 2
    # -----------------------------
    energy_ionization_eV = 4.177126695           # eV
    energy_ionization_cm_inv = 33690.79890       # cm^-1

    # -----------------------------
    # Table 3 - D2 Line
    # -----------------------------
    D2 = AtomicLine(
        transition=AtomicTransition(
            initial=level_5S1_2,
            final=level_5P3_2,
        ),
        wavelength_nm=780.241368271,
        linewidth_hz=6.0666e6,
    )

    # -----------------------------
    # Table 4 - D1 Line
    # -----------------------------
    D1 = AtomicLine(
        transition=AtomicTransition(
            initial=level_5S1_2,
            final=level_5P1_2,
        ),
        wavelength_nm=794.979014933,
        linewidth_hz=5.7500e6,
    )

    # -----------------------------
    # Table 7 - D2 Line
    # -----------------------------

    # Reduced dipole matrix element: <J=1/2 || er || J'=3/2>
    D2_d_J12_to_Jp32_ea0 = 4.22753         # e a0
    D2_d_J12_to_Jp32_C_m = 3.58425e-29     # C m

    # TODO Use Matrix Element from models

    # F = 3 -> F' = 4, isotropic light polarization
    D2_F3_to_F4_d_iso_eff_ea0 = 1.95696                # e a0
    D2_F3_to_F4_d_iso_eff_C_m = 1.65918e-29            # C m
    D2_F3_to_F4_Isat_iso_eff_mW_cm2 = 3.8951           # mW/cm^2
    D2_F3_to_F4_sigma0_iso_eff_cm2 = 1.245726051126e-9 # cm^2

    # Far-detuned D2 line, pi-polarized light
    D2_d_det_eff_pi_ea0 = 2.44076          # e a0
    D2_d_det_eff_pi_C_m = 2.06937e-29      # C m
    D2_Isat_det_eff_pi_mW_cm2 = 2.50399    # mW/cm^2
    D2_sigma0_det_eff_pi_cm2 = 1.93779607953e-9  # cm^2

    # Cycling transition: |F=3, mF=±3> -> |F'=4, mF'=±4>, sigma± light
    D2_d_cycling_sigma_ea0 = 2.98931       # e a0
    D2_d_cycling_sigma_C_m = 2.53444e-29   # C m
    D2_Isat_cycling_sigma_mW_cm2 = 1.66932 # mW/cm^2
    D2_sigma0_cycling_sigma_cm2 = 2.90669411930e-9  # cm^2

    # -----------------------------
    # Table 7 - D1 Line
    # -----------------------------

    # Reduced dipole matrix element: <J=1/2 || er || J'=1/2>
    D1_d_J12_to_Jp12_ea0 = 2.9931         # e a0
    D1_d_J12_to_Jp12_C_m = 2.5377e-29     # C m

    # Far-detuned D1 line, pi-polarized light
    D1_d_det_eff_pi_ea0 = 1.72809         # e a0
    D1_d_det_eff_pi_C_m = 1.46513e-29     # C m
    D1_Isat_det_eff_pi_mW_cm2 = 4.4876    # mW/cm^2
    D1_sigma0_det_eff_pi_cm2 = 1.00584592573e-9  # cm^2

    D2_CYCLING_ISAT_MW_CM2 = 1.66932  # F3,mf3 - F4,mf4 | sigma light | Table 7

    @classmethod
    def raman_centers_mhz(cls, B_gauss: float):
        """Ground-state |F=2,mF> -> |F=3,mF> Raman frequencies."""

        nu_hfs_mhz = 3035.732439
        gJ = 2.0023193

        mu_I_muN = 1.35302
        muN_over_muB = 5.446170214e-4
        muB_over_h_mhz_gauss = 1.39962449

        gI = -(mu_I_muN / cls.I) * muN_over_muB

        mF = np.arange(-2, 3)

        x = (
            (gJ - gI)
            * muB_over_h_mhz_gauss
            * B_gauss
            / nu_hfs_mhz
        )

        centers_mhz = nu_hfs_mhz * np.sqrt(
            1
            + (4 * mF / (2 * cls.I + 1)) * x
            + x**2
        )

        spacings_mhz = np.diff(centers_mhz)

        return mF, centers_mhz, spacings_mhz