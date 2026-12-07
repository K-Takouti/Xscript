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
cases. Pool reuse may matter for short repeated jobs, but this batch did not
measure a reused pool or concurrent scaling.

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
PYTHONPATH=src python examples/execution/profile_simulations.py \
  --output results/profile.json --directory . --repeats 3
```

The Linux-only tool accepts `--particles`, `--classical-steps`, `--dimension`, and
`--quantum-steps`. Choose a fresh output filename, or use `--overwrite` explicitly.
All samples are saved after each completed case. The script remains under
`examples/execution` because it measures existing APIs; measurement artifacts and
their interpretation live together under `docs`.


# conclusion 

| Priority | Action | Reason |
|---|---|---|
| High | Record only necessary observables | Major memory savings |
| High | Investigate disk recording frequency | Largest measured recording overhead |
| Medium | Test larger simulations | Current histories fit in RAM |
| Low | Optimize IPC | Transfers take only 46–62 ms |
| Low | Optimize process startup | ~120 ms compared with ~2.5 s simulation |