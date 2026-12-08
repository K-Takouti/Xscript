"""Frontend-independent run recipes for the bundled physical models.

Models supply equations. Configurations, preparation, recording and stopping
are explicit run choices. These functions return scientific results; workers
and GUIs supply callbacks or transform results without owning the calculation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional, Union

if TYPE_CHECKING:
    from qutip import Qobj

    from xscript.physics.models import HarmonicTrap, TwoLevelSystem
    from xscript.runtime.simulations import (
        QutipConfig, QutipInitialState, QutipResult, VerletConfig, VerletInitialState, VerletResult,
    )
    from xscript.runtime.simulations.implementations.verlet import VerletInitialFunction


def run_two_level_experiment(
    system: TwoLevelSystem,
    config: QutipConfig,
    *,
    initial_state: Union[QutipInitialState, Qobj, str] = "ground",
    record=("population_g", "population_e"),
    provenance=None,
    **run_options,
) -> QutipResult:
    """Adapt a model and run it with named or native state preparation.

    run_options are the keyword options of qutip_run_sim: quantities, stopping,
    solver override, progress/cancellation, and recording/storage settings.
    """
    from xscript.physics.models import two_level_qutip
    from xscript.runtime.simulations import QutipInitialState, RunProvenance, qutip_run_sim

    model = system.adapt(two_level_qutip)
    if isinstance(initial_state, str):
        initial_state = QutipInitialState(state=initial_state)
    if provenance is None:
        provenance = RunProvenance(
            model="TwoLevelSystem",
            recipe="xscript.physics.experiments.runs:run_two_level_experiment",
            details={"model_inputs": system,
                     "detuning_convention": system.detuning_convention.value},
        )
    return qutip_run_sim(
        config, model, initial_state=initial_state, record=record,
        provenance=provenance, **run_options,
    )


def run_harmonic_experiment(
    trap: HarmonicTrap,
    config: VerletConfig,
    *,
    initial_state: Optional[VerletInitialState] = None,
    position_fn: Optional[VerletInitialFunction] = None,
    velocity_fn: Optional[VerletInitialFunction] = None,
    provenance=None,
    **run_options,
) -> VerletResult:
    """Run independent classical particles with explicit initial preparation.

    Supply a VerletInitialState; legacy position_fn/velocity_fn are also accepted.
    run_options are the keyword options of verlet_run_sim: recorded quantities,
    actions, stopping, progress/cancellation, and recording/storage settings.
    Preparation is kept out of the physical model and its adapter.
    """
    from xscript.physics.models import harmonic_trap_verlet
    from xscript.runtime.simulations import RunProvenance, verlet_run_sim

    if provenance is None:
        provenance = RunProvenance(
            model="HarmonicTrap",
            recipe="xscript.physics.experiments.runs:run_harmonic_experiment",
            details={"model_inputs": trap},
        )
    return verlet_run_sim(
        config, trap.adapt(harmonic_trap_verlet),
        initial_state=initial_state,
        position_fn=position_fn, velocity_fn=velocity_fn,
        provenance=provenance, **run_options,
    )


__all__ = ["run_two_level_experiment", "run_harmonic_experiment"]
