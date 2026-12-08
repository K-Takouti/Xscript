"""Cancellation stays responsive even when a native calculation never polls."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication

from xscript.application.gui.controller import RunController


def unresponsive(context, request):
    context.report_progress("ready")
    while True:
        time.sleep(0.05)


def cooperative_partial(context, request):
    context.report_progress("ready")
    while not context.cancel_requested():
        time.sleep(0.01)
    return {"finish_reason": "cancelled", "value": request}


@pytest.mark.parametrize("function,partial", [(unresponsive, False), (cooperative_partial, True)])
def test_cancel_escalates_and_preserves_cooperative_partial_results(function, partial):
    app = QApplication.instance() or QApplication([])
    controller = RunController(cancellation_grace_s=2.0 if partial else 0.25)
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    results, errors, cancelled, ready = [], [], [], []

    def cancel_after_start(progress):
        ready.append(progress)
        controller.cancel()

    controller.progress.connect(cancel_after_start)
    controller.succeeded.connect(results.append)
    controller.cancelled.connect(lambda: cancelled.append(True))
    controller.failed.connect(lambda message, details: errors.append(message))
    controller.finished.connect(loop.quit)
    try:
        controller.start(function, 42)
        timer.start(8000)
        loop.exec()
        assert ready and set(ready) == {"ready"}
        assert not controller.busy, "Unresponsive computation did not terminate"
        assert not errors
        if partial:
            assert results == [{"finish_reason": "cancelled", "value": 42}]
            assert not cancelled
        else:
            assert cancelled == [True]
            assert not results
    finally:
        timer.stop()
        controller.wait_for_shutdown()
        app.processEvents()


@pytest.mark.parametrize("grace", [-1, float("nan"), float("inf")])
def test_invalid_cancellation_grace_is_rejected(grace):
    with pytest.raises(ValueError, match="finite and nonnegative"):
        RunController(cancellation_grace_s=grace)
