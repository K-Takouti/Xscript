"""Generic model workbench: generated forms, job lifecycle and separate plots."""

from __future__ import annotations

import logging
import json
import sys
from dataclasses import dataclass
from typing import Optional, Sequence

from .binding import ExperimentSnapshot, ModelBinding, ModelDefinition, RunView
from .controller import RunController
from .forms import ParameterForm
from .theme import apply_workbench_theme

from PyQt6.QtCore import Qt, pyqtSlot
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMainWindow, QProgressBar,
    QPushButton, QTabWidget, QVBoxLayout, QWidget, QDialog, QPlainTextEdit,
)


@dataclass
class _ModelPage:
    definition: ModelDefinition
    form: ParameterForm
    revision: int = 0
    result: Optional[RunView] = None


class SimulationWindow(QMainWindow):
    """Render supplied model definitions without knowing their physics or fields."""

    def __init__(self, definitions: Sequence[ModelDefinition]) -> None:
        super().__init__()
        if not definitions:
            raise ValueError("Supply at least one ModelDefinition")
        self.setWindowTitle("Xscript — Model workbench")
        self.resize(1120, 800)
        self.setMinimumSize(780, 560)
        apply_workbench_theme(self)
        self.controller = RunController(self)
        self.pages = []
        self._active_index = None
        self._active_revision = None
        self._figures: set = set()
        self._closing = False
        self._cancel_requested = False

        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        heading = QLabel("Model workbench")
        heading.setObjectName("app_title")
        layout.addWidget(heading)
        introduction = QLabel("Explore the modules, edit physical inputs, then run a calculation.")
        introduction.setProperty("muted", True)
        introduction.setWordWrap(True)
        layout.addWidget(introduction)
        self.tabs = QTabWidget()
        for index, definition in enumerate(definitions):
            binding = ModelBinding(ExperimentSnapshot(
                definition.model, definition.settings
            ))
            form = ParameterForm(
                binding, presentation=definition.presentation,
                title=definition.title, description=definition.description,
            )
            self.pages.append(_ModelPage(definition, form))
            self.tabs.addTab(form, definition.title)
            form.changed.connect(lambda path, i=index: self._inputs_changed(i, path))
        layout.addWidget(self.tabs, 1)

        buttons = QHBoxLayout()
        self.run_button = QPushButton("Run calculation")
        self.run_button.setObjectName("run_button")
        self.run_button.setShortcut("Ctrl+Return")
        self.run_button.clicked.connect(self._run)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setObjectName("cancel_button")
        self.cancel_button.setShortcut("Escape")
        self.cancel_button.clicked.connect(self._cancel)
        self.plot_button = QPushButton("Plot")
        self.plot_button.setObjectName("plot_button")
        self.plot_button.clicked.connect(self._plot)
        self.details_button = QPushButton("Run details")
        self.details_button.clicked.connect(self._details)
        for button in (self.run_button, self.cancel_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        for button in (self.plot_button, self.details_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        self.status = QLabel("Ready.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.error = QLabel()
        self.error.setObjectName("error")
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        self.controller.started.connect(self._started)
        self.controller.progress.connect(self._progress)
        self.controller.succeeded.connect(self._succeeded)
        self.controller.cancelled.connect(self._cancelled)
        self.controller.failed.connect(self._failed)
        self.controller.finished.connect(self._finished)
        self.tabs.currentChanged.connect(self._tab_changed)
        self._tab_changed()

    @property
    def current_page(self):
        return self.pages[self.tabs.currentIndex()]

    def _sync_controls(self) -> None:
        available = not self.controller.busy and not self._closing
        self.tabs.setEnabled(available)
        self.run_button.setEnabled(available and self.current_page.definition.runner is not None)
        self.cancel_button.setEnabled(
            self.controller.busy and not self._cancel_requested and not self._closing
        )
        self.plot_button.setEnabled(available and self.current_page.result is not None)
        self.details_button.setEnabled(available and self.current_page.result is not None)

    def _tab_changed(self) -> None:
        page = self.current_page
        self.error.hide()
        self.progress.setRange(0, 1000)
        self.progress.setValue(round(1000 * page.result.fraction) if page.result else 0)
        self.status.setText(
            page.result.summary if page.result else (
                "Ready." if page.definition.runner else "Model editor — no run recipe registered."
            )
        )
        self._sync_controls()

    def _inputs_changed(self, index: int, path: str) -> None:
        page = self.pages[index]
        page.revision += 1
        page.result = None
        if index == self.tabs.currentIndex():
            self.plot_button.setEnabled(False)
            self.details_button.setEnabled(False)
            if not self.controller.busy:
                self.error.hide()
                self.status.setText(f"Changed {path}. Run to calculate these values.")

    @pyqtSlot()
    def _run(self) -> None:
        if self.controller.busy or self._closing or self.current_page.definition.runner is None:
            return
        try:
            page = self.current_page
            snapshot = page.form.snapshot()
            self._active_index = self.tabs.currentIndex()
            self._active_revision = page.revision
            page.result = None
            self.error.hide()
            self._cancel_requested = False
            self.controller.start(page.definition.runner, snapshot)
        except Exception as error:
            self.current_page.form.focus_error(str(error))
            self._failed(str(error), "")
            self._sync_controls()

    @pyqtSlot()
    def _started(self) -> None:
        self.progress.setRange(0, 0)
        self.status.setText("Starting calculation…")
        self._sync_controls()

    @pyqtSlot(object)
    def _progress(self, progress) -> None:
        self.progress.setRange(0, 1000)
        self.progress.setValue(round(1000 * progress.fraction))
        if not self._cancel_requested and not self._closing:
            self.status.setText(
                f"Running — {progress.steps_completed:,} / {progress.total_steps:,} checkpoints"
            )

    @pyqtSlot()
    def _cancel(self) -> None:
        if self.controller.busy:
            self._cancel_requested = True
            self.controller.cancel()
            self.status.setText("Cancelling at the next calculation checkpoint…")
            self._sync_controls()

    @pyqtSlot(object)
    def _succeeded(self, result) -> None:
        if not isinstance(result, RunView):
            self._failed("Run recipes must return a RunView.", "")
            return
        page = self.pages[self._active_index]
        if page.revision != self._active_revision:
            self.status.setText("Inputs changed during execution. Run again to update the result.")
            return
        page.result = result
        self.progress.setRange(0, 1000)
        self.progress.setValue(round(1000 * result.fraction))
        self.status.setText(result.summary + " Click Plot to view it.")

    @pyqtSlot()
    def _cancelled(self) -> None:
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.status.setText("Cancelled before a result was available.")

    @pyqtSlot(str, str)
    def _failed(self, message: str, details: str) -> None:
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.status.setText("Calculation failed. Check the input path or error below.")
        self.error.setText(message)
        self.error.show()
        logging.getLogger(__name__).error("%s\n%s", message, details)

    @pyqtSlot()
    def _finished(self) -> None:
        self._sync_controls()
        if self._closing:
            self.close()

    @pyqtSlot()
    def _plot(self) -> None:
        result = self.current_page.result
        if result is None or self.controller.busy:
            return
        try:
            import matplotlib
            if "matplotlib.pyplot" not in sys.modules:
                matplotlib.use("qtagg")
            elif matplotlib.get_backend().lower() != "qtagg":
                raise RuntimeError("Plot requires a Qt backend; launch xscript-gui separately.")
            from xscript.tools import plot_line, plot_show

            axes = None
            for label, values in result.series.items():
                axes = plot_line(
                    result.x, values, label=label, ax=axes,
                    title=result.title, x_label=result.x_label, y_label=result.y_label,
                    figsize=(8, 4.5), marker="." if len(result.x) == 1 else None,
                )
            if axes is None:
                raise ValueError("The recipe returned no plot series")
            self._figures.add(axes.figure)
            axes.figure.canvas.mpl_connect("close_event", self._figure_closed)
            plot_show(block=False)
        except Exception as error:
            self.error.setText(f"Could not open plot: {error}")
            self.error.show()

    def _figure_closed(self, event) -> None:
        self._figures.discard(event.canvas.figure)

    @pyqtSlot()
    def _details(self) -> None:
        result = self.current_page.result
        if result is None:
            return
        dialog = QDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle("Run inputs and numerical settings")
        dialog.resize(800, 600)
        view = QPlainTextEdit(dialog)
        view.setReadOnly(True)
        view.setPlainText(json.dumps(result.metadata, indent=2, ensure_ascii=False,
            default=lambda value: {"type": type(value).__name__, "shape": getattr(value, "shape", None)}))
        layout = QVBoxLayout(dialog)
        layout.addWidget(view)
        dialog.show()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.controller.busy:
            self._closing = True
            self._cancel()
            self.status.setText("Cancelling the calculation and closing…")
            event.ignore()
            return
        if self._figures:
            from matplotlib import pyplot
            for figure in tuple(self._figures):
                pyplot.close(figure)
        event.accept()


def run(definitions: Optional[Sequence[ModelDefinition]] = None) -> int:
    """Launch supplied definitions; the default catalog is only application wiring."""
    if QApplication.instance() is not None:
        raise RuntimeError("Instantiate SimulationWindow when using an existing QApplication.")
    app = QApplication(sys.argv)
    app.setApplicationName("Xscript")
    if definitions is None:
        from .workspace import ExperimentWindow
        window = ExperimentWindow()
    else:
        window = SimulationWindow(definitions)
    window.show()
    try:
        return app.exec()
    finally:
        window.controller.wait_for_shutdown()
