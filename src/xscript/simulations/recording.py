"""Compatibility facade preserving imports from the former recording module.

Implementation lives in recorder.py, provenance.py, and archive.py.
"""

from .archive import RecordedSimulation, SimulationArchive, load_run, save_run
from .provenance import RunParameter, RunProvenance, make_run_metadata
from .recorder import _HistoryRecorder

__all__ = ["RunParameter", "RunProvenance", "SimulationArchive", "save_run", "load_run"]
