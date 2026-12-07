"""Convenient tool exports, loaded on first use to keep numerical imports light."""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .tools_extract import *  # noqa: F403
    from .tools_file import *  # noqa: F403
    from .tools_fit import *  # noqa: F403
    from .tools_func import *  # noqa: F403
    from .tools_math import *  # noqa: F403
    from .tools_plot import *  # noqa: F403
    from .tools_random import *  # noqa: F403
    from .tools_scan import *  # noqa: F403
    from .tools_signal import *  # noqa: F403


_EXPORTS = {
    "tools_extract": (
        "extract_range",
        "extract_peak",
        "extract_baseline_mask",
    ),
    "tools_file": (
        "file_save",
        "file_load",
        "file_report",
    ),
    "tools_fit": (
        "FitResult",
        "fit_model",
        "fit_lorentzian",
        "fit_gaussian",
        "fit_sine",
        "fit_cosine",
    ),
    "tools_func": (
        "func_lorentzian",
        "func_gaussian",
    ),
    "tools_math": (
        "math_check_positive",
        "math_check_negative",
        "math_check_zero",
        "math_check_nonzero",
        "report_value",
    ),
    "tools_plot": (
        "plot_line",
        "plot_grid",
        "plot_line_vertical",
        "plot_line_horizontal",
        "plot_hist",
        "plot_scatter",
        "plot_2d",
        "plot_save",
        "plot_report",
        "plot_show",
        "plot_discard",
    ),
    "tools_random": (
        "random_peaks_gauss",
        "random_normal_3d",
    ),
    "tools_scan": (
        "Scan2DConfig",
        "Scan2DResult",
        "scan_2d",
        "scan_2d_plot",
    ),
    "tools_signal": (
        "signal_fft",
        "signal_filter_savgol",
        "signal_noise_mad",
        "signal_noise_estimate",
        "signal_peak_half_width",
        "signal_frequency_offset",
    ),
}
_MODULE_BY_NAME = {name: module for module, names in _EXPORTS.items() for name in names}
__all__ = list(_MODULE_BY_NAME)


def __getattr__(name):
    module = _MODULE_BY_NAME.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f".{module}", __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
