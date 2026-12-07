"""Run with: python -m pytest -q tests/execution/test_worker.py"""

import ast
import multiprocessing as mp
import os
import time
from pathlib import Path
from concurrent.futures import CancelledError
from queue import Full

import numpy as np
import pytest

from xscript.execution.worker import (
    JobCancelled, JobCrashed, ProcessJob, ProcessWorker, RemoteJobError,
    SharedArray, attached_shared_array,
)


def square(number):
    return number * number


def sleep_square(number, seconds=0.15):
    time.sleep(seconds)
    return square(number)


def reports_and_crashes(ctx):
    ctx.report_progress({"step": 42})
    os._exit(27)


def report_ongoing(ctx):
    for i in range(7):
        ctx.report_progress(i)
        time.sleep(0.055)
    return "done"


def loop_forever():
    while True:
        time.sleep(0.05)


def cooperative(ctx):
    ctx.report_progress("started")
    while True:
        ctx.raise_if_cancelled()
        time.sleep(0.03)


def throws():
    raise ValueError("bad input")


class DetailedError(Exception):
    def __init__(self, message, detail):
        super().__init__(message)
        self.detail = detail


def throws_custom_error():
    raise DetailedError("custom failure", "extra context")


def test_exception_that_cannot_be_unpickled_preserves_remote_traceback():
    with ProcessWorker() as worker:
        job = worker.submit(throws_custom_error)
        with pytest.raises(RemoteJobError, match="custom failure") as caught:
            job.result(timeout=8)
        assert "throws_custom_error" in caught.value.remote_traceback
        assert job.status == "failed"
        assert worker.submit(square, 3).result(timeout=8) == 9


def shared_sum(spec):
    with attached_shared_array(spec) as data:
        return float(data.sum())


def shared_write(spec):
    with attached_shared_array(spec) as data:
        data[:] = 17.0
        return data.size


def test_success_map_and_errors():
    with ProcessWorker(max_workers=2, max_pending=3) as worker:
        assert worker.submit(square, 12).result(timeout=8) == 144
        assert list(worker.map(square, range(12), max_pending=10)) == [i*i for i in range(12)]
        job = worker.submit(throws)
        with pytest.raises(ValueError, match="bad input"):
            job.result(timeout=8)
        assert job.status == "failed"
        assert hasattr(job.exception(), "remote_traceback")


def test_backpressure_and_queued_cancellation():
    with ProcessWorker(max_workers=1, max_pending=2) as worker:
        first = worker.submit(sleep_square, 3, 0.6)
        second = worker.submit(square, 4)
        with pytest.raises(Full):
            worker.submit(square, 5)
        assert second.cancel()
        assert second.status == "cancelled"
        with pytest.raises(CancelledError):
            second.result()
        # Cancellation releases a submission slot promptly.
        third = worker.submit(square, 5)
        assert first.result(timeout=8) == 9
        assert third.result(timeout=8) == 25


def test_crash_preserves_progress():
    with ProcessWorker(max_workers=1) as worker:
        job = worker.submit(reports_and_crashes, with_context=True)
        with pytest.raises(JobCrashed):
            job.result(timeout=8)
        assert job.status == "failed"
        assert job.latest_progress() == {"step": 42}
        assert worker.submit(square, 6).result(timeout=8) == 36


def test_live_progress_and_cooperative_cancellation():
    with ProcessWorker(max_workers=1) as worker:
        job = worker.submit(report_ongoing, with_context=True)
        start = time.monotonic()
        while job.latest_progress() is None and time.monotonic() - start < 8:
            time.sleep(0.02)
        assert job.latest_progress() is not None
        assert job.result(timeout=8) == "done"
        assert job.latest_progress() == 6

        job = worker.submit(cooperative, with_context=True)
        start = time.monotonic()
        while job.latest_progress() is None and time.monotonic() - start < 8:
            time.sleep(0.02)
        assert job.cancel(grace_period=1)
        with pytest.raises(JobCancelled):
            job.result(timeout=8)
        assert job.status == "cancelled"
        assert job.latest_progress() == "started"


def test_force_cancel():
    with ProcessWorker(max_workers=2, max_pending=3) as worker:
        stuck = worker.submit(loop_forever)
        other = worker.submit(sleep_square, 10, 0.25)
        deadline = time.monotonic() + 8
        while stuck.status not in ("running", "failed") and time.monotonic() < deadline:
            time.sleep(0.02)
        assert stuck.force_cancel()
        with pytest.raises(JobCancelled):
            stuck.result(timeout=8)
        assert other.result(timeout=8) == 100


def test_force_cancel_tolerates_process_handle_closed_by_runner():
    job = ProcessJob()
    job._future.set_running_or_notify_cancel()
    job._status = "running"
    process = mp.get_context("spawn").Process()
    process.close()
    # Model the runner closing the handle after force_cancel captures it.
    job._process = process
    assert job.force_cancel()
    assert job.status == "cancelling"


def test_shared_numpy():
    arr = np.arange(400_000, dtype=np.float64)
    with ProcessWorker(max_workers=2, max_pending=2) as worker:
        with SharedArray.from_array(arr) as shared:
            assert shared.array.flags.writeable is False
            jobs = [worker.submit(shared_sum, shared.spec) for _ in range(2)]
            assert [job.result(timeout=8) for job in jobs] == [float(arr.sum())] * 2
        with SharedArray.from_array(np.zeros(16), readonly=False) as shared:
            assert worker.submit(shared_write, shared.spec).result(timeout=8) == 16
            assert np.array_equal(shared.array, np.full(16, 17.0))
        with SharedArray.from_array(np.array([], dtype=np.float64)) as empty:
            assert worker.submit(shared_sum, empty.spec).result(timeout=8) == 0.0
        with pytest.raises(TypeError):
            SharedArray.from_array(np.array([object()], dtype=object))


def test_file_descriptors_do_not_grow():
    if not os.path.exists("/proc/self/fd"):
        pytest.skip("Linux-only fd check")
    before = len(os.listdir("/proc/self/fd"))
    retained = []
    with ProcessWorker(max_workers=2, max_pending=3) as worker:
        for i in range(18):
            job = worker.submit(square, i)
            assert job.result(timeout=8) == i*i
            retained.append(job)
    after = len(os.listdir("/proc/self/fd"))
    assert after <= before + 4, (before, after)
    assert all(j._process is None for j in retained)


def test_map_during_other_work_saturating_capacity():
    with ProcessWorker(max_workers=1, max_pending=1) as worker:
        other = worker.submit(sleep_square, 8, 0.3)
        assert list(worker.map(square, [1, 2, 3])) == [1, 4, 9]
        assert other.result(timeout=8) == 64


def test_worker_config_validation():
    for wrong in (True, 0, -1, 1.5, '3'):
        with pytest.raises((ValueError, TypeError)):
            ProcessWorker(max_pending=wrong)
