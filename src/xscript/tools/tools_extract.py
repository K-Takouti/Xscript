from typing import Optional, Union

import numpy as np


# --- Helpers 
def _range_mask(
        x: np.ndarray,
        limit_down: Optional[float] = None,
        limit_up: Optional[float] = None,
    ) -> np.ndarray:
    """Return a Boolean mask selecting values inside a range."""
    x = np.asarray(x)

    if x.ndim != 1:
        raise ValueError("x must be one-dimensional")

    if (
        limit_down is not None
        and limit_up is not None
        and limit_down > limit_up
    ):
        raise ValueError("limit_down must not exceed limit_up")

    mask = np.ones(x.shape, dtype=bool)

    if limit_down is not None:
        mask &= x >= limit_down

    if limit_up is not None:
        mask &= x <= limit_up

    return mask


def extract_range(
        x: np.ndarray,
        y: np.ndarray,
        limit_down: Optional[float] = None,
        limit_up: Optional[float] = None,
    ) -> tuple[np.ndarray, np.ndarray]:
    """Extract data within optional x-limits."""
    x = np.asarray(x)
    y = np.asarray(y)

    mask = _range_mask(x, limit_down, limit_up)

    if y.shape[0] != x.size:
        raise ValueError("x and y must contain the same number of samples")

    return x[mask], y[mask]



def extract_peak(
    x: np.ndarray,
    y: np.ndarray,
    center: float,
    half_width: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract data around an expected peak."""
    if half_width < 0:
        raise ValueError("half_width must be non-negative")
    return extract_range(
        x,
        y,
        center - half_width,
        center + half_width,
    )


def extract_baseline_mask(
    x: np.ndarray,
    centers: np.ndarray,
    half_width: Union[float, np.ndarray],
) -> np.ndarray:
    """Return a Boolean mask selecting baseline data outside peak regions.

    Example:
        x = np.arange(10)
        centers = [2, 7]
        half_width = 0.5

        mask = [True, True, False, True, True,
                True, True, False, True, True]

        x[mask] -> [0, 1, 3, 4, 5, 6, 8, 9]

    Returns
    -------
    mask : np.ndarray
        Boolean mask. True selects baseline points; False excludes points inside peak regions.
    """

    x = np.asarray(x, dtype=float)
    centers = np.asarray(centers, dtype=float)
    half_width = np.asarray(half_width, dtype=float)

    if x.ndim != 1:
        raise ValueError("x must be one-dimensional")

    if centers.ndim != 1:
        raise ValueError("centers must be one-dimensional")

    half_width = np.broadcast_to(
        half_width,
        centers.shape,
    )

    mask = np.ones(x.shape, dtype=bool)

    for center, width in zip(centers, half_width):
        peak_mask = _range_mask( x, center - width, center + width)
        mask &= ~peak_mask

    return mask


# ----------------------------------------------

__all__ = [
    "extract_range",
    "extract_peak",
    "extract_baseline_mask",
]



# -------------------------------------------- Testings 


if __name__ == "__main__":

    import matplotlib.pyplot as plt



    # ------------------------------------ Example : extract_baseline_mask
    x = np.linspace(0, 10, 1000)

    centers = np.array([3.0, 7.0])
    half_width = 1

    mask = extract_baseline_mask( x, centers, half_width )

    plt.plot(x, mask.astype(int))

    plt.yticks(
        [0, 1],
        ["excluded", "baseline"],
    )

    for center in centers:
        plt.axvline(center, linestyle="--")

    plt.xlabel("x")
    plt.ylabel("mask")
    plt.show()