"""Coordinate QuTiP evolution with Xscript checkpoints, quantities and conditions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional, Union

import numpy as np

from xscript.runtime.backends.qutip import QutipModel, QutipSolver, QutipSolverName
from xscript.runtime.simulations.core import (
    RecordingPolicy,
    SimulationConfig,
    SimulationContext,
    SimulationResult,
    SimulationProgress,
    SimulationQuantity,
    SimulationRunner,
    SimulationState,
    _validate_quantities,
)
from xscript.runtime.simulations.provenance import RunProvenance, make_run_metadata

if TYPE_CHECKING:
    from qutip import MESolver, Qobj, SESolver


@dataclass(frozen=True, init=False)
class QutipConfig(SimulationConfig):
    """Uniform observation/checkpoint times, independent of QuTiP's internal steps.

    Times are in seconds; supply H/hbar in rad/s in the model.
    Conditions run at every checkpoint, even when ``save_every`` skips recording.
    ``solver_options`` accepts native QuTiP options such as atol, rtol, method,
    and max_step. Auto selection uses MESolver for decay channels, density-matrix
    initial states, or a Liouvillian; otherwise it uses SESolver.
    """

    dt_s: float
    start_time_s: float = 0.0
    save_every: int = 1
    solver: QutipSolverName = "auto"
    solver_options: dict[str, object] = field(default_factory=dict)

    # Explicit initialization preserves keyword-only fields on Python 3.9.
    def __init__(
        self,
        num_steps: int,
        *,
        save_every: int = 1,
        dt_s: float,
        start_time_s: float = 0.0,
        solver: QutipSolverName = "auto",
        solver_options: Optional[dict[str, object]] = None,
    ) -> None:
        object.__setattr__(self, "num_steps", num_steps)
        object.__setattr__(self, "save_every", save_every)
        object.__setattr__(self, "dt_s", dt_s)
        object.__setattr__(self, "start_time_s", start_time_s)
        object.__setattr__(self, "solver", solver)
        object.__setattr__(self, "solver_options", {} if solver_options is None else dict(solver_options))
        self.__post_init__()

    def __post_init__(self) -> None:
        super().__post_init__()
        if not np.isfinite(self.dt_s) or self.dt_s <= 0:
            raise ValueError("dt_s must be finite and positive")
        if not np.isfinite(self.start_time_s):
            raise ValueError("start_time_s must be finite")
        if self.solver not in ("auto", "sesolve", "mesolve"):
            raise ValueError("solver must be 'auto', 'sesolve', or 'mesolve'")


def _copy_initial_qobj(state: Qobj) -> Qobj:
    from xscript.runtime.backends.qutip.solver import _validate_qutip_state

    _validate_qutip_state(state)
    return state.copy()


@dataclass(frozen=True, eq=False)
class QutipInitialState:
    """Prepare a named model state or a native QuTiP ket/density matrix.

    Examples: ``QutipInitialState(state="ground")`` or
    ``QutipInitialState(state=qt.basis(2, 0))``. Names are resolved through
    ``model.states`` when the run starts. Native objects are copied on input;
    each run also receives a copy. Nothing is normalized or converted to a
    dense array. Preparation belongs to ``QutipConfig.start_time_s``.
    """

    state: Union[str, Qobj]

    def __post_init__(self) -> None:
        if isinstance(self.state, str):
            if not self.state:
                raise ValueError("state must be a nonempty model state name")
            return
        object.__setattr__(self, "state", _copy_initial_qobj(self.state))

    def resolve(self, model: QutipModel) -> Qobj:
        """Return a fresh native state for this model, preserving sparse storage."""
        if isinstance(self.state, str):
            try:
                state = model.states[self.state]
            except KeyError as error:
                available = ", ".join(model.states) or "(none)"
                raise ValueError(
                    f"Unknown initial state {self.state!r}. Available states: {available}"
                ) from error
            return _copy_initial_qobj(state)
        return self.state.copy()


def _resolve_initial_state(initial_state, model: QutipModel) -> Qobj:
    """Resolve every public input form into one fresh native run state."""
    if isinstance(initial_state, str):
        initial_state = QutipInitialState(initial_state)
    if isinstance(initial_state, QutipInitialState):
        return initial_state.resolve(model)
    return _copy_initial_qobj(initial_state)


@dataclass
class QutipRunState(SimulationState):
    """Runtime container; ``physical_state`` is the native ket or density matrix."""

    physical_state: Qobj
    time_s: float


QutipQuantityFunction = Callable[[QutipRunState, float], object]
QutipConditionFunction = Callable[[QutipRunState, float], bool]


class QutipStepper:
    """Map Xscript checkpoint numbers to a backend solver's start/step interface."""

    def __init__(self, solver: QutipSolver):
        self.solver = solver

    def step(self, state: SimulationState, context: SimulationContext) -> None:
        if not isinstance(state, QutipRunState):
            raise TypeError("QutipStepper requires QutipRunState")
        if not isinstance(context.config, QutipConfig):
            raise TypeError("QutipStepper requires QutipConfig")

        if context.step_number == 1:
            self.solver.start(state.physical_state, state.time_s)

        time_s = context.config.start_time_s + context.step_number * context.config.dt_s
        state.physical_state = self.solver.step(time_s)
        state.time_s = time_s


def qutip_quantity(
    name: str,
    function: QutipQuantityFunction,
    *,
    record: bool = True,
) -> SimulationQuantity:
    """Adapt a read-only ``(run_state, time_s)`` callback to SimulationQuantity.

    Return numerical values or arrays. For native QuTiP expectations, evaluate
    ``qutip.expect(operator, run_state.physical_state)`` inside the callback.
    """

    def evaluate(state: SimulationState, context: SimulationContext):
        if not isinstance(state, QutipRunState):
            raise TypeError("QuTiP quantities require QutipRunState")
        return function(state, state.time_s)

    return SimulationQuantity(name=name, function=evaluate, record=record)


def _observable_quantity(model: QutipModel, name: str) -> SimulationQuantity:
    if not isinstance(name, str):
        raise TypeError("record must contain observable names; use quantities for custom callbacks")
    if name not in model.observables:
        available = ", ".join(model.observables) or "(none)"
        raise ValueError(f"Unknown observable {name!r}. Available observables: {available}")

    def expectation(state: QutipRunState, time_s: float) -> object:
        return model.expectation(name, state.physical_state, time_s=time_s)

    return qutip_quantity(name, expectation)


def _runner_stop_condition(condition: QutipConditionFunction) -> Callable:
    def evaluate(state: QutipRunState, context: SimulationContext):
        return condition(state, state.time_s)

    return evaluate


@dataclass
class QutipResult(SimulationResult[QutipRunState]):
    """Recorded quantities and final runtime state; no implicit full-state history."""


def _initial_preparation(state: Qobj, capture: bool) -> dict:
    """Retain sparse preparations without materializing a dense density matrix."""
    preparation = {"dims": state.dims, "type": state.type, "captured": capture}
    if not capture:
        return preparation
    from scipy.sparse import issparse

    # QuTiP's native data layer exposes SciPy storage for CSR and DIA objects.
    as_scipy = getattr(state.data, "as_scipy", None)
    data = as_scipy() if as_scipy is not None else None
    if data is not None and issparse(data):
        csr = data.tocsr()
        preparation["state"] = {
            "format": "csr", "shape": list(csr.shape),
            "data": csr.data, "indices": csr.indices, "indptr": csr.indptr,
        }
    else:
        preparation["state"] = state.full()
    return preparation


def qutip_run_sim(
    config: QutipConfig,
    model: QutipModel,
    *,
    initial_state: Union[QutipInitialState, Qobj, str],
    record: Union[str, Sequence[str]] = (),
    quantities: Sequence[SimulationQuantity] = (),
    stop_conditions: Sequence[QutipConditionFunction] = (),
    solver: Optional[Union[SESolver, MESolver]] = None,
    on_progress: Optional[Callable[[SimulationProgress], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    progress_interval_s: float = 0.1,
    provenance: Optional[RunProvenance] = None,
    recording_directory: Optional[Union[str, Path]] = None,
    checkpoint_interval: int = 1,
    recording: Optional[RecordingPolicy] = None,
    capture_initial_state: bool = True,
) -> QutipResult:
    """Evolve with QuTiP; record and stop through the existing SimulationRunner.

    Supply ``initial_state=QutipInitialState(state="ground")`` (a model state
    name) or wrap a native ket/density matrix. A state name or native Qobj can also
    be supplied directly. This family resolves and copies preparation for all callers.
    The initial state belongs to ``config.start_time_s``. Stop conditions are
    checked initially and after each observation step, not at QuTiP's internal
    integration steps. The initial and final checkpoints are always recorded.

    Preparation, quantities, and stopping conditions are run choices, separate
    from the translated physical model. Quantity/condition callbacks must only
    observe the run state; state-changing actions are not supported here yet.

    ``record`` selects observable names from ``model.observables`` (one name or
    a sequence). Their expectations are stored under the same names in
    ``quantity_history``. Time-dependent observables use each checkpoint's time.
    ``quantities`` adds custom callbacks; all quantity names must be distinct.
    No observable is recorded unless selected, and the model is not modified.

    By default the backend constructs a fresh solver from the model and config.
    An explicit ``solver`` is used unchanged: its Hamiltonian, collapse operators,
    and options take precedence over those in the model/configuration. The call
    still supplies the initial state, quantities, and stopping conditions. Use a
    separate native solver for each concurrent run.

    Progress and cooperative cancellation use the shared runner. Cancellation
    retains the last complete checkpoint and partial recordings. ``provenance``
    describes physical parameters and their sources; configuration, preparation,
    actual solver settings and installed versions are captured automatically.
    The effective constant evolution generator is captured even for native solver
    overrides. A time-dependent generator is marked as not serialized; its value
    at one instant would not suffice to reproduce the dynamics. Metadata lists
    opaque callbacks and other limitations separately under ``reproducibility``.
    Sparse initial states are captured as CSR components. Set capture_initial_state
    to False to omit state data. recording_directory selects memory-mapped histories
    in a new directory; the default uses RAM. ``recording`` replaces save_every
    with a shared RecordingPolicy. Its condition receives (state, context), and
    its quantity name can refer to a selected observable or custom quantity.
    Known schedules preallocate storage; event/change schedules grow as needed.
    checkpoint_interval sets disk commit cadence in saved frames (default 1).
    """

    if not isinstance(config, QutipConfig):
        raise TypeError("config must be a QutipConfig")
    if not isinstance(model, QutipModel):
        raise TypeError("model must be a QutipModel; adapt physical models before running")
    observable_names = (record,) if isinstance(record, str) else record
    run_quantities = [_observable_quantity(model, name) for name in observable_names]
    run_quantities.extend(quantities)
    _validate_quantities(run_quantities)
    initial_state = _resolve_initial_state(initial_state, model)

    backend_solver = QutipSolver(
        model,
        initial_state,
        solver=config.solver,
        options=config.solver_options,
        native_solver=solver,
    )
    stepper = QutipStepper(backend_solver)
    state = QutipRunState(initial_state, config.start_time_s)
    runner = SimulationRunner(
        config=config,
        stepper=stepper,
        quantities=run_quantities,
        stop_conditions=[_runner_stop_condition(item) for item in stop_conditions],
        recording=recording,
    )
    metadata = make_run_metadata(
        config,
        backend={
            "name": "qutip",
            "solver": backend_solver.native_solver.name,
            "solver_class": type(backend_solver.native_solver),
            "solver_options": dict(backend_solver.native_solver.options),
            "native_override": solver is not None,
            "effective_physics": backend_solver.physics_metadata(),
            "hamiltonian_unit": "rad/s",
            "time_unit": "s",
        },
        preparation=_initial_preparation(initial_state, capture_initial_state),
        provenance=provenance,
        callbacks={"quantities": run_quantities, "stop_conditions": stop_conditions},
        recording=runner.recording_policy,
        storage={"mode": "disk" if recording_directory is not None else "ram",
                 "checkpoint_interval": checkpoint_interval},
    )
    outcome = runner.run(
        state,
        on_progress=on_progress,
        should_cancel=should_cancel,
        progress_interval_s=progress_interval_s,
        recording_directory=recording_directory,
        checkpoint_interval=checkpoint_interval,
    )
    return QutipResult(
        step_history=outcome.step_history,
        hist_time=config.start_time_s + outcome.step_history * config.dt_s,
        quantity_history=outcome.quantity_history,
        final_state=state,
        steps_completed=outcome.steps_completed,
        finish_reason=outcome.finish_reason,
        metadata=metadata,
    )


__all__ = [
    "QutipConfig",
    "QutipInitialState",
    "QutipModel",
    "QutipResult",
    "QutipRunState",
    "QutipStepper",
    "qutip_quantity",
    "qutip_run_sim",
]
