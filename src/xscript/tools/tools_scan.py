from dataclasses import dataclass
from typing import Callable

import numpy as np
import matplotlib.pyplot as plt

from xscript.tools.tools_plot import plot_2d


@dataclass(frozen=True)
class Scan2DConfig:
    x: np.ndarray
    y: np.ndarray
    func: Callable[[float, float], float]
    x_label: str
    y_label: str
    z_label: str


@dataclass(frozen=True)
class Scan2DResult:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    x_label: str = "x"
    y_label: str = "y"
    z_label: str = "z"



# ---------------- 


def scan_2d(
    scan_2d_config : Scan2DConfig
) -> Scan2DResult:
    
    """Generic 2D scan.

    func(x, y) must return one scalar value.
    z[i, j] corresponds to y_values[i], x_values[j].
    """

    conf = scan_2d_config
    z = np.zeros((len(conf.y), len(conf.x)))

    for i, y in enumerate(conf.y):
        for j, x in enumerate(conf.x):
            z[i, j] = conf.func(x, y)

    return Scan2DResult(
        x=conf.x,
        y=conf.y,
        z=z,
        x_label=conf.x_label,
        y_label=conf.y_label,
        z_label=conf.z_label,
    )


def scan_2d_plot(
    scan_result: Scan2DResult,
) -> None:

    plot_2d(
        scan_result.x,
        scan_result.y,
        scan_result.z,
        x_label=scan_result.x_label,
        y_label=scan_result.y_label,
        colorbar_label=scan_result.z_label,
    )


# -------------------------------------------------

__all__ = [
    "Scan2DConfig",
    "Scan2DResult",
    "scan_2d",
    "scan_2d_plot",
    ]

# -------------------------------------------------

