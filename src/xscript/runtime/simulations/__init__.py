"""Public simulation API, with concrete implementations grouped separately."""

import sys as _sys
from importlib import import_module as _import_module
from typing import TYPE_CHECKING

from . import core as base_simulation
from .archive import RecordedSimulation, SimulationArchive, load_run, save_run
from .core import (
    RecordingPolicy, SimulationConfig, SimulationConditional, SimulationContext,
    SimulationFinishReason, SimulationOutcome, SimulationProgress, SimulationQuantity,
    SimulationResult, SimulationRunner, SimulationState, SimulationStepper, quantity, when,
)
from .provenance import RunParameter, RunProvenance, make_run_metadata
from .recorder import _HistoryRecorder  # noqa: F401 - Preserve the private legacy import path.

if TYPE_CHECKING:
    from .implementations.qutip import *  # noqa: F403
    from .implementations.verlet import *  # noqa: F403

_qutip_all = [
    "QutipConfig", "QutipInitialState", "QutipModel", "QutipResult", "QutipRunState", "QutipStepper",
    "qutip_quantity", "qutip_run_sim",
]
_verlet_all = [
    "VerletAdapter", "VerletConfig", "VerletInitialState", "VerletModel", "VerletResult", "VerletState",
    "verlet_quantity", "verlet_escape", "verlet_run_sim",
]
_IMPLEMENTATIONS = {**dict.fromkeys(_qutip_all, "qutip"),
                    **dict.fromkeys(_verlet_all, "verlet")}


def __getattr__(name):
    implementation = name if name in ("qutip", "verlet") else _IMPLEMENTATIONS.get(name)
    if implementation is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = _import_module(f".implementations.{implementation}", __name__)
    value = module if name == implementation else getattr(module, name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))


# Lightweight shared compatibility paths. Concrete legacy paths have tiny shims
# so importing shared machinery never imports either simulation implementation.
_sys.modules[f"{__name__}.base_simulation"] = base_simulation
recording = records = _sys.modules[__name__]
_sys.modules[f"{__name__}.recording"] = recording
_sys.modules[f"{__name__}.records"] = records


__all__ = [
    "RecordingPolicy",
    "SimulationConfig",
    "SimulationConditional",
    "SimulationContext",
    "SimulationQuantity",
    "SimulationResult",
    "SimulationRunner",
    "SimulationState",
    "SimulationStepper",
    "quantity",
    "when",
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
