from dataclasses import dataclass
from typing import Callable

import numpy as np
import matplotlib.pyplot as plt


@dataclass(frozen=True)
class Scan2D:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    x_label: str
    y_label: str
    z_label: str


def scan_2d(
    x_values: np.ndarray,
    y_values: np.ndarray,
    func: Callable[[float, float], float],
    x_label: str = "x",
    y_label: str = "y",
    z_label: str = "z",
) -> Scan2D:
    """Generic 2D scan.

    func(x, y) must return one scalar value.
    z[i, j] corresponds to y_values[i], x_values[j].
    """
    z = np.zeros((len(y_values), len(x_values)))

    for i, y in enumerate(y_values):
        for j, x in enumerate(x_values):
            z[i, j] = func(x, y)

    return Scan2D(
        x=x_values,
        y=y_values,
        z=z,
        x_label=x_label,
        y_label=y_label,
        z_label=z_label,
    )


def plot_scan_2d(scan: Scan2D) -> None:
    """ TODO Plot a 2D scan as an image."""
    plt.figure()
    plt.imshow(
        scan.z,
        origin="lower",
        aspect="auto",
        extent=[
            scan.x[0],
            scan.x[-1],
            scan.y[0],
            scan.y[-1],
        ],
    )
    plt.colorbar(label=scan.z_label)
    plt.xlabel(scan.x_label)
    plt.ylabel(scan.y_label)
    plt.show()



# -------------------------------------------------

__all__ = [
        'Scan2D',
        "scan_2d",
        "plot_scan_2d"

    ]
