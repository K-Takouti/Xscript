# ProcessWorker — Python 3.9+

A standard-library worker for long-running CPU jobs. Every active job uses a dedicated spawned process; a `ThreadPoolExecutor` schedules at most `max_workers` processes. Individual jobs can be killed without breaking unrelated jobs. **This costs a new process startup for each job**, so batch very short tasks.

## Example

```python
import time
from xscript.runtime.execution import ProcessWorker


def calculate(context, steps):
    for i in range(steps):
        context.raise_if_cancelled()
        # Do one chunk of your numerical calculation here.
        context.report_progress({"done": i + 1, "total": steps})
    return "finished"


if __name__ == "__main__":
    with ProcessWorker(max_workers=2) as worker:
        job = worker.submit(calculate, 1000, with_context=True)
        while not job.done():
            print(job.status, job.latest_progress())
            time.sleep(0.1)
        print(job.result())  # Raises exceptions on failure or cancellation.
```

- `job.cancel()` requests cooperative cancellation; queued jobs cancel immediately.
- `job.cancel(grace_period=2.0)` requests cancellation, then kills that job if it has not finished within 2 seconds.
- `job.force_cancel()` kills only the job's process immediately.
- `worker.shutdown(cancel=True)` gives remaining jobs 5 seconds to stop, then kills any still running.
- `job.status`: `queued`, `starting`, `running`, `cancelling`, `completed`, `cancelled`, `failed`.
- `job.info`: job ID, status, PID, and timestamps.
- `job.latest_progress()` retains the newest value, including after the job finishes.
- `job.result(timeout=...)` returns the result or raises a cancellation/failure exception.
- Returning a partial result after a cancellation request counts as `completed`, not `cancelled`, preserving the original behavior.

**Constraints:** Functions and inputs must be importable/pickle-serializable. Progress updates are limited to 64 KiB each. Forced termination is abrupt and should not be used for jobs that must cleanly commit files or database changes. Direct child processes are terminated, not any subprocesses they may have started. Keep GUI polling outside the GUI event loop's blocking methods.

## Tests

```bash
python -m pytest -q tests/runtime/execution/test_worker.py
```

Tests cover normal execution, progress, queued and cooperative cancellation, partial results, forced cancellation, cancellation escalation, serialization failures, worker crashes, ordering and concurrency, and shutdown. Tested on Python 3.13; Python 3.9 syntax was parsed, but a Python 3.9 runtime was not available for execution tests.
