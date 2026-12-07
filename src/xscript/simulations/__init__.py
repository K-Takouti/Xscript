"""Public simulation API, with concrete implementations grouped separately."""

import sys as _sys

from . import core as base_simulation
from . import recording as records
from .core import RecordingPolicy, SimulationFinishReason, SimulationOutcome, SimulationProgress
from .implementations import qutip, verlet
from .implementations.qutip import *
from .implementations.qutip import __all__ as _qutip_all
from .implementations.verlet import *
from .implementations.verlet import __all__ as _verlet_all
from .recording import *
from .recording import __all__ as _records_all

# Preserve earlier module imports and pickled class references without leaving
# forwarding files among the shared machinery. New code uses the paths above.
_sys.modules[f"{__name__}.base_simulation"] = base_simulation
_sys.modules[f"{__name__}.records"] = records
_sys.modules[f"{__name__}.qutip"] = qutip
_sys.modules[f"{__name__}.verlet"] = verlet


__all__ = [
    "RecordingPolicy",
    "SimulationFinishReason",
    "SimulationOutcome",
    "SimulationProgress",
    *_qutip_all,
    *_records_all,
    *_verlet_all,
]
