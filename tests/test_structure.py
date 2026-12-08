"""Canonical package boundaries and compatibility with pre-reorganization scripts."""

import ast
import subprocess
import sys
from importlib.util import resolve_name
from pathlib import Path

import pytest


SOURCE = Path(__file__).resolve().parents[1] / "src" / "xscript"
LEGACY_ROOTS = (
    "xscript.atoms", "xscript.devices", "xscript.backends", "xscript.simulations",
    "xscript.execution", "xscript.gui", "xscript.constants", "xscript.convert",
)


def imports(path):
    parts = path.relative_to(SOURCE.parent).with_suffix("").parts
    package = ".".join(parts[:-1])
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            name = "." * node.level + (node.module or "")
            if name:
                yield resolve_name(name, package) if node.level else name


def belongs_to(name, prefix):
    return name == prefix or name.startswith(prefix + ".")


def test_implementations_do_not_import_compatibility_paths():
    for area in ("physics", "runtime", "application", "tools"):
        for path in (SOURCE / area).rglob("*.py"):
            for name in imports(path):
                assert not any(belongs_to(name, prefix) for prefix in LEGACY_ROOTS), (path, name)


def test_domain_and_runtime_never_depend_on_application():
    for area in ("physics", "runtime", "tools"):
        for path in (SOURCE / area).rglob("*.py"):
            for name in imports(path):
                assert not belongs_to(name, "xscript.application"), (path, name)
                assert not belongs_to(name, "PyQt6"), (path, name)
                if area in ("runtime", "tools"):
                    # Generic model/adapter contracts are the sole domain dependency.
                    assert not belongs_to(name, "xscript.physics") or name in (
                        "xscript.physics", "xscript.physics.base_model",
                    ), (path, name)


def test_shared_runtime_stays_independent_of_concrete_simulations():
    shared = [SOURCE / "runtime/simulations" / name for name in (
        "core.py", "recorder.py", "archive.py", "provenance.py",
    )]
    for path in [*shared, *(SOURCE / "runtime/execution").rglob("*.py")]:
        for name in imports(path):
            assert not belongs_to(name, "xscript.runtime.simulations.implementations"), (path, name)
            assert not belongs_to(name, "xscript.runtime.backends"), (path, name)
            assert not belongs_to(name, "xscript.physics"), (path, name)


@pytest.mark.parametrize("legacy_first", [True, False])
def test_aliases_preserve_class_and_registry_identity(legacy_first):
    script = f"legacy_first = {legacy_first!r}\n" + '''
import importlib
import pickle
import sys

pairs = [
    ("atoms.models", "physics.atoms.models", "AtomicLevel"),
    ("atoms.species.rb85", "physics.atoms.species.rb85", "RB85"),
    ("atoms.species.rb87", "physics.atoms.species.rb87", "RB87"),
    ("devices.device_laser", "physics.devices.laser", "DeviceLaserGaussian"),
    ("devices.device_magnet", "physics.devices.magnet", "CoilAssembly"),
    ("devices.device_optical_tweezer", "physics.devices.optical_tweezer", "DeviceOpticalTweezer"),
    ("devices.device_MOT", "physics.devices.mot", "DeviceMOT"),
    ("backends.registry", "physics.atoms.backends.registry", "BackendName"),
    ("backends.base", "physics.atoms.backends.base", "AtomAlkaliBackend"),
    ("backends.arc.backend", "physics.atoms.backends.arc.backend", "BackendArc"),
    ("backends.qutip.adapters", "runtime.backends.qutip.adapters", "QutipModel"),
    ("backends.qutip.solver", "runtime.backends.qutip.solver", "QutipSolver"),
    ("simulations.core", "runtime.simulations.core", "SimulationConfig"),
    ("simulations.base_simulation", "runtime.simulations.core", "SimulationConfig"),
    ("simulations.recorder", "runtime.simulations.recorder", "_HistoryRecorder"),
    ("simulations.provenance", "runtime.simulations.provenance", "RunProvenance"),
    ("simulations.archive", "runtime.simulations.archive", "SimulationArchive"),
    ("simulations.qutip", "runtime.simulations.implementations.qutip", "QutipConfig"),
    ("simulations.verlet", "runtime.simulations.implementations.verlet", "VerletInitialState"),
    ("simulations.implementations.qutip", "runtime.simulations.implementations.qutip", "QutipConfig"),
    ("simulations.implementations.verlet", "runtime.simulations.implementations.verlet", "VerletConfig"),
    ("execution.worker", "runtime.execution.worker", "ProcessWorker"),
    ("gui.binding", "application.gui.binding", "RunView"),
    ("gui.presentation", "application.gui.presentation", "ModuleRole"),
    ("gui.recipes", "application.gui.recipes", "RunSettings"),
    ("constants", "physics.constants", None),
    ("convert", "physics.units", "convert_nm_to_m"),
]
for old, new, attribute in pairs:
    names = (old, new) if legacy_first else (new, old)
    modules = [importlib.import_module("xscript." + name) for name in names]
    assert modules[0] is modules[1], (old, new)
    if attribute:
        reference = f"cxscript.{old}\\n{attribute}\\n.".encode()
        assert pickle.loads(reference) is getattr(modules[0], attribute), reference

for old, new in (("atoms", "physics.atoms"), ("devices", "physics.devices"),
                 ("simulations", "runtime.simulations"), ("execution", "runtime.execution"),
                 ("gui", "application.gui"), ("backends.qutip", "runtime.backends.qutip")):
    legacy = importlib.import_module("xscript." + old)
    canonical = importlib.import_module("xscript." + new)
    assert legacy.__all__ == canonical.__all__
    for name in canonical.__all__:
        assert getattr(legacy, name) is getattr(canonical, name), (old, name)

from xscript.simulations.recording import RecordingPolicy
from xscript.simulations.records import RunProvenance
from xscript.runtime.simulations import RecordingPolicy as NewPolicy, RunProvenance as NewProvenance
assert RecordingPolicy is NewPolicy and RunProvenance is NewProvenance
from xscript.backends.backend_arc import BackendArc
from xscript.physics.atoms.backends.arc import BackendArc as NewArc
assert BackendArc is NewArc
assert not any(name in sys.modules for name in ('qutip', 'arc', 'PyQt6', 'matplotlib.pyplot'))
'''
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_canonical_imports_do_not_load_legacy_namespaces():
    script = '''
import sys
from xscript.physics.atoms import RB85
from xscript.physics.devices import DeviceLaserGaussian
from xscript.runtime.simulations import VerletInitialState, QutipInitialState
from xscript.runtime.execution import ProcessWorker
from xscript.application.gui.recipes import default_models
assert len(default_models()) == 5
'''
    script += f"assert not any(name in sys.modules for name in {LEGACY_ROOTS!r})\n"
    script += "assert not any(n in sys.modules for n in ('qutip', 'arc', 'PyQt6', 'matplotlib.pyplot'))"
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_legacy_preparation_can_cross_spawned_process_boundary():
    script = '''
from xscript.execution import ProcessWorker
from xscript.simulations import VerletInitialState
from xscript.gui.recipes import RunSettings
with ProcessWorker() as worker:
    initial = VerletInitialState([1.0, 2.0], 0.0)
    assert worker.submit(getattr, initial, "num_points").result(timeout=8) == 2
    assert worker.submit(getattr, RunSettings(), "num_steps").result(timeout=8) == 1000
'''
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
