"""Measure simulation/recording costs and actual process-result transport on Linux.

Each sample uses a fresh ProcessWorker. Reports include raw measurements and
machine/software context; no performance optimization or timing assertions occur.
Use --directory on a real disk to measure storage rather than /tmp's filesystem.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import resource
import sys
import subprocess
import tempfile
from threading import Event, Lock, Thread
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from xscript.runtime.execution import ProcessWorker


def _peak_rss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


def _rss(pid=None):
    # smaps_rollup accounts for native arrays and resident mmap pages. Unlike
    # ru_maxrss, sampling this process image excludes pre-exec launcher peaks.
    process = "self" if pid is None else str(pid)
    for line in Path(f'/proc/{process}/smaps_rollup').read_text().splitlines():
        if line.startswith('Rss:'):
            return int(line.split()[1]) * 1024
    raise RuntimeError('No RSS in /proc/self/smaps_rollup')


def _tree_rss():
    """Sum RSS across this process and descendants, including thread-spawned children.

    Shared pages can be counted more than once. This is a process-tree RSS
    upper accounting measure, not unique physical memory or OS cache usage.
    """
    pending = [os.getpid()]
    seen = set()
    total = 0
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        try:
            total += _rss(pid)
            for children in Path(f'/proc/{pid}/task').glob('*/children'):
                try:
                    pending.extend(int(value) for value in children.read_text().split())
                except (FileNotFoundError, ProcessLookupError):
                    pass
        except (FileNotFoundError, ProcessLookupError):
            pass
    return total


def _source_revision():
    import xscript

    source = Path(xscript.__file__).resolve().parent
    digest = hashlib.sha256()
    for path in sorted(source.rglob('*.py')):
        digest.update(str(path.relative_to(source)).encode())
        digest.update(b'\0')
        digest.update(path.read_bytes())
    script_digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    checkout = Path(__file__).resolve().parents[2]
    revision, dirty = None, None
    try:
        revision = subprocess.check_output(
            ['git', '-C', str(checkout), 'rev-parse', 'HEAD'], text=True, timeout=5,
            stderr=subprocess.DEVNULL,
        ).strip()
        dirty = bool(subprocess.check_output(
            ['git', '-C', str(checkout), 'status', '--porcelain'], text=True, timeout=5,
            stderr=subprocess.DEVNULL,
        ).strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return {'git_commit': revision, 'working_tree_dirty': dirty,
            'package_sha256': digest.hexdigest(), 'script_sha256': script_digest}


class _MemorySampler:
    def __init__(self, measure=_rss):
        self.measure = measure
        self.peak = measure()
        self.stop_event = Event()
        self.lock = Lock()
        self.thread = Thread(target=self._sample, daemon=True)
        self.thread.start()

    def current_peak(self):
        current = self.measure()
        with self.lock:
            self.peak = max(self.peak, current)
            return self.peak

    def _sample(self):
        while not self.stop_event.wait(0.02):
            self.current_peak()

    def stop(self):
        self.stop_event.set()
        self.thread.join()


def run_case(job, case):
    started = perf_counter()
    import numpy as np
    from xscript.runtime.simulations import RecordingPolicy, save_run

    family, recording, transfer = case['family'], case['recording'], case['transfer']
    directory = Path(case['directory'])
    disk = directory / 'history' if recording == 'disk' else None
    policy = RecordingPolicy() if recording == 'none' else None
    if family == 'classical':
        from xscript.runtime.simulations import VerletConfig, VerletModel, verlet_run_sim

        rng = np.random.default_rng(7)
        positions = rng.normal(0, 1e-6, (case['particles'], 3))
        model = VerletModel(
            position_fn=lambda i: positions[i], velocity_fn=lambda i: np.zeros(3),
            accelerations=[lambda state, t: -(2*np.pi*1e3)**2 * state.positions],
        )
        config = VerletConfig(num_steps=case['steps'], num_points=case['particles'],
                              dt=1e-6, save_every=10)
        run = lambda: verlet_run_sim(
            config, model, record=() if recording == 'none' else 'position',
            recording=policy, recording_directory=disk,
            checkpoint_interval=case['checkpoint_interval'],
            on_progress=job.report_progress, should_cancel=job.cancel_requested,
        )
    else:
        import qutip as qt
        from xscript.runtime.simulations import QutipConfig, QutipModel, qutip_quantity, qutip_run_sim

        # A native QuTiP oscillator is a backend scaling probe, not a new library model.
        a = qt.destroy(case['dimension'])
        number = a.dag()*a
        model = QutipModel(hamiltonian=number + 0.2*(a+a.dag()), c_ops=[0.2**0.5*a],
                           observables={'occupation': number})
        initial = qt.coherent(case['dimension'], 1.5)
        quantities = [] if recording in ('none', 'observables') else [
            qutip_quantity('density', lambda state, t:
                (state.physical_state.proj() if state.physical_state.isket else state.physical_state).full())
        ]
        config = QutipConfig(num_steps=case['steps'], dt_s=10/case['steps'], save_every=10,
                             solver_options={'atol': 1e-9, 'rtol': 1e-7})
        run = lambda: qutip_run_sim(
            config, model, initial_state=initial,
            record=() if recording == 'none' else ('occupation',), quantities=quantities,
            recording=policy, recording_directory=disk, capture_initial_state=False,
            checkpoint_interval=case['checkpoint_interval'],
            on_progress=job.report_progress, should_cancel=job.cancel_requested,
        )
    setup_done = perf_counter()
    baseline_peak = _rss()
    memory = _MemorySampler()
    result = run()
    completed = perf_counter()
    run_peak = memory.current_peak()
    histories = {'steps': result.step_history, 'time': result.hist_time, **result.quantity_history}
    payload_bytes = sum(array.nbytes for array in histories.values())
    archive_path, archive_bytes, archive_s = None, 0, 0.0
    if transfer == 'archive':
        export_started = perf_counter()
        archive_path = str(save_run(result, directory / 'run.npz'))
        archive_s = perf_counter() - export_started
        archive_bytes = Path(archive_path).stat().st_size
    metrics = {
        'worker_started_at': started, 'setup_s': setup_done-started,
        'simulation_s': completed-setup_done, 'worker_baseline_rss_bytes': baseline_peak,
        'worker_run_peak_rss_bytes': run_peak, 'worker_export_peak_rss_bytes': memory.current_peak(),
        'worker_lifetime_peak_rss_bytes': _peak_rss(),
        'history_bytes': payload_bytes, 'frames': len(result.hist_time),
        'archive_s': archive_s, 'archive_bytes': archive_bytes,
    }
    memory.stop()
    metrics['return_ready_at'] = perf_counter()
    return {'metrics': metrics, 'histories': histories if transfer == 'arrays' else None,
            'archive_path': archive_path}


def _inspect_result(output, directory):
    """Exercise archive loading and a decimated headless plot in the parent."""
    start = perf_counter()
    histories = output['histories']
    if output['archive_path']:
        from xscript.runtime.simulations import load_run
        archive = load_run(output['archive_path'], mmap_directory=directory / 'loaded')
        histories = {'steps': archive.step_history, 'time': archive.hist_time,
                     **archive.quantity_history}
    loaded = perf_counter()
    if histories:
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        figure = Figure(figsize=(6, 3))
        canvas = FigureCanvasAgg(figure)
        axes = figure.add_subplot()
        for name, array in histories.items():
            if name in ('steps', 'time'):
                continue
            stride = max(1, (len(array)+1999)//2000)
            # A view of one scalar channel; never flatten/copy the full history.
            trace = array[(slice(None, None, stride),) + (0,)*(array.ndim-1)]
            axes.plot(histories['time'][::stride], trace.real, label=name)
            break
        canvas.draw()
        figure.clear()
    return {'parent_load_s': loaded-start, 'parent_plot_s': perf_counter()-loaded}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--directory', type=Path, help='Parent directory for temporary histories')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--particles', type=int, default=5000)
    parser.add_argument('--classical-steps', type=int, default=2000)
    parser.add_argument('--dimension', type=int, default=128)
    parser.add_argument('--quantum-steps', type=int, default=1000)
    parser.add_argument('--concurrency', type=int, default=1,
                        help='Simultaneous independent jobs in each sample batch')
    parser.add_argument('--checkpoint-interval', type=int, default=1,
                        help='Saved frames between disk commits')
    parser.add_argument('--inspect-results', action='store_true',
                        help='Load archives through memory maps and render a decimated parent plot')
    parser.add_argument('--overwrite', action='store_true', help='Replace the specified report')
    args = parser.parse_args()
    if sys.platform != 'linux':
        parser.error('This report uses Linux ru_maxrss units; run it on Linux')
    if any(value < 1 for value in (
        args.repeats, args.particles, args.classical_steps, args.dimension, args.quantum_steps,
        args.concurrency, args.checkpoint_interval,
    )):
        parser.error('Sizes and repeats must be positive')
    if args.dimension < 4:
        parser.error('Use dimension >= 4 for the oscillator probe')
    if args.output.exists() and not args.overwrite:
        parser.error('Output already exists; choose a fresh report filename')
    cases = []
    for family in ('classical', 'quantum'):
        for recording, transfer in [('none', 'summary'), ('ram', 'summary'), ('disk', 'summary'),
                                    ('ram', 'arrays'), ('ram', 'archive')]:
            cases.append({'family': family, 'recording': recording, 'transfer': transfer})
    cases.append({'family': 'quantum', 'recording': 'observables', 'transfer': 'summary'})
    schedule = [dict(case, repeat=repeat) for repeat in range(args.repeats) for case in cases]
    random.Random(7).shuffle(schedule)
    cpu_info = Path('/proc/cpuinfo').read_text()
    cpu = next(line.split(':', 1)[1].strip() for line in cpu_info.splitlines()
               if line.startswith('model name'))
    report = {
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'source': _source_revision(),
        'platform': platform.platform(), 'cpu': cpu, 'logical_cpus': os.cpu_count(),
        'memory_total': Path('/proc/meminfo').read_text().splitlines()[0],
        'versions': {name: version(name) for name in ('numpy', 'scipy', 'qutip')},
        'python': platform.python_version(),
        'thread_settings': {name: os.environ.get(name) for name in
                            ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS')},
        'sizes': {'particles': args.particles, 'classical_steps': args.classical_steps,
                  'dimension': args.dimension, 'quantum_steps': args.quantum_steps},
        'storage_parent': str(args.directory or Path(tempfile.gettempdir())),
        'concurrency': args.concurrency, 'checkpoint_interval': args.checkpoint_interval,
        'inspect_results': args.inspect_results,
        'method': 'Fresh process per sample; randomized order; smaps_rollup RSS sampled every 20 ms '
                  'and at phase boundaries, including native allocations and resident mapped pages. '
                  'Short-lived peaks may be missed. Sampling overhead is included. '
                  'Lifetime ru_maxrss is retained separately because it may include pre-exec launch peaks. '
                  'Transport interval includes serialization, IPC, deserialization, child exit and scheduling; '
                  'ordered collection at concurrency > 1 may add waiting behind an earlier result. '
                  'Parent and summed process-tree RSS are sampled through transport and optional inspection; '
                  'shared pages can be counted more than once in tree RSS. Not a pure bandwidth test.',
        'samples': [],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for index, case in enumerate(schedule):
        with tempfile.TemporaryDirectory(prefix='xscript-profile-', dir=args.directory) as directory:
            request = dict(case, particles=args.particles, checkpoint_interval=args.checkpoint_interval,
                           dimension=args.dimension, steps=args.classical_steps if
                           case['family'] == 'classical' else args.quantum_steps)
            baseline = _rss()
            parent_memory, tree_memory = _MemorySampler(), _MemorySampler(_tree_rss)
            try:
                start = perf_counter()
                batch_metrics = []
                with ProcessWorker(max_workers=args.concurrency) as worker:
                    pool_created = perf_counter()
                    jobs = [worker.submit(run_case, dict(request,
                            directory=str(Path(directory) / str(job_index))), with_context=True)
                            for job_index in range(args.concurrency)]
                    for job_index, job in enumerate(jobs):
                        output = job.result()
                        received = perf_counter()
                        metrics = output['metrics']
                        metrics.update(
                            pool_startup_s=pool_created-start,
                            dispatch_s=metrics.pop('worker_started_at')-pool_created,
                            return_transport_s=received-metrics.pop('return_ready_at'),
                            roundtrip_s=received-start, job_index=job_index,
                        )
                        if args.inspect_results:
                            metrics.update(_inspect_result(output, Path(directory) / str(job_index)))
                        batch_metrics.append(metrics)
                    batch_done = perf_counter()
                    # ProcessJob futures retain results until handles are released.
                    del output, job, jobs
                shutdown_s = perf_counter()-batch_done
                for metrics in batch_metrics:
                    metrics.update(
                        shutdown_s=shutdown_s, batch_wall_s=batch_done-start,
                        parent_baseline_rss_bytes=baseline,
                        parent_peak_rss_bytes=parent_memory.current_peak(),
                        process_tree_peak_rss_bytes=tree_memory.current_peak(),
                    )
                    report['samples'].append({**case, **metrics})
            finally:
                parent_memory.stop()
                tree_memory.stop()
        args.output.write_text(json.dumps(report, indent=2)+'\n')
        print(f"{index+1}/{len(schedule)} {case['family']} {case['recording']}/{case['transfer']} "
              f"run={metrics['simulation_s']:.3f}s RSS={metrics['worker_run_peak_rss_bytes']/2**20:.1f}MiB "
              f"return={metrics['return_transport_s']:.3f}s", flush=True)


if __name__ == '__main__':
    main()
