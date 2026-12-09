"""Canonical package boundaries and removal of obsolete import paths."""

import ast
import subprocess
import sys
from importlib.util import resolve_name
from pathlib import Path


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


def test_removed_import_paths_cannot_be_loaded():
    removed = (*LEGACY_ROOTS, "xscript.physics.pulses",
               "xscript.physics.experiments.pulse_sequence",
               *("xscript.runtime.simulations." + name for name in
                 ("verlet", "qutip", "base_simulation", "recording", "records")))
    script = "import importlib\n" + f"removed = {removed!r}\n" + """
for name in removed:
    try:
        importlib.import_module(name)
    except ModuleNotFoundError as error:
        assert error.name == name, (name, error)
    else:
        raise AssertionError(f"Obsolete import still exists: {name}")
"""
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


def test_canonical_preparation_can_cross_spawned_process_boundary():
    script = '''
from xscript.runtime.execution import ProcessWorker
from xscript.runtime.simulations import VerletInitialState
from xscript.application.gui.recipes import RunSettings
with ProcessWorker() as worker:
    initial = VerletInitialState([1.0, 2.0], 0.0)
    assert worker.submit(getattr, initial, "num_points").result(timeout=8) == 2
    assert worker.submit(getattr, RunSettings(), "num_steps").result(timeout=8) == 1000
'''
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
