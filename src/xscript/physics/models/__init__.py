"""Reusable physical models, imported individually on first use."""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .harmonic_trap import HarmonicTrap, build_harmonic_trap_model, harmonic_trap_verlet
    from .optics import OpticalAttenuation
    from .two_level import TwoLevelSystem, build_two_level_model, two_level_qutip

_MODULES = {
    "MatrixHamiltonian": "matrix",
    "build_matrix_model": "matrix",
    "matrix_qutip": "matrix",
    "HarmonicTrap": "harmonic_trap",
    "build_harmonic_trap_model": "harmonic_trap",
    "harmonic_trap_verlet": "harmonic_trap",
    "OpticalAttenuation": "optics",
    "TwoLevelSystem": "two_level",
    "build_two_level_model": "two_level",
    "two_level_qutip": "two_level",
}


def __getattr__(name):
    if name not in _MODULES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f".{_MODULES[name]}", __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))

__all__ = [
    "MatrixHamiltonian", "build_matrix_model", "matrix_qutip",
    "HarmonicTrap",
    "build_harmonic_trap_model",
    "harmonic_trap_verlet",
    "OpticalAttenuation",
    "TwoLevelSystem",
    "build_two_level_model",
    "two_level_qutip",
]
