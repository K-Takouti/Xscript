"""Scalar grid scans, with optional bounded process execution and progress."""

from dataclasses import dataclass
from itertools import islice, product
from typing import Callable, Optional

import numpy as np

from xscript.runtime.execution import JobCancelled, ProcessWorker


@dataclass(frozen=True)
class Scan2DConfig:
    x: np.ndarray
    y: np.ndarray
    func: Callable[[float, float], float]
    x_label: str = "x"
    y_label: str = "y"
    z_label: str = "z"


@dataclass(frozen=True)
class Scan2DResult:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    x_label: str = "x"
    y_label: str = "y"
    z_label: str = "z"


def _scan_batch(payload):
    function, points = payload
    return [function(x, y) for y, x in points]


def _scan_batches(function, points, size):
    while True:
        batch = tuple(islice(points, size))
        if not batch:
            return
        yield function, batch


def scan_2d(
    scan_2d_config: Scan2DConfig,
    *,
    worker: Optional[ProcessWorker] = None,
    batch_size: int = 32,
    max_pending: Optional[int] = None,
    on_progress: Optional[Callable[[int, int], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
) -> Scan2DResult:
    """Evaluate func(x, y); z[i, j] corresponds to y[i], x[j].

    Sequential by default. Supply an open ProcessWorker for parallel batches;
    func must then be importable and inputs serializable. max_pending bounds
    queued batches. Progress receives (completed_points, total_points) in the
    calling thread. Cancellation raises JobCancelled; a running batch is allowed
    to finish. Use smaller batches for slow points or quicker cancellation.
    """
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("batch_size must be a positive integer")
    conf = scan_2d_config
    x, y = np.asarray(conf.x, dtype=float), np.asarray(conf.y, dtype=float)
    if x.ndim != 1 or y.ndim != 1 or not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
        raise ValueError("x and y must be finite one-dimensional arrays")
    z = np.empty((len(y), len(x)))
    flat = z.ravel()
    total = flat.size
    completed = 0
    if on_progress is not None:
        on_progress(0, total)
    points = product(y, x)
    if worker is None:
        # Serial work checks cancellation at every point.
        results = map(_scan_batch, _scan_batches(conf.func, points, 1))
    else:
        results = worker.map(
            _scan_batch, _scan_batches(conf.func, points, batch_size),
            max_pending=max_pending, should_cancel=should_cancel,
        )
    try:
        while completed < total:
            if should_cancel is not None and should_cancel():
                raise JobCancelled("Scan cancelled")
            values = np.asarray(next(results), dtype=float)
            if values.ndim != 1:
                raise ValueError("scan functions must return one real scalar per point")
            flat[completed:completed + len(values)] = values
            completed += len(values)
            if on_progress is not None:
                on_progress(completed, total)
    finally:
        if worker is not None:
            results.close()
    return Scan2DResult(x.copy(), y.copy(), z, conf.x_label, conf.y_label, conf.z_label)


def scan_2d_plot(scan_result: Scan2DResult) -> None:
    from .tools_plot import plot_2d

    plot_2d(
        scan_result.x, scan_result.y, scan_result.z,
        x_label=scan_result.x_label, y_label=scan_result.y_label,
        colorbar_label=scan_result.z_label,
    )


__all__ = ["Scan2DConfig", "Scan2DResult", "scan_2d", "scan_2d_plot"]
