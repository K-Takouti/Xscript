"""Qt job lifecycle around the existing process worker; no model or widget code."""

from __future__ import annotations

import traceback
from math import isfinite
from concurrent.futures import CancelledError
from threading import Event
from typing import Callable, Optional

from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot

from xscript.runtime.execution import ProcessWorker


class _ProcessTask(QThread):
    """Own process startup, polling and shutdown away from the GUI event loop.

    The thread only coordinates a ProcessWorker. The submitted function performs
    the calculation in a spawned process and receives no Qt objects. Output is
    read only after this thread has finished and the process has shut down.
    """

    progress = pyqtSignal(object)

    def __init__(self, function: Callable, request: object, parent: QObject,
                 cancellation_grace_s: float) -> None:
        super().__init__(parent)
        self.function = function
        self.request = request
        self.cancel_requested = Event()
        self.cancellation_grace_s = cancellation_grace_s
        self.value = None
        self.cancelled = False
        self.error: Optional[tuple[str, str]] = None

    def run(self) -> None:
        try:
            if self.cancel_requested.is_set():
                self.cancelled = True
                return
            with ProcessWorker() as worker:
                if self.cancel_requested.is_set():
                    self.cancelled = True
                    return
                job = worker.submit(self.function, self.request, with_context=True)
                previous = None
                cancellation_sent = False
                while not job.done():
                    if self.cancel_requested.is_set() and not cancellation_sent:
                        job.cancel(grace_period=self.cancellation_grace_s)
                        cancellation_sent = True
                    progress = job.latest_progress()
                    if progress is not None and progress is not previous:
                        self.progress.emit(progress)
                        previous = progress
                    self.msleep(50)
                progress = job.latest_progress()
                if progress is not None and progress is not previous:
                    self.progress.emit(progress)
                self.value = job.result()
        except CancelledError:
            self.cancelled = True
        except Exception as error:
            self.error = (f"{type(error).__name__}: {error}", traceback.format_exc())


class RunController(QObject):
    """One active job, queued Qt notifications, and bounded cancellation.

    Supply an importable function accepting (JobContext, request) and a plain,
    serializable request. The controller does not interpret parameters/results.
    Keep it alive until finished; window closing should request cancellation and
    wait asynchronously for the finished signal before destroying widgets.
    Unresponsive jobs are terminated after cancellation_grace_s (default 5 s).
    Cooperative partial results remain available; force-terminated jobs have none.
    """

    started = pyqtSignal()
    progress = pyqtSignal(object)
    succeeded = pyqtSignal(object)
    cancelled = pyqtSignal()
    failed = pyqtSignal(str, str)
    finished = pyqtSignal()

    def __init__(self, parent: Optional[QObject] = None, *,
                 cancellation_grace_s: float = 5.0) -> None:
        super().__init__(parent)
        if not isfinite(cancellation_grace_s) or cancellation_grace_s < 0:
            raise ValueError("cancellation_grace_s must be finite and nonnegative")
        self.cancellation_grace_s = cancellation_grace_s
        self._task: Optional[_ProcessTask] = None

    @property
    def busy(self) -> bool:
        return self._task is not None

    def start(self, function: Callable, request: object) -> None:
        if self.busy:
            raise RuntimeError("A calculation is already running")
        task = _ProcessTask(function, request, self, self.cancellation_grace_s)
        task.progress.connect(self._report_progress)
        task.finished.connect(self._complete)
        self._task = task
        task.start()
        self.started.emit()

    @pyqtSlot()
    def cancel(self) -> None:
        if self._task is not None:
            self._task.cancel_requested.set()

    @pyqtSlot(object)
    def _report_progress(self, progress: object) -> None:
        self.progress.emit(progress)

    @pyqtSlot()
    def _complete(self) -> None:
        task = self._task
        if task is None:
            return
        self._task = None
        if task.error is not None:
            self.failed.emit(*task.error)
        elif task.cancelled:
            self.cancelled.emit()
        else:
            self.succeeded.emit(task.value)
        task.deleteLater()
        self.finished.emit()

    def wait_for_shutdown(self) -> None:
        """Final cleanup after the application event loop exits, not a UI action."""
        if self._task is not None:
            self.cancel()
            self._task.wait()
