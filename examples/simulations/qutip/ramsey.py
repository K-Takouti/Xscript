"""Two pi/2 pulses separated by free evolution, with an optional Ramsey phase scan.

python examples/simulations/qutip/ramsey.py --scan --output ramsey_run.npz

The shared recipe uses physical pulse amplitudes, durations and phases directly.
Delta = omega_atom - omega_laser.
"""

import argparse
from dataclasses import replace

import numpy as np

from xscript.physics.experiments import run_pulse_experiment
from xscript.physics.models import TwoLevelSystem
from xscript.physics.pulses import PulseSequence
from xscript.simulations import save_run


def run_sequence(drive: PulseSequence, detuning_rad_s: float):
    return run_pulse_experiment(
        TwoLevelSystem(rabi_rad_s=drive, detuning_rad_s=detuning_rad_s),
        num_steps=1000, save_every=2,
    )


def main() -> None:
    from xscript.tools import plot_line, plot_show

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", action="store_true", help="Scan the second pulse's phase")
    parser.add_argument("--output", help="Save the single-sequence trace as an NPZ archive")
    args = parser.parse_args()

    drive = PulseSequence.ramsey(omega_rad_s=2 * np.pi * 1e6, dark_time_s=2e-6)
    detuning_rad_s = 2 * np.pi * 0.2e6
    result = run_sequence(drive, detuning_rad_s)
    print(f"Run {result.finish_reason}; final Pe={result.quantity_history['population_e'][-1]:.6g}")
    if args.output:
        print("Saved trace:", save_run(result, args.output))

    ax = plot_line(result.hist_time * 1e6, result.quantity_history["population_g"],
                   label="Ground", x_label="Time (µs)", y_label="Population",
                   title="Ramsey sequence")
    plot_line(result.hist_time * 1e6, result.quantity_history["population_e"],
              label="Excited", ax=ax)

    if args.scan:
        phases = np.linspace(0, 2 * np.pi, 41)
        populations = []
        for phase in phases:
            shifted = PulseSequence((drive.pulses[0], replace(drive.pulses[1], phase_rad=float(phase))))
            scanned = run_sequence(shifted, detuning_rad_s)
            populations.append(scanned.quantity_history["population_e"][-1])
        plot_line(phases, populations, x_label="Second pulse phase (rad)",
                  y_label="Final excited population", title="Ramsey interference")
    plot_show()


if __name__ == "__main__":
    main()
