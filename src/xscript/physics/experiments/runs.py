"""Frontend-independent run recipes for the bundled physical models.

Models supply equations. Configurations, preparation, recording and stopping
are explicit run choices. These functions return scientific results; workers
and GUIs supply callbacks or transform results without owning the calculation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional, Union

from xscript.physics.base_model import PhysicalExperiment
from xscript.runtime.simulations.provenance import (
    attach_physical_provenance,
    snapshot_physical_provenance,
)

if TYPE_CHECKING:
    from qutip import Qobj

    from xscript.physics.models import HarmonicTrap, TwoLevelSystem
    from xscript.runtime.simulations import (
        QutipConfig, QutipInitialState, QutipResult, VerletConfig, VerletInitialState, VerletResult,
    )
    from xscript.runtime.simulations.implementations.verlet import VerletInitialFunction


def _resolve_model(source, expected_type):
    """Build a composition once and reject incompatible physics before adaptation."""
    experiment = isinstance(source, PhysicalExperiment)
    model = source.build_model() if experiment else source
    if not isinstance(model, expected_type):
        origin = f"{type(source).__name__}.build_model()" if experiment else "The input"
        raise TypeError(
            f"{origin} must provide {expected_type.__name__}; got {type(model).__name__}"
        )
    return model


def _model_details(source, model, **details):
    """Retain both composition inputs and the effective model in default provenance."""
    details = {"model_inputs": model, **details}
    if isinstance(source, PhysicalExperiment):
        details.update(
            experiment_type=f"{type(source).__module__}.{type(source).__qualname__}",
            experiment_inputs=source,
        )
    return details


def run_two_level_experiment(
    system: Union[TwoLevelSystem, PhysicalExperiment[TwoLevelSystem]],
    config: QutipConfig,
    *,
    initial_state: Union[QutipInitialState, Qobj, str] = "ground",
    record=("population_g", "population_e"),
    provenance=None,
    **run_options,
) -> QutipResult:
    """Run a two-level model or an experiment that builds one.

    An experiment's build_model() is called once per run, before adaptation.
    Automatic physical provenance always retains composition inputs and the
    resulting model. Caller-supplied provenance remains separate annotation.
    run_options are the keyword options of qutip_run_sim: quantities, stopping,
    solver override, progress/cancellation, and recording/storage settings.
    """
    from xscript.physics.models import TwoLevelSystem, two_level_qutip
    from xscript.runtime.simulations import RunProvenance, qutip_run_sim

    source = system
    system = _resolve_model(source, TwoLevelSystem)
    model = system.adapt(two_level_qutip)
    automatic = RunProvenance(
        model="TwoLevelSystem",
        recipe="xscript.physics.experiments.runs:run_two_level_experiment",
        details=_model_details(
            source, system, detuning_convention=system.detuning_convention.value,
        ),
    )
    captured = snapshot_physical_provenance(automatic)
    result = qutip_run_sim(
        config, model, initial_state=initial_state, record=record,
        provenance=automatic if provenance is None else provenance, **run_options,
    )
    return attach_physical_provenance(result, captured)


def run_harmonic_experiment(
    trap: Union[HarmonicTrap, PhysicalExperiment[HarmonicTrap]],
    config: VerletConfig,
    *,
    initial_state: Optional[VerletInitialState] = None,
    position_fn: Optional[VerletInitialFunction] = None,
    velocity_fn: Optional[VerletInitialFunction] = None,
    provenance=None,
    **run_options,
) -> VerletResult:
    """Run a harmonic trap or an experiment that builds one, with explicit preparation.

    An experiment's build_model() is called once per run. Default provenance
    retains its composition inputs and the resulting trap.
    Supply a VerletInitialState; legacy position_fn/velocity_fn are also accepted.
    run_options are the keyword options of verlet_run_sim: recorded quantities,
    actions, stopping, progress/cancellation, and recording/storage settings.
    Preparation is kept out of the physical model and its adapter.
    """
    from xscript.physics.models import HarmonicTrap, harmonic_trap_verlet
    from xscript.runtime.simulations import RunProvenance, verlet_run_sim

    source = trap
    trap = _resolve_model(source, HarmonicTrap)
    automatic = RunProvenance(
        model="HarmonicTrap",
        recipe="xscript.physics.experiments.runs:run_harmonic_experiment",
        details=_model_details(source, trap),
    )
    captured = snapshot_physical_provenance(automatic)
    result = verlet_run_sim(
        config, trap.adapt(harmonic_trap_verlet),
        initial_state=initial_state,
        position_fn=position_fn, velocity_fn=velocity_fn,
        provenance=automatic if provenance is None else provenance, **run_options,
    )
    return attach_physical_provenance(result, captured)


__all__ = ["run_two_level_experiment", "run_harmonic_experiment"]
