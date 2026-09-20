import numpy as np


def func_lorentzian(
    x: np.ndarray,
    amplitude: float,
    center: float,
    gamma: float,
    offset: float  = 0.0,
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
    offset: float  = 0.0,
) -> np.ndarray:
    """
    Gaussian peak with a constant offset.

    sigma is the standard deviation of the Gaussian.
    """
    return offset + amplitude * np.exp(
        -0.5 * ((x - center) / sigma) ** 2
    )


def func_sine(
    x: np.ndarray,
    amplitude: float,
    frequency: float,
    phase: float = 0.0,
    offset: float = 0.0,
) -> np.ndarray:
    """
    Sine function with amplitude, frequency, phase and constant offset.

    frequency is in inverse units of x.
    phase is in radians.
    """
    return offset + amplitude * np.sin(
        2 * np.pi * frequency * x + phase
    )


def func_cosine(
    x: np.ndarray,
    amplitude: float,
    frequency: float,
    phase: float = 0.0,
    offset: float = 0.0,
) -> np.ndarray:
    """
    Cosine function with amplitude, frequency, phase and constant offset.

    frequency is in inverse units of x.
    phase is in radians.
    """
    return offset + amplitude * np.cos(
        2 * np.pi * frequency * x + phase
    )


def func_tangent(
    x: np.ndarray,
    amplitude: float,
    frequency: float,
    phase: float = 0.0,
    offset: float = 0.0,
) -> np.ndarray:
    """
    Tangent function with amplitude, frequency, phase and constant offset.

    frequency is in inverse units of x.
    phase is in radians.
    """
    return offset + amplitude * np.tan(
        2 * np.pi * frequency * x + phase
    )


# -------------------------------------------------

__all__ = [
    "func_lorentzian",
    "func_gaussian"
]

