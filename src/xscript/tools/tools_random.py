from typing import Optional

import numpy as np


def random_peaks_gauss(
    n_peaks: int,
    peak_spacing: float,
    peak_width: float,
    noise_std: float,
    points_per_peak: int = 100,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Generate equally spaced Gaussian peaks with random noise.

    Peaks are centered at:
        spacing, 2 x spacing, 3 x spacing, ...

    Returns:
        x : frequency axis
        y : noisy signal
    """
    x = np.linspace(
        0,
        (n_peaks + 1) * peak_spacing,
        n_peaks * points_per_peak,
    )

    y = np.zeros_like(x)

    for i in range(n_peaks):
        peak_center = (i + 1) * peak_spacing

        y += np.exp(
            -0.5 * ((x - peak_center) / peak_width) ** 2
        )

    y += np.random.normal(
        loc=0,
        scale=noise_std,
        size=x.size,
    )

    return x, y


def random_normal_3d(
    sigma,
    n_samples: int = 5,
    *,
    mean=0.0,
    rng: Optional[np.random.Generator] = None,
):
    """
    Draw 3D normally distributed samples.

    ``sigma`` and ``mean`` may be scalars or three-element sequences.
    """

    if rng is None:
        rng = np.random.default_rng()

    sigma_xyz = np.asarray(sigma, dtype=float)
    mean_xyz = np.asarray(mean, dtype=float)

    if sigma_xyz.ndim == 0:
        sigma_xyz = np.full(3, sigma_xyz)

    if mean_xyz.ndim == 0:
        mean_xyz = np.full(3, mean_xyz)

    if sigma_xyz.shape != (3,):
        raise ValueError(
            "sigma must be a scalar or contain three values"
        )

    if mean_xyz.shape != (3,):
        raise ValueError(
            "mean must be a scalar or contain three values"
        )

    if np.any(sigma_xyz <= 0.0):
        raise ValueError("All sigma values must be positive")

    if n_samples <= 0:
        raise ValueError("n_samples must be positive")

    return rng.normal(
        loc=mean_xyz,
        scale=sigma_xyz,
        size=(n_samples, 3),
    )


# -------------------------------------------------

__all__ = [
    "random_peaks_gauss",
    "random_normal_3d",
]


# -------------------------------------------------
# ---- Example Usage


if __name__ == "__main__":
    import matplotlib.pyplot as plt

    # --- Functions
    x, y = random_peaks_gauss(
        n_peaks=3,
        peak_spacing=50,
        peak_width=1.0,
        noise_std=0.05,
    )

    # Plot
    plt.figure(figsize=(10, 5))
    plt.plot(x, y)
    plt.xlabel("Frequency (MHz)")
    plt.ylabel("Signal")
    plt.title("Three peaks separated by 50 MHz")
    plt.grid()
    plt.show()