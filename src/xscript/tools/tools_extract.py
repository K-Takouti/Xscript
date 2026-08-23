import numpy as np


def extract_peak(
    x: np.ndarray,
    y: np.ndarray,
    center: float,
    half_width: float,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Extract data around one expected peak.

    Parameters
    ----------
    x, y
        Full data arrays.
    center
        Expected peak center.
    half_width
        Extract data from center-half_width to center+half_width.

    Returns
    -------
    x_peak, y_peak
        Extracted data around the peak.
    """
    # Array of True and False values, one for each x-value.
    mask = (x >= center - half_width) & (x <= center + half_width)

    return x[mask], y[mask]



# --------------------------------------------

__all__ = [
    "extract_peak",
]