import numpy as np


def func_lorentzian(
    x: np.ndarray,
    amplitude: float,
    center: float,
    gamma: float,
    offset: float,
) -> np.ndarray:
    """
    Lorentzian peak with a constant offset.

    gamma is the half width at half maximum (HWHM).
    """
    return offset + amplitude * gamma**2 / (
        (x - center)**2 + gamma**2
    )


def func_gaussian(
    x: np.ndarray,
    amplitude: float,
    center: float,
    sigma: float,
    offset: float,
) -> np.ndarray:
    """
    Gaussian peak with a constant offset.

    sigma is the standard deviation of the Gaussian.
    """
    return offset + amplitude * np.exp(
        -0.5 * ((x - center) / sigma) ** 2
    )

# -------------------------------------------------

__all__ = [
    "func_lorentzian",
    "func_gaussian"
]

