# Simulation profiling baseline — 2026-12-07

The [raw report](profiling-2026-12-07.json) contains 33 successful measurements:
three repetitions of eleven cases, in a fixed randomized order, with a fresh
`ProcessWorker` for every sample. The purpose is to establish recording and
transport costs before selecting further optimizations. No solver or recorder
optimization was made as part of this measurement.

## Workloads and method

- **Classical:** 5,000 independent particles in three dimensions, 2,000
  velocity-Verlet steps at 1 µs, a 1 kHz harmonic force, and deterministic seeded
  initial positions. Recording every tenth step produces 201 position frames,
  totaling 23.01 MiB including time and step arrays.
- **Quantum:** native QuTiP oscillator with Hilbert dimension 128, Hamiltonian
  `n + 0.2*(a + a.dag())`, collapse operator `sqrt(0.2)*a`, coherent initial
  amplitude 1.5, 1,000 observation intervals over ten solver time units.
  Recording every tenth checkpoint produces 101 density matrices of shape
  128×128, plus occupation and times, totaling 25.25 MiB. This probes the backend
  without adding a multilevel physical model to the library.
- **Environment:** Intel i5-1145G7, eight logical CPUs, about 14.82 GiB RAM;
  Linux x86_64; Python 3.11.15, NumPy 2.4.6, SciPy 1.17.1, QuTiP 5.3.1.
  OpenBLAS, OpenMP, and MKL thread counts were set to one. Disk histories used
  the workspace filesystem, not `/tmp`. Temporary histories and archives were
  removed after each sample; the raw measurements remain.

`simulation_s` includes integration, recording, progress/cancellation polling,
and the RSS sampler. Imports/model setup, archive export, process startup,
dispatch, return transport, and shutdown are recorded separately. The no-history
case still integrates all checkpoints and retains endpoint times and final state.

Memory is **observed worker RSS**, sampled from Linux `smaps_rollup` every 20 ms
and at run/export boundaries. It includes native allocations and resident mapped
pages; brief transient peaks may be missed. Sampling overhead is included in run
time. Baseline RSS is measured after imports and model construction. Sampling
stops before result serialization, so these numbers do not measure parent-process
copies, IPC serialization peaks, total process-tree memory, or OS-wide cache usage.
The raw lifetime `ru_maxrss` counter is retained separately and is not used for
the comparisons below because it can include a launcher's pre-exec high-water mark.

## Recording costs

Values are medians of three repetitions, with the full run-time range in brackets.
RSS is the median observed peak for the integration/recording phase.

| Workload and recording | Run seconds [range] | Worker RSS MiB | History MiB |
| --- | --- | --- | --- |
| Classical, no history | 2.480 [2.405–2.609] | 55.36 | <0.001 |
| Classical, RAM positions | 2.329 [2.266–2.625] | 78.09 | 23.01 |
| Classical, disk positions | 3.413 [3.244–3.534] | 78.13 | 23.01 |
| Quantum, no history | 2.458 [2.429–3.003] | 149.96 | <0.001 |
| Quantum, occupation only | 2.545 [2.293–2.636] | 150.05 | 0.0023 |
| Quantum, RAM density matrices | 2.375 [2.240–2.523] | 175.04 | 25.25 |
| Quantum, disk density matrices | 3.112 [2.916–3.200] | 175.19 | 25.25 |

After setup, baseline worker RSS was about 52.2 MiB for classical and 143.4 MiB
for quantum jobs. Recording full histories added roughly their payload size to
the observed run peak. These histories fit in RAM: disk-backed pages stayed
resident, so this batch does not demonstrate a lower RSS from memory mapping.

The timing ranges overlap between no history and RAM recording; this sample
does not establish a meaningful RAM recording penalty or speedup. Disk recording
was consistently slower, about 1.08 s for classical and 0.74 s for quantum above
the corresponding RAM medians. These differences describe this filesystem and
workload, not a universal disk throughput limit.

## Worker return and archive costs

Return time is measured from just before returning inside the worker until the
parent receives the result. It includes serialization, IPC, deserialization, and
scheduling. It is not a pure bandwidth measurement. Summary returns contain
metrics only; array returns contain the actual histories. Archive cases save
inside the worker and return the path (without loading it in the parent).

| Workload | Array return median [range], ms | Archive export, s | Archive MiB | Peak through export, MiB |
| --- | --- | --- | --- | --- |
| Classical | 45.9 [42.3–80.4] | 0.831 | 22.11 | 108.84 |
| Quantum | 62.2 [54.9–67.1] | 0.599 | 23.22 | 203.30 |

Summary and path return medians were below 1 ms. Archive export was appreciably
slower than transferring these arrays and raised the worker's observed peak.
Returning a path is useful when the parent does not need the histories, but
compression is not a free performance improvement. Parent archive loading and
plotting were not measured.

Fresh-worker creation plus dispatch took roughly 0.11–0.12 s at the median.
Classical import/model setup took about 0.05 s; quantum setup about 0.60 s.
Shutdown added roughly 0.04–0.10 s for classical cases and 0.16–0.21 s for quantum
cases. This historical batch did not measure concurrent scaling. The current
worker uses a fresh process for every job; retaining a ProcessWorker instance
does not reuse child processes. Batch short scan points to amortize startup.

## Decisions and next measurements

1. Keep the existing selective-recording API. For population/occupation plots,
   request observables instead of complete quantum states. The measured memory
   saving is clear without changing a numerical algorithm.
2. Investigate disk recording/flush cadence if large experimental runs require
   it. Measure on the target storage with histories exceeding available RAM and
   preserve valid partial results before choosing any buffering changes.
3. Keep array return for small displayed traces. Before introducing shared memory
   or a persistent GUI pool, measure larger payloads, parent/process-tree memory,
   and short repeated jobs where transfer/startup may dominate.
4. Extend the size ladder for particles, Hilbert dimension, saved-frame count,
   and concurrent workers once real workflow sizes are known. Three repeats at
   one size establish a baseline, not a scaling law or performance guarantee.

## Reproduce

From the repository root, in an environment with the QuTiP extra:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
PYTHONPATH=src python tools/benchmarks/profile_simulations.py \
  --output results/profile.json --directory . --repeats 3
```

The Linux-only tool accepts `--particles`, `--classical-steps`, `--dimension`, and
`--quantum-steps`. Choose a fresh output filename, or use `--overwrite` explicitly.
All samples are saved after each completed case. The full benchmark lives under
`tools/benchmarks`; `examples/execution/profile_simulations.py` is a short timing
introduction. Measurement artifacts and their interpretation live under `docs`.

The current harness constructs `VerletInitialState` during setup; the timed run
creates mutable runtime state from it. Earlier reports used model initializer
callbacks evaluated inside the timed run. Keep that timing-boundary change in
mind when comparing new results with the historical reports below.


## Stabilization measurements

The [updated standard-size report](profiling-stabilization-2026-12-07.json)
contains another 33 successful measurements after the classical integrator
optimization. The workloads, dependency versions, machine, and native thread
limits match the historical batch above. All particles remain active in this
workload: the integrator now avoids Boolean gathers and redundant acceleration
buffers in that case. Masked execution remains available for escaped particles.
Force callbacks receive read-only state; actions explicitly perform mutations.
Convergence, energy, escaped-particle, and action tests protect those semantics.

| Workload and recording | Current median run, s | Historical median run, s |
| --- | --- | --- |
| Classical, no history | 0.192 | 2.480 |
| Classical, RAM positions | 0.208 | 2.329 |
| Classical, disk positions | 1.078 | 3.413 |
| Quantum, no history | 2.729 | 2.458 |
| Quantum, occupation only | 2.709 | 2.545 |
| Quantum, RAM density matrices | 2.751 | 2.375 |
| Quantum, disk density matrices | 3.406 | 3.112 |

The classical RAM-history median is about eleven times faster than the earlier
measurement. This comparison is observational: the updated harness also samples
parent and process-tree RSS, and includes parent result inspection. It is not a
controlled attribution of every timing difference to one code change. The
quantum solver was not optimized; its measured times increased in this batch.
These numbers do not establish a general quantum regression or improvement.

Disk checkpoints still commit every recorded frame in this comparison. The new
public `checkpoint_interval` option can reduce commit frequency while normal
completion and cooperative cancellation flush the final frame. Its value is
stored in run metadata. A forced process termination can lose uncommitted frames.
Measure the desired cadence on the target filesystem before selecting it.

Archive inspection now uses `load_run(..., mmap_directory=...)`: selected NPY
members stream from the compressed archive into a fresh directory, then open as
read-only memory maps. This bounds decompression buffering; it does not eliminate
disk extraction or the OS page cache. At the standard size, median archive export
was 0.814 s classical and 0.643 s quantum; parent extraction/loading took 0.116 s
and 0.101 s respectively. Rendering a decimated scalar trace took about 0.03 s.
Archive compression remains substantially more expensive than returning small
arrays. Select quantities explicitly when the parent only needs some channels.

### Larger concurrent run

The [concurrent report](profiling-concurrent-2026-12-07.json) contains 22 successful
jobs: one batch of two simultaneous jobs for each of the eleven cases. Classical
jobs use 20,000 particles and 2,000 steps; quantum jobs use dimension 192 and
1,000 intervals. Disk commits occur every ten saved frames. Each job still runs
in its own fresh process.

| Case | Median integration per job, s | Batch wall time, s | History per job, MiB |
| --- | --- | --- | --- |
| Classical, RAM positions / summary | 2.000 | 2.198 | 92.01 |
| Classical, disk positions / summary | 1.829 | 1.996 | 92.01 |
| Quantum, occupation / summary | 19.087 | 20.319 | 0.0023 |
| Quantum, RAM density matrices / summary | 17.411 | 18.512 | 56.81 |
| Quantum, disk density matrices / summary | 18.152 | 19.193 | 56.81 |

Batch wall time includes setup and result collection. Two jobs in one batch are
not independent repetitions, and there is no same-size sequential control here;
this demonstrates concurrent execution, not a parallel speedup or a scaling law.
The largest observed process-tree RSS across the run was about 904 MiB; parent
RSS reached about 481 MiB. The parent stays alive across cases, so those values
include retained allocator capacity, plotting state, and earlier imports. Tree
RSS sums resident pages across processes and can double-count shared pages. Use
the per-case parent baseline in the report rather than treating absolute peaks
as isolated allocation costs. Histories still fit comfortably in available RAM;
behavior under memory pressure remains an experimental validation task.

Both new reports include the Git revision, dirty-tree flag, package source hash,
and profiling-script hash. The dirty-tree hashes identify the measured code more
precisely than the commit alone. RSS is sampled every 20 ms, so short peaks may
be missed. Return timing now explicitly includes child exit and scheduling;
ordered collection of concurrent results can also include waiting behind another
job. It must not be interpreted as IPC bandwidth or compared directly with the
historical sub-millisecond summary-return figures.

Reproduce the two new runs with fresh output paths:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 MPLBACKEND=Agg \
PYTHONPATH=src python tools/benchmarks/profile_simulations.py \
  --output results/stabilization.json --directory . --repeats 3 --inspect-results

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 MPLBACKEND=Agg \
PYTHONPATH=src python tools/benchmarks/profile_simulations.py \
  --output results/concurrent.json --directory . --repeats 1 \
  --particles 20000 --dimension 192 --concurrency 2 \
  --checkpoint-interval 10 --inspect-results
```

For short classical scans, startup is now a substantial fraction of total time;
batch scan points inside a job before considering a persistent worker pool.
Keep observable-only quantum recording as the default for plots. The next
capacity measurement should use a real experimental workload with histories
larger than available RAM, on its intended storage, with the required durability
cadence and cancellation behavior.
