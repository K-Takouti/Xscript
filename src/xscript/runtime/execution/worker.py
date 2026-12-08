"""Python 3.9+ process jobs with progress, cancellation and crash isolation.

Each active job runs in its OWN spawned process (not a ProcessPoolExecutor).
A bounded ThreadPoolExecutor schedules at most ``max_workers`` processes.
An in-flight submission limit prevents unbounded queue growth (queue.Full).
This deliberately trades process start-up cost for the ability to terminate a
single stuck job without interrupting unrelated work, using only public APIs.

Create ProcessWorker under ``if __name__ == '__main__':``. Job functions must
be importable top-level callables; their arguments and return values must be
pickle-serializable. Do not send GUI objects to child processes.
"""

from __future__ import annotations

import multiprocessing as mp
import os
import pickle
import time
import traceback
import uuid
from collections import deque
from contextlib import contextmanager
from concurrent.futures import (
    CancelledError, Future, ThreadPoolExecutor, TimeoutError, wait,
)
from dataclasses import dataclass
from multiprocessing.connection import Connection
from queue import Full
from threading import Condition, Lock, Timer
from typing import Any, Callable, Generic, Iterable, Iterator, Literal, Optional, TypeVar

ResultT = TypeVar("ResultT")
JobStatus = Literal["queued", "starting", "running", "cancelling",
                    "completed", "cancelled", "failed"]
_MAX_PROGRESS_BYTES = 64 * 1024


class JobCancelled(CancelledError):
    """The job cooperatively stopped or was forcibly cancelled."""


class JobCrashed(RuntimeError):
    """A child process exited without reporting a result."""


class RemoteJobError(RuntimeError):
    """A child exception or result could not be serialized across processes."""


@dataclass(frozen=True)
class JobInfo:
    job_id: str
    status: JobStatus
    submitted_at: float
    started_at: Optional[float]
    finished_at: Optional[float]
    cancellation_requested_at: Optional[float]
    pid: Optional[int]


@dataclass
class JobContext:
    """Available in child functions when ``with_context=True``.

    Call ``raise_if_cancelled`` between chunks of CPU work. Progress updates
    must be pickle-serializable and at most 64 KiB; the newest value is retained.
    """

    _cancel_event: Any
    _progress_connection: Connection
    _last_progress: Any = None

    def cancel_requested(self) -> bool:
        return self._cancel_event.is_set()

    def raise_if_cancelled(self) -> None:
        if self.cancel_requested():
            raise JobCancelled("Calculation cancelled")

    def report_progress(self, progress: object) -> None:
        """Synchronously send a progress checkpoint to the parent process.

        The parent can retain a checkpoint even if the child crashes immediately
        afterward. Unlike multiprocessing.Queue, a Pipe has no feeder thread.
        """
        payload = pickle.dumps(progress, protocol=pickle.HIGHEST_PROTOCOL)
        if len(payload) > _MAX_PROGRESS_BYTES:
            raise ValueError("Progress update exceeds 64 KiB")
        self._progress_connection.send(("progress", progress))
        self._last_progress = progress


def _send_error(connection: Connection, error: BaseException, progress: Any) -> None:
    tb = traceback.format_exc()
    try:
        # Exception constructors can require arguments absent from .args:
        # dumping succeeds, but rebuilding the exception in the parent fails.
        pickle.loads(pickle.dumps(error))
    except BaseException:
        error = RemoteJobError("{}: {}\n{}".format(
            type(error).__name__, error, tb))
    connection.send(("error", error, tb, progress))


def _child_entry(
    connection: Connection,
    cancellation_event: Any,
    with_context: bool,
    function: Callable[..., Any],
    args: tuple,
    kwargs: dict,
) -> None:
    context = JobContext(cancellation_event, connection) if with_context else None
    try:
        connection.send(("started", os.getpid(), time.time()))
        if cancellation_event.is_set():
            raise JobCancelled("Calculation cancelled before starting")
        try:
            result = (function(context, *args, **kwargs)
                      if with_context else function(*args, **kwargs))
        except JobCancelled:
            connection.send(("cancelled", "Calculation cancelled",
                             context._last_progress if context else None))
        except BaseException as error:
            _send_error(connection, error,
                        context._last_progress if context else None)
        else:
            try:
                connection.send(("result", result,
                                 context._last_progress if context else None))
            except BaseException as error:
                _send_error(connection,
                            RemoteJobError("Result could not be sent: {}".format(error)),
                            context._last_progress if context else None)
    except JobCancelled:
        connection.send(("cancelled", "Calculation cancelled", None))
    finally:
        connection.close()


class ProcessJob(Generic[ResultT]):
    """Parent-side handle for a submitted computation."""

    def __init__(self) -> None:
        self._future: Future = Future()
        self._lock = Lock()
        self._status: JobStatus = "queued"
        self._job_id = uuid.uuid4().hex
        self._submitted_at = time.time()
        self._started_at: Optional[float] = None
        self._finished_at: Optional[float] = None
        self._cancellation_requested_at: Optional[float] = None
        self._pid: Optional[int] = None
        self._cancel_event: Any = None
        self._process: Any = None
        self._last_progress: Any = None
        self._cancel_requested = False
        self._forced = False
        # Protects terminal state even in the brief interval before Future is
        # resolved. Cancellation must never overwrite a finished job's status.
        self._terminal = False
        self._timer: Optional[Timer] = None

    @property
    def job_id(self) -> str:
        return self._job_id

    @property
    def status(self) -> JobStatus:
        with self._lock:
            return self._status

    @property
    def info(self) -> JobInfo:
        with self._lock:
            return JobInfo(self._job_id, self._status, self._submitted_at,
                           self._started_at, self._finished_at,
                           self._cancellation_requested_at, self._pid)

    def done(self) -> bool:
        return self._future.done()

    def cancel(self, *, grace_period: Optional[float] = None) -> bool:
        """Request cancellation. Optionally terminate after ``grace_period`` seconds.

        A queued job is cancelled immediately. A running calculation must check
        its JobContext; regular callables can only be stopped by force_cancel().
        A function that RETURNS a partial result remains ``completed``.
        """
        if grace_period is not None and grace_period < 0:
            raise ValueError("grace_period must not be negative")
        with self._lock:
            if self._terminal or self._future.done():
                return False
            self._cancel_requested = True
            if self._cancellation_requested_at is None:
                self._cancellation_requested_at = time.time()
            if self._status == "queued" and self._future.cancel():
                self._terminal = True
                self._status = "cancelled"
                self._finished_at = time.time()
                return True
            self._status = "cancelling"
            if self._cancel_event is not None:
                self._cancel_event.set()
            if grace_period is not None and self._timer is None:
                timer = Timer(grace_period, self.force_cancel)
                timer.daemon = True
                self._timer = timer
                timer.start()
        return True

    def force_cancel(self) -> bool:
        """Terminate only this job's process (Python 3.9 public API)."""
        # Setting _forced and requesting cancellation must be atomic with
        # _finish(); otherwise a completed job could be killed afterward.
        with self._lock:
            if self._terminal or self._future.done():
                return False
            self._forced = True
            self._cancel_requested = True
            if self._cancellation_requested_at is None:
                self._cancellation_requested_at = time.time()
            if self._status == "queued" and self._future.cancel():
                self._terminal = True
                self._status = "cancelled"
                self._finished_at = time.time()
                return True
            self._status = "cancelling"
            if self._cancel_event is not None:
                self._cancel_event.set()
            process = self._process
            if self._timer is not None:
                self._timer.cancel()
        # A Process object can exist before start(). Calling kill() in that
        # window raises AssertionError; the runner checks _forced after start.
        if process is not None:
            try:
                # The runner can close this handle after we release _lock.
                if process.pid is not None:
                    process.kill()
            except (ValueError, OSError):
                pass
        return True

    def latest_progress(self) -> object:
        """Return the most recently received progress checkpoint."""
        with self._lock:
            return self._last_progress

    def result(self, timeout: Optional[float] = None) -> ResultT:
        return self._future.result(timeout=timeout)

    def exception(self, timeout: Optional[float] = None) -> Optional[BaseException]:
        return self._future.exception(timeout=timeout)


class ProcessWorker:
    """Run up to ``max_workers`` independent child processes concurrently.

    Isolating jobs allows one child to be terminated or crash without damaging
    other jobs. There is a process startup cost for EACH job: batch small tasks.
    """

    def __init__(self, max_workers: int = 1, *,
                 max_pending: Optional[int] = None) -> None:
        if isinstance(max_workers, bool) or not isinstance(max_workers, int):
            raise TypeError("max_workers must be an integer")
        if max_workers < 1:
            raise ValueError("max_workers must be positive")
        if max_pending is None:
            max_pending = 2 * max_workers
        if (isinstance(max_pending, bool) or not isinstance(max_pending, int)
                or max_pending < 1):
            raise ValueError("max_pending must be a positive integer")
        self._mp_context = mp.get_context("spawn")
        self._max_workers = max_workers
        self._max_pending = max_pending
        self._threads = ThreadPoolExecutor(max_workers=max_workers,
                                           thread_name_prefix="ProcessJob")
        self._active: dict[str, ProcessJob[Any]] = {}
        self._lock = Lock()
        self._slots_available = Condition(self._lock)
        self._closed = False

    def submit(
        self, function: Callable[..., ResultT], /, *args,
        with_context: bool = False, **kwargs,
    ) -> ProcessJob[ResultT]:
        """Submit without blocking; raise queue.Full if capacity is reached.

        max_pending counts both running and queued jobs. Keeping this
        nonblocking prevents a saturated worker from freezing a GUI thread.
        """
        with self._lock:
            if self._closed:
                raise RuntimeError("ProcessWorker is closed")
            if len(self._active) >= self._max_pending:
                raise Full("ProcessWorker is at max_pending capacity")
            job: ProcessJob[ResultT] = ProcessJob()
            self._active[job.job_id] = job
            try:
                self._threads.submit(self._run_job, job, function, args,
                                     kwargs, with_context)
            except BaseException:
                self._active.pop(job.job_id, None)
                raise
        job._future.add_done_callback(lambda _: self._forget_job(job.job_id))
        return job

    def _forget_job(self, job_id: str) -> None:
        with self._slots_available:
            self._active.pop(job_id, None)
            self._slots_available.notify_all()

    @staticmethod
    def _finish(job: ProcessJob[Any], status: JobStatus,
                *, value: Any = None, error: Optional[BaseException] = None,
                progress: Any = None) -> None:
        with job._lock:
            if job._terminal:
                return
            # The runner may have read _forced before a concurrent force_cancel.
            # Resolve that race here under the same lock as force_cancel().
            if job._forced:
                status = "cancelled"
                value = None
                error = JobCancelled("Job force-terminated")
            # Commit the terminal state before publishing the Future result.
            # cancel() and force_cancel() now see a consistent, final status.
            job._terminal = True
            job._status = status
            job._finished_at = time.time()
            if progress is not None:
                job._last_progress = progress
            if job._timer is not None:
                job._timer.cancel()
        # Set the Future outside the lock: callbacks may inspect this job.
        if error is not None:
            job._future.set_exception(error)
        else:
            job._future.set_result(value)

    def _run_job(self, job: ProcessJob[Any], function: Callable[..., Any],
                 args: tuple, kwargs: dict, with_context: bool) -> None:
        if not job._future.set_running_or_notify_cancel():
            return
        receiver = sender = process = None
        try:
            cancel_event = self._mp_context.Event()
            receiver, sender = self._mp_context.Pipe(duplex=False)
            process = self._mp_context.Process(
                target=_child_entry,
                args=(sender, cancel_event, with_context,
                      function, args, kwargs),
            )
            with job._lock:
                job._cancel_event = cancel_event
                job._process = process
                if job._cancel_requested:
                    cancel_event.set()
                    skip_start = True
                else:
                    job._status = "starting"
                    skip_start = False
            if skip_start:
                self._finish(job, "cancelled", error=JobCancelled("Job cancelled before start"))
                return
            process.start()
            sender.close()
            sender = None
            with job._lock:
                if job._forced:
                    try:
                        process.kill()
                    except (ValueError, OSError):
                        pass
            outcome = None
            while outcome is None:
                if receiver.poll(0.05):
                    try:
                        message = receiver.recv()
                    except (EOFError, OSError):
                        # poll() stays ready at EOF; do not loop forever.
                        break
                    if message:
                        if message[0] == "started":
                            with job._lock:
                                job._pid = message[1]
                                job._started_at = message[2]
                                if not job._cancel_requested:
                                    job._status = "running"
                        elif message[0] == "progress":
                            with job._lock:
                                job._last_progress = message[1]
                        else:
                            outcome = message
                if outcome is None and process.exitcode is not None:
                    # Messages sent before exit must be read before declaring crash.
                    if not receiver.poll():
                        break
            if outcome is not None:
                # Child has sent its terminal result and should exit promptly.
                process.join(timeout=2.0)
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=2.0)
                if process.is_alive():
                    process.kill()
                    process.join(timeout=2.0)
            else:
                process.join(timeout=0.1)
            with job._lock:
                forced = job._forced
            if forced:
                self._finish(job, "cancelled", error=JobCancelled("Job force-terminated"))
            elif outcome is None:
                self._finish(job, "failed", error=JobCrashed(
                    "Child process exited without a result (exit code: {})".format(
                        process.exitcode)))
            elif outcome[0] == "result":
                self._finish(job, "completed", value=outcome[1], progress=outcome[2])
            elif outcome[0] == "cancelled":
                self._finish(job, "cancelled", error=JobCancelled(outcome[1]),
                             progress=outcome[2])
            elif outcome[0] == "error":
                error = outcome[1]
                try:
                    error.remote_traceback = outcome[2]
                except (AttributeError, TypeError):
                    pass
                self._finish(job, "failed", error=error, progress=outcome[3])
            else:
                self._finish(job, "failed", error=RuntimeError(
                    "Unknown child protocol response"))
        except BaseException as error:
            if process is not None and process.pid is not None:
                try:
                    if process.is_alive():
                        process.terminate()
                    process.join(timeout=2.0)
                    if process.is_alive():
                        process.kill()
                        process.join(timeout=2.0)
                except (OSError, ValueError):
                    pass
            if not job._future.done():
                self._finish(job, "failed", error=error)
        finally:
            if sender is not None:
                sender.close()
            if receiver is not None:
                receiver.close()
            # Process.close() releases the sentinel and other OS resources.
            # Always detach the process from retained job handles on exit.
            with job._lock:
                job._process = None
                job._cancel_event = None
            if process is not None:
                try:
                    if process.pid is not None:
                        process.join(timeout=0)
                    if not process.is_alive():
                        process.close()
                except (AssertionError, OSError, ValueError):
                    pass

    def map(self, function: Callable[..., ResultT], inputs: Iterable, *,
            max_pending: Optional[int] = None,
            should_cancel: Optional[Callable[[], bool]] = None) -> Iterator[ResultT]:
        """Yield results in input order without unbounded queued jobs.

        The global max_pending cap is always enforced, even if another caller
        submits work concurrently. Close the generator if abandoning it early.
        """
        limit = self._max_pending if max_pending is None else max_pending
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("max_pending must be a positive integer")
        source = iter(inputs)
        pending: deque[ProcessJob[ResultT]] = deque()
        exhausted = False
        have_item = False
        item: Any = None
        try:
            while pending or not exhausted or have_item:
                if should_cancel is not None and should_cancel():
                    raise JobCancelled("Map cancelled")
                saturated = False
                while len(pending) < limit and not exhausted:
                    if not have_item:
                        try:
                            item = next(source)
                            have_item = True
                        except StopIteration:
                            exhausted = True
                            break
                    try:
                        job = self.submit(function, item)
                    except Full:
                        saturated = True
                        break
                    pending.append(job)
                    have_item = False
                if not pending:
                    if saturated:
                        # Wait for other users of this worker to release a slot.
                        with self._slots_available:
                            self._slots_available.wait(timeout=0.05)
                    continue
                try:
                    result = pending[0].result(timeout=0.05)
                except TimeoutError:
                    if pending[0].done():  # function itself raised TimeoutError
                        result = pending[0].result()
                    else:
                        continue
                pending.popleft()
                yield result
        finally:
            for job in pending:
                job.cancel(grace_period=1.0)

    def shutdown(self, *, cancel: bool = False,
                 timeout: Optional[float] = None,
                 force: Optional[bool] = None) -> None:
        """Close submission and optionally cancel running jobs.

        shutdown() waits for natural completion. shutdown(cancel=True) requests
        cooperative cancellation, waits 5 seconds, then forcibly terminates any
        remaining jobs. Override timeout/force as needed.
        """
        if timeout is not None and timeout < 0:
            raise ValueError("timeout must not be negative")
        if force is None:
            force = cancel
        if cancel and timeout is None:
            timeout = 5.0
        with self._lock:
            self._closed = True
            jobs = list(self._active.values())
        if cancel:
            for job in jobs:
                job.cancel()
        if timeout is not None:
            _, unfinished = wait([job._future for job in jobs], timeout=timeout)
            if unfinished and force:
                for job in jobs:
                    if not job.done():
                        job.force_cancel()
                _, unfinished = wait(unfinished, timeout=5.0)
            if unfinished:
                self._threads.shutdown(wait=False)
                raise TimeoutError("Jobs still running after shutdown timeout")
        self._threads.shutdown(wait=True)

    def __enter__(self) -> ProcessWorker:
        return self

    def __exit__(self, exc_type, exc_value, tb) -> None:
        self.shutdown(cancel=exc_type is not None)

@dataclass(frozen=True)
class SharedArraySpec:
    """Small, pickle-friendly descriptor for a shared NumPy array."""

    name: str
    shape: tuple[int, ...]
    dtype: str
    readonly: bool = True


class SharedArray:
    """Own a shared-memory copy of a NumPy array.

    Requires NumPy only when used. Keep the owner alive until *all* jobs using
    its spec have finished. The context manager closes and unlinks the memory.
    Arrays exposed by ``.array`` must not be used after exiting the context.
    """

    def __init__(self, shared_memory: Any, spec: SharedArraySpec) -> None:
        self._memory = shared_memory
        self.spec = spec
        self._closed = False
        self._unlinked = False

    @classmethod
    def from_array(cls, array: Any, *, readonly: bool = True) -> SharedArray:
        """Copy an input array once; future workers attach without copying."""
        import numpy as np
        from multiprocessing.shared_memory import SharedMemory

        source = np.array(array, order="C", copy=True)
        if source.dtype.hasobject or source.dtype.fields is not None:
            raise TypeError("SharedArray supports only plain non-object NumPy dtypes")
        memory = SharedMemory(create=True, size=max(1, source.nbytes))
        try:
            view = np.ndarray(source.shape, dtype=source.dtype, buffer=memory.buf)
            view[...] = source
            del view
            spec = SharedArraySpec(memory.name, source.shape,
                                   source.dtype.str, readonly)
            return cls(memory, spec)
        except BaseException:
            memory.close()
            memory.unlink()
            raise

    @property
    def array(self) -> Any:
        """View the shared buffer in the owner process (no copy)."""
        import numpy as np

        if self._closed:
            raise RuntimeError("SharedArray is closed")
        view = np.ndarray(self.spec.shape, dtype=np.dtype(self.spec.dtype),
                          buffer=self._memory.buf)
        if self.spec.readonly:
            view.flags.writeable = False
        return view

    def close(self) -> None:
        if not self._closed:
            self._memory.close()
            self._closed = True

    def unlink(self) -> None:
        if not self._unlinked:
            self._memory.unlink()
            self._unlinked = True

    def __enter__(self) -> SharedArray:
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, tb: Any) -> None:
        try:
            self.close()
        finally:
            self.unlink()


@contextmanager
def attached_shared_array(spec: SharedArraySpec) -> Iterator[Any]:
    """Attach to an array in a child process without copying its contents.

    Example::

        def compute(spec):
            with attached_shared_array(spec) as values:
                return float(values.sum())

        with SharedArray.from_array(big_array) as shared:
            job = worker.submit(compute, shared.spec)
            print(job.result())  # finish before the shared owner is unlinked
    """
    import numpy as np
    from multiprocessing.shared_memory import SharedMemory

    memory = SharedMemory(name=spec.name)
    try:
        values = np.ndarray(spec.shape, dtype=np.dtype(spec.dtype),
                            buffer=memory.buf)
        if spec.readonly:
            values.flags.writeable = False
        try:
            yield values
        finally:
            del values
    finally:
        memory.close()
