"""Exercise module navigation and editing through real Qt widgets, offscreen."""

# Qt imports follow optional-runtime and offscreen setup.
# ruff: noqa: E402

import os
from dataclasses import dataclass, field, replace
from typing import ClassVar, Optional

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication, QCheckBox, QPushButton

from xscript.application.gui.app import SimulationWindow
from xscript.application.gui.binding import BindingError, ExperimentSnapshot, ModelBinding, ModelDefinition
from xscript.application.gui.forms import ParameterForm
from xscript.application.gui.recipes import default_models


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@dataclass(frozen=True)
class Input:
    gain: float = 1.0
    enabled: bool = True
    offset: Optional[float] = None
    constant: ClassVar[float] = 4.0


@dataclass(frozen=True)
class Setup:
    first: Input = field(default_factory=Input)
    second: Input = field(default_factory=Input)


def test_unregistered_dataclass_nested_editors_share_one_snapshot(app):
    source = Setup()
    form = ParameterForm(ModelBinding(ExperimentSnapshot(source)))
    changed = []
    form.changed.connect(changed.append)
    form.select_module("model.first")
    form.editors["model.first.gain"].setText("2.5e-9")
    form.select_module("model.second")
    form.editors["model.second.enabled"].setChecked(False)
    toggle = form.findChild(QCheckBox, "model.second.offset.enabled")
    toggle.setChecked(True)
    form.editors["model.second.offset"].setText("-3")
    snapshot = form.snapshot()
    assert snapshot.model.first.gain == 2.5e-9
    assert snapshot.model.second.offset == -3
    assert snapshot.model.second.enabled is False
    assert source == Setup()
    assert "model.first.constant" not in form.editors
    assert "model.first.gain" in changed and "model.second.offset" in changed
    assert form._items["model.first"].text(0) != form._items["model.second"].text(0)
    toggle.setChecked(False)
    assert form.snapshot().model.second.offset is None
    form.close()


def test_search_and_connection_navigation_reveal_modules(app):
    definition = default_models()[3]
    form = ParameterForm(ModelBinding(ExperimentSnapshot(definition.model, definition.settings)),
                         presentation=definition.presentation)
    form.search.setText("wavelength")
    assert not form._items["model.laser"].isHidden()
    assert form._items["settings"].isHidden()
    form.select_module("settings")
    assert not form.search.text()
    form.select_module("")
    connection = next(button for button in form.stack.currentWidget().findChildren(QPushButton)
                      if button.text() == "Optical attenuation")
    connection.click()
    assert form.tree.currentItem() is form._items["model.attenuation"]
    form.close()


def test_invalid_hidden_input_is_revealed_and_original_objects_are_unchanged(app):
    window = SimulationWindow(default_models())
    window.tabs.setCurrentIndex(4)
    page = window.current_page
    path = "model.rabi_rad_s.pulses.1.phase_rad"
    original = page.definition.model.rabi_rad_s.pulses[1].phase_rad
    page.form.editors[path].setText("not a phase")
    window._run()
    assert not window.controller.busy
    assert page.form.tree.currentItem() is page.form._items["model.rabi_rad_s.pulses.1"]
    assert page.form.editors[path].property("invalid")
    assert path in window.error.text()
    page.form.editors[path].setText("1.25")
    assert not page.form.editors[path].property("invalid")
    assert page.form.snapshot().model.rabi_rad_s.pulses[1].phase_rad == 1.25
    assert page.definition.model.rabi_rad_s.pulses[1].phase_rad == original
    # Constructor-level errors still validate the complete physical sequence.
    page.form.editors["model.rabi_rad_s.pulses.1.start_s"].setText("0")
    with pytest.raises(BindingError, match="must not overlap"):
        page.form.snapshot()
    window.close()


def test_definition_without_runner_is_an_editor(app):
    window = SimulationWindow([ModelDefinition("Custom setup", Setup())])
    assert not window.run_button.isEnabled()
    assert window.current_page.form.snapshot().model == Setup()
    window.close()


@pytest.mark.parametrize("index", [0, 1, 4])
def test_generated_forms_can_run_existing_background_recipes(app, index):
    if index != 1:
        pytest.importorskip("qutip")
    definition = default_models()[index]
    definition = replace(
        definition, settings=replace(definition.settings, num_steps=40, save_every=2),
    )
    window = SimulationWindow([definition])
    errors = []
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    window.controller.failed.connect(lambda message, details: errors.append((message, details)))
    window.controller.finished.connect(loop.quit)
    try:
        window.run_button.click()
        assert window.controller.busy
        assert not window.tabs.isEnabled()
        timer.start(20000)
        loop.exec()
        assert not window.controller.busy, "Background calculation timed out"
        assert not errors
        assert window.current_page.result.fraction == 1.0
        assert len(window.current_page.result.x) == 21
        assert window.plot_button.isEnabled()
        # Editing any hidden module invalidates the displayed result.
        window.current_page.form.editors["settings.num_steps"].setText("50")
        assert window.current_page.result is None
        assert not window.plot_button.isEnabled()
    finally:
        timer.stop()
        window.controller.wait_for_shutdown()
        # Deliver any queued completion before destroying the window.
        app.processEvents()
        window.close()
