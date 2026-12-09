"""QuTiP model conversion and solver sessions, independent of simulation runners."""

from .adapters import QutipAdapter, QutipModel
from .solver import QutipSolver, QutipSolverName

__all__ = ["QutipAdapter", "QutipModel", "QutipSolver", "QutipSolverName"]

_CHECKPOINT_EXPORTS = {"QuantumRepresentation", "QuantumCheckpoint", "StateConversion",
                       "save_checkpoint", "load_checkpoint"}
__all__ += sorted(_CHECKPOINT_EXPORTS)


def __getattr__(name):
    if name in _CHECKPOINT_EXPORTS:
        from . import checkpoints
        value = getattr(checkpoints, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
