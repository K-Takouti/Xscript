"""The launcher must stay inert when multiprocessing imports it."""

import os
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

import xscript.application.gui


LAUNCHER = Path(__file__).resolve().parents[3] / "main.py"


@pytest.mark.parametrize("module_name", ["__mp_main__", "imported_launcher"])
def test_importing_launcher_does_not_start_gui(monkeypatch, module_name):
    launch = Mock()
    monkeypatch.setattr(xscript.application.gui, "main", launch)
    runpy.run_path(str(LAUNCHER), run_name=module_name)
    launch.assert_not_called()


def test_launcher_returns_application_exit_status(monkeypatch):
    launch = Mock(return_value=17)
    monkeypatch.setattr(xscript.application.gui, "main", launch)
    with pytest.raises(SystemExit) as caught:
        runpy.run_path(str(LAUNCHER), run_name="__main__")
    assert caught.value.code == 17
    launch.assert_called_once_with()


@pytest.mark.parametrize("package", ["xscript.gui", "xscript.application.gui"])
def test_both_module_launchers_return_application_exit_status(monkeypatch, package):
    launch = Mock(return_value=17)
    monkeypatch.setattr(xscript.application.gui, "main", launch)
    with pytest.raises(SystemExit) as caught:
        runpy.run_module(package, run_name="__main__")
    assert caught.value.code == 17
    launch.assert_called_once_with()


def test_spawn_can_import_real_launcher():
    # Give spawn the real launcher to re-import while this parent submits a job.
    script = """
import sys
from xscript.runtime.execution import ProcessWorker
__file__ = sys.argv[1]
with ProcessWorker() as worker:
    assert worker.submit(abs, -7).result(timeout=8) == 7
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(LAUNCHER)],
        capture_output=True, text=True, timeout=15,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    assert result.returncode == 0, result.stdout + result.stderr
