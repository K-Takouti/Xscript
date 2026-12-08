"""Base classes for physical models, experiments and adapters."""

import sys as _sys

from .base_model import ModelAdapter, PhysicalExperiment, PhysicalModel
from .experiments import pulses

# Compatibility for earlier imports and pickles; implementations live in experiments.
_sys.modules[f"{__name__}.pulses"] = pulses

__all__ = ["PhysicalModel", "ModelAdapter", "PhysicalExperiment"]
