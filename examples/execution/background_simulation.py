"""Run a classical simulation in a process, with progress and optional cancellation.

python examples/execution/background_simulation.py --cancel-at-step 1000
python examples/execution/background_simulation.py --output trap_run.npz
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import CancelledError
from typing import TYPE_CHECKING

from xscript.execution import JobContext, ProcessWorker

if TYPE_CHECKING:
    from xscript.simulations import VerletResult


def run_trap(job: JobContext, *, num_steps: int, seed: int) -> VerletResult:
    # Construct models and callbacks in the worker. Only numbers crossed into it.
    import numpy as np

    from xscript.atoms import RB85
    from xscript.physics.models import HarmonicTrap, harmonic_trap_verlet
    from xscript.simulations import RunParameter, RunProvenance, VerletConfig, verlet_run_sim

    trap = HarmonicTrap(mass_kg=RB85.mass_kg, omega_rad_s=2 * np.pi * 1e3)
    rng = np.random.default_rng(seed)
    initial_positions_m = rng.normal(0.0, 0.5e-6, size=8)

    def initial_position(index: int) -> float:
        return float(initial_positions_m[index])

    def initial_velocity(index: int) -> float:
        return 0.0

    return verlet_run_sim(
        VerletConfig(num_steps=num_steps, num_points=8, dt=1e-6, save_every=100),
        trap.adapt(harmonic_trap_verlet),
        position_fn=initial_position,
        velocity_fn=initial_velocity,
        on_progress=job.report_progress,
        should_cancel=job.cancel_requested,
        provenance=RunProvenance(
            model="HarmonicTrap",
            recipe="examples/execution/background_simulation.py:run_trap",
            seed=seed,
            parameters={
                "mass_kg": RunParameter(trap.mass_kg, "kg", "RB85 species data"),
                "omega_rad_s": RunParameter(trap.omega_rad_s, "rad/s"),
                "center_m": RunParameter(trap.center_m, "m"),
                "initial_position_std_m": RunParameter(0.5e-6, "m"),
            },
            notes="Independent 1D particles; random preparation, deterministic dynamics.",
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cancel-at-step", type=int,
        help="Request cancellation after reported progress reaches this step; may overshoot",
    )
    parser.add_argument("--output", help="Optional NPZ output; existing files are preserved")
    args = parser.parse_args()

    with ProcessWorker() as worker:
        job = worker.submit(run_trap, num_steps=10000, seed=7, with_context=True)
        previous = None
        cancellation_requested = False
        try:
            while not job.done():
                progress = job.latest_progress()
                if progress is not None and progress != previous:
                    print(f"Progress: {progress.steps_completed}/{progress.total_steps}")
                    previous = progress
                    if (args.cancel_at_step is not None and not cancellation_requested
                            and progress.steps_completed >= args.cancel_at_step):
                        cancellation_requested = job.cancel()
                # A GUI would poll from its event loop instead of sleeping.
                time.sleep(0.05)
        except KeyboardInterrupt:
            job.cancel()

        try:
            result = job.result()
        except CancelledError:
            print("Cancelled before a partial simulation result was available.")
            return
        print(f"Run {result.finish_reason}: {result.steps_completed} steps")

    if args.output:
        from xscript.simulations import load_run, save_run

        path = save_run(result, args.output)
        archive = load_run(path)
        print(f"Saved {len(archive.hist_time)} checkpoints to {path}")


if __name__ == "__main__":
    main()
