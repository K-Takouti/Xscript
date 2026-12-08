"""Run a trap simulation in a background process and watch its progress.

python examples/execution/background_simulation.py

run_trap() defines the calculation. main() submits it, reads progress, and
collects the result. Edit the values below to try different settings.
"""

import time

import numpy as np

from xscript.physics.atoms import RB85
from xscript.runtime.execution import JobContext, ProcessWorker
from xscript.physics.models import HarmonicTrap, harmonic_trap_verlet
from xscript.runtime.simulations import VerletConfig, VerletInitialState, VerletResult, verlet_run_sim


def run_trap(context: JobContext, *, num_steps: int, seed: int) -> VerletResult:
    """This function runs in the child process; the worker supplies context."""
    # 1. Define the trap inside the child process.
    trap = HarmonicTrap(mass_kg=RB85.mass_kg, omega_rad_s=2 * np.pi * 1e3)
    model = trap.adapt(harmonic_trap_verlet)

    # 2. Prepare eight 1D particles: Gaussian positions (std. dev. 0.5 µm), at rest.
    # The seed makes the random preparation repeatable.
    initial_state = VerletInitialState.gaussian(
        num_points=8, position_std=0.5e-6, velocity_std=0.0, seed=seed,
    )
    config = VerletConfig(
        num_steps=num_steps, num_points=initial_state.num_points, dt=1e-6, save_every=100,
    )

    # 3. Run the simulation. The optional callback sends progress to the parent.
    return verlet_run_sim(
        config=config,
        model=model,
        initial_state=initial_state,
        on_progress=context.report_progress,
    )


def main() -> None:
    # 4. Submit the calculation without waiting for it to finish.
    with ProcessWorker() as worker:
        # with_context=True gives run_trap its JobContext as the first argument.
        # job is the parent's handle for observing the background calculation.
        job = worker.submit(run_trap, num_steps=10_000, seed=7, with_context=True)
        print("Simulation submitted; the main process can do other work here.")

        # 5. Poll for updates. A GUI would do this with an event-loop timer.
        previous_progress = None
        while not job.done():
            progress = job.latest_progress()
            if progress is not None and progress != previous_progress:
                print(f"Progress: {progress.steps_completed}/{progress.total_steps}")
                previous_progress = progress
            time.sleep(0.05)

        # 6. Retrieve the result (or raise an exception if the calculation failed).
        result = job.result()
        print(f"Run {result.finish_reason}: {result.steps_completed} steps")
        print(f"Recorded {len(result.hist_time)} checkpoints.")
    # Leaving the with block closes the worker and its process resources.


# The spawned process imports this file; only the parent should call main().
if __name__ == "__main__":
    main()
