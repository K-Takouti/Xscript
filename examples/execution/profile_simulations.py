"""Compare a simulation's calculation time with background execution time.

Run: python examples/execution/profile_simulations.py
Edit the settings below. Results stay in memory; no report or history is saved
on disk. For detailed memory/storage benchmarks, see
tools/benchmarks/profile_simulations.py.
"""

from statistics import median
from time import perf_counter

import numpy as np

from xscript.physics.atoms import RB85
from xscript.runtime.execution import ProcessWorker
from xscript.physics.experiments import run_harmonic_experiment
from xscript.physics.models import HarmonicTrap
from xscript.runtime.simulations import VerletConfig, VerletInitialState


# 1. Choose a small workload and repeat it to reduce timing noise.
NUM_STEPS = 5000
NUM_PARTICLES = 100
REPEATS = 3


def run_trap(num_steps, num_particles):
    """Return the simulation result and the time spent in the scientific recipe."""
    # Each call prepares the same particles, so the workloads are comparable.
    trap = HarmonicTrap(mass_kg=RB85.mass_kg, omega_rad_s=2 * np.pi * 1e3)
    config = VerletConfig(
        num_steps=num_steps, dt=1e-6, save_every=10,
    )
    initial_state = VerletInitialState.gaussian(
        num_points=num_particles, position_std=0.5e-6, velocity_std=0.0, seed=7,
    )

    started = perf_counter()
    result = run_harmonic_experiment(
        trap, config, initial_state=initial_state,
    )
    simulation_seconds = perf_counter() - started
    return result, simulation_seconds


def main():
    # 2. Measure ordinary execution in this process.
    direct_times = []
    for _ in range(REPEATS):
        result, simulation_seconds = run_trap(NUM_STEPS, NUM_PARTICLES)
        direct_times.append(simulation_seconds)

    # 3. Measure the same calculation in background processes.
    # The outer timer includes startup, preparation, result transfer and shutdown.
    # The inner timer measures the recipe: adaptation, runtime initialization,
    # integration and RAM recording. The preparation above is sampled separately.
    background_simulation_times = []
    background_total_times = []
    for _ in range(REPEATS):
        started = perf_counter()
        with ProcessWorker() as worker:
            job = worker.submit(run_trap, NUM_STEPS, NUM_PARTICLES)
            result, simulation_seconds = job.result()
        background_total_times.append(perf_counter() - started)
        background_simulation_times.append(simulation_seconds)

    # 4. Compare the median times. These are illustrative timings, not a claim
    # that another process makes one simulation faster. Machine load affects them.
    print(f"Workload: {NUM_PARTICLES} particles, {NUM_STEPS} steps")
    print(f"Median of {REPEATS} runs:")
    print(f"  Direct simulation:     {median(direct_times):.3f} s")
    print(f"  Background simulation: {median(background_simulation_times):.3f} s")
    print(f"  Background total:      {median(background_total_times):.3f} s")
    print(f"Recorded checkpoints per run: {len(result.hist_time)} (in memory)")


# Spawned processes import this file; only the parent should start the example.
if __name__ == "__main__":
    main()
