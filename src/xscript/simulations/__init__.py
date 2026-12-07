"""Public simulation API, with concrete implementations grouped separately."""

import sys as _sys

from . import core as base_simulation
from .archive import RecordedSimulation, SimulationArchive, load_run, save_run
from .core import RecordingPolicy, SimulationFinishReason, SimulationOutcome, SimulationProgress
from .implementations import qutip, verlet
from .implementations.qutip import *
from .implementations.qutip import __all__ as _qutip_all
from .implementations.verlet import *
from .implementations.verlet import __all__ as _verlet_all

from .provenance import RunParameter, RunProvenance, make_run_metadata
from .recorder import _HistoryRecorder  # Private legacy recording import.


# Preserve earlier module imports and pickled class references without leaving
# forwarding files among the shared machinery. New code uses the paths above.
_sys.modules[f"{__name__}.base_simulation"] = base_simulation
recording = records = _sys.modules[__name__]
_sys.modules[f"{__name__}.recording"] = recording
_sys.modules[f"{__name__}.records"] = records
_sys.modules[f"{__name__}.qutip"] = qutip
_sys.modules[f"{__name__}.verlet"] = verlet


__all__ = [
    "RecordingPolicy",
    "SimulationFinishReason",
    "SimulationOutcome",
    "SimulationProgress",
    *_qutip_all,
    "RecordedSimulation",
    "SimulationArchive",
    "load_run",
    "save_run",
    "RunParameter",
    "RunProvenance",
    "make_run_metadata",
    *_verlet_all,
]
