from typing import Optional
import numpy as np
from scipy.signal import savgol_filter

from xscript.tools.tools_extract import extract_peak, extract_baseline_mask



################################################### ###################################################
#                                               Helpers                                               #
################################################### ###################################################

def _signal_validate_xy(
    x: np.ndarray,
    y: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float]:

    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)

    if x.ndim != 1 or y.ndim != 1:
        raise ValueError("x and y must be one-dimensional")

    if x.size != y.size:
        raise ValueError("x and y must have the same length")

    if x.size < 2:
        raise ValueError("x and y must contain at least two values")

    if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
        raise ValueError("x and y must contain only finite values")

    spacing = np.diff(x)

    if not np.all(np.isfinite(spacing)) or np.any(spacing <= 0):
        raise ValueError("x must be strictly increasing")

    # Compare relative intervals; a fixed tolerance would admit nanosecond jitter.
    sample_spacing = float(np.mean(spacing))
    if not np.allclose(spacing, sample_spacing, rtol=1e-5, atol=0.0):
        raise ValueError("x must be evenly spaced")

    return x, y, sample_spacing


################################################### ###################################################
#                                               Helpers                                               #
################################################### ###################################################

def signal_fft(
    x: np.ndarray,
    y: np.ndarray,
    *,
    remove_mean: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Return the single-sided amplitude spectrum of real-valued data.

    x must be one-dimensional, increasing and evenly spaced.

    Returns
    -------
    frequencies
        Fourier frequencies in inverse units of x.
    amplitudes
        Single-sided amplitudes of y.
    """
    x, y, sample_spacing = _signal_validate_xy(x, y)

    if remove_mean:
        y = y - np.mean(y)

    number_samples = y.size

    spectrum = np.fft.rfft(y)

    frequencies = np.fft.rfftfreq(
        number_samples,
        d=sample_spacing,
    )

    amplitudes = np.abs(spectrum) / number_samples

    if number_samples % 2 == 0:
        amplitudes[1:-1] *= 2
    else:
        amplitudes[1:] *= 2

    return frequencies, amplitudes


def signal_filter_savgol(
    y: np.ndarray,
    window_length: int,
    polyorder: int,
) -> np.ndarray:
    """
    Apply a Savitzky-Golay filter to one-dimensional data.
    """
    y = np.asarray(y, dtype=float)

    if y.ndim != 1:
        raise ValueError("y must be one-dimensional")

    return savgol_filter(
        y,
        window_length=window_length,
        polyorder=polyorder,
    )


def signal_noise_mad(
    residual: np.ndarray,
    *,
    mask: Optional[np.ndarray] = None,
    minimum: float = 1e-12,
) -> float:
    """Estimate Gaussian-equivalent noise sigma from residuals using MAD."""
    residual = np.asarray(residual, dtype=float)

    if residual.ndim != 1:
        raise ValueError("residual must be one-dimensional")

    if mask is not None:
        mask = np.asarray(mask, dtype=bool)

        if mask.shape != residual.shape:
            raise ValueError("mask must have the same shape as residual")

        residual = residual[mask]



    if residual.size == 0:
        return float(minimum)

    median = np.median(residual)
    mad = np.median(np.abs(residual - median))
    return max(float(1.4826 * mad), float(minimum))


def signal_noise_estimate(
    x,
    y,
    centers,
    peak_half_width,
    *,
    window_length=11,
    polyorder=2,
    minimum=1e-12,
):
    """Estimate baseline noise from Savitzky-Golay residuals."""
    y = np.asarray(y, dtype=float)

    y_smooth = signal_filter_savgol(
        y,
        window_length=window_length,
        polyorder=polyorder,
    )

    residuals = y - y_smooth

    baseline_mask = extract_baseline_mask(x, centers, peak_half_width)

    return signal_noise_mad(
        residuals,
        mask=baseline_mask,
        minimum=minimum,
    )


def signal_peak_half_width(
    centers,
    *,
    fraction: float = 0.35,
    method: str = "min",
) -> float:
    """Estimate a peak-search half-width from peak spacings."""

    centers = np.asarray(centers, dtype=float)

    if centers.ndim != 1:
        raise ValueError("centers must be one-dimensional")

    if centers.size < 2:
        raise ValueError("At least two centers are required")

    if fraction <= 0:
        raise ValueError("fraction must be positive")

    spacings = np.diff(
        np.sort(centers)
    )

    if np.any(spacings <= 0):
        raise ValueError("Peak centers must be distinct")

    if method == "min":
        spacing = np.min(spacings)

    elif method == "mean":
        spacing = np.mean(spacings)

    elif method == "median":
        spacing = np.median(spacings)

    else:
        raise ValueError(
            "method must be 'min', 'mean', or 'median'"
        )

    return float(
        fraction * spacing
    )


def signal_frequency_offset(
    x,
    y,
    centers,
    half_width,
    *,
    peak_type: str = "minimum",
    smooth_window: Optional[int] = None,
    smooth_order: int = 2,
    method: str = "median",
    offset_bound: Optional[float] = None,
) -> float:
    """Estimate a common shift between measured and expected peaks."""

    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    centers = np.asarray(centers, dtype=float)

    if smooth_window is not None:
        y_search = signal_filter_savgol(
            y,
            window_length=smooth_window,
            polyorder=smooth_order,
        )
    else:
        y_search = y

    shifts = []

    if peak_type not in ("minimum", "maximum"):
        raise ValueError("peak_type must be 'minimum' or 'maximum'")

    if method not in ("median", "mean"):
        raise ValueError("method must be 'median' or 'mean'")

    if offset_bound is not None and offset_bound < 0:
        raise ValueError("offset_bound must be non-negative")

    for center in centers:
        x_local, y_local = extract_peak(
            x,
            y_search,
            center=center,
            half_width=half_width,
        )

        if x_local.size == 0:
            continue

        if peak_type == "minimum":
            index = np.argmin(y_local)

        elif peak_type == "maximum":
            index = np.argmax(y_local)

        else:
            raise ValueError(
                "peak_type must be 'minimum' or 'maximum'"
            )

        shifts.append(
            x_local[index] - center
        )

    if not shifts:
        return 0.0

    shifts = np.asarray(shifts)

    if method == "median":
        offset = np.median(shifts)

    elif method == "mean":
        offset = np.mean(shifts)

    else:
        raise ValueError(
            "method must be 'median' or 'mean'"
        )

    if offset_bound is not None:
        if offset_bound < 0:
            raise ValueError(
                "offset_bound must be non-negative"
            )

        offset = np.clip(
            offset,
            -offset_bound,
            offset_bound,
        )

    return float(offset)


# -------------------------------------------------


__all__ = [
    "signal_fft",
    "signal_filter_savgol",
    "signal_noise_mad",
    "signal_noise_estimate",
    "signal_peak_half_width",
    "signal_frequency_offset",
]


