"""A classical one-dimensional harmonic trap and its Verlet conversion."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import TYPE_CHECKING

import numpy as np

from xscript.physics.base_model import PhysicalModel
from xscript.runtime.simulations.implementations.verlet import VerletAdapter

if TYPE_CHECKING:
    from xscript.runtime.simulations.implementations.verlet import VerletModel, VerletState


@dataclass(frozen=True)
class HarmonicTrap(PhysicalModel):
    """Independent particles in V(x) = m*omega**2*(x-center)**2/2.

    Positions are in meters, times in seconds, and all particles share the
    supplied mass and angular trap frequency. The zero-frequency limit describes
    free motion. Motion is classical; internal states and interactions are omitted.
    """

    mass_kg: float = field(metadata={"unit": "kg"})
    omega_rad_s: float = field(metadata={"unit": "rad/s"})
    center_m: float = field(default=0.0, metadata={"unit": "m"})

    def __post_init__(self) -> None:
        if not isfinite(self.mass_kg) or self.mass_kg <= 0:
            raise ValueError("mass_kg must be finite and positive")
        if not isfinite(self.omega_rad_s) or self.omega_rad_s < 0:
            raise ValueError("omega_rad_s must be finite and nonnegative")
        if not isfinite(self.center_m):
            raise ValueError("center_m must be finite")

    def acceleration_m_s2(self, position_m: np.ndarray) -> np.ndarray:
        """Evaluate a(x) = -omega**2*(x-center) for an array of 1D positions."""
        return -self.omega_rad_s**2 * (position_m - self.center_m)

    def potential_energy_j(self, position_m: np.ndarray) -> np.ndarray:
        """Return the potential energy for each 1D position, relative to the minimum."""
        return 0.5 * self.mass_kg * self.omega_rad_s**2 * (position_m - self.center_m)**2


def build_harmonic_trap_model(trap: HarmonicTrap) -> VerletModel:
    """Supply the trap's acceleration; initial preparation remains a run choice."""
    from xscript.runtime.simulations.implementations.verlet import VerletModel

    def acceleration(state: VerletState, time_s: float) -> np.ndarray:
        if state.positions.shape[1] != 1:
            raise ValueError("HarmonicTrap requires one position coordinate per particle")
        return trap.acceleration_m_s2(state.positions)

    return VerletModel(accelerations=[acceleration])


harmonic_trap_verlet = VerletAdapter(build_model=build_harmonic_trap_model)
"""Ready-to-use, stateless adapter: ``trap.adapt(harmonic_trap_verlet)``."""


__all__ = ["HarmonicTrap", "build_harmonic_trap_model", "harmonic_trap_verlet"]
