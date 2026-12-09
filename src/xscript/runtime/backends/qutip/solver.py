"""Construct and drive native QuTiP solvers; no simulation workflow lives here."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Literal, Optional, Union

if TYPE_CHECKING:
    from qutip import MESolver, Qobj, SESolver

    from .adapters import QutipModel


QutipSolverName = Literal["auto", "sesolve", "mesolve"]


def _require_qutip():
    try:
        import qutip
    except ModuleNotFoundError as error:
        if error.name != "qutip":
            raise
        raise ModuleNotFoundError(
            "QuTiP is optional. Install it with: pip install 'xscript[qutip]'"
        ) from error
    return qutip


def _validate_qutip_state(state: Qobj) -> None:
    """The native initial-state type contract, shared with simulation preparation."""
    qt = _require_qutip()
    if not isinstance(state, qt.Qobj) or not (state.isket or state.isoper):
        raise TypeError("initial_state must be a QuTiP ket or density matrix")


class QutipSolver:
    """A session around a native QuTiP solver, exposing start and step.

    QuTiP performs all numerical integration. Xscript only selects and constructs
    a solver, forwards options, and requests copied states at specified times.
    Recording, stopping rules, and checkpoint schedules are handled elsewhere.

    Auto selection uses MESolver for collapse operators, density matrices, or
    superoperator Hamiltonians. An explicit native solver is authoritative and
    is used unchanged, including its Hamiltonian, collapse operators and options.
    Density-matrix initial states require MESolver, including for native solvers.
    Use a separate session/native solver for each concurrent calculation.
    """

    def __init__(
        self,
        model: QutipModel,
        initial_state: Qobj,
        *,
        solver: QutipSolverName = "auto",
        options: Optional[Mapping[str, object]] = None,
        native_solver: Optional[Union[SESolver, MESolver]] = None,
    ) -> None:
        qt = _require_qutip()
        _validate_qutip_state(initial_state)
        if native_solver is not None:
            if not isinstance(native_solver, (qt.SESolver, qt.MESolver)):
                raise TypeError("native_solver must be a QuTiP SESolver or MESolver")
            self.native_solver = native_solver
            self._validate_initial_state(initial_state)
            return

        if solver not in ("auto", "sesolve", "mesolve"):
            raise ValueError("solver must be 'auto', 'sesolve', or 'mesolve'")
        hamiltonian = qt.QobjEvo(model.hamiltonian)
        if solver == "auto":
            use_master_equation = (
                len(model.c_ops) > 0 or initial_state.isoper or hamiltonian.issuper
            )
            solver = "mesolve" if use_master_equation else "sesolve"

        solver_options = dict(options) if options is not None else {}
        if solver == "mesolve":
            self.native_solver = qt.MESolver(
                hamiltonian, c_ops=list(model.c_ops), options=solver_options
            )
        else:
            if len(model.c_ops) > 0:
                raise ValueError(
                    "sesolve cannot include collapse operators; use 'auto' or 'mesolve'"
                )
            self.native_solver = qt.SESolver(hamiltonian, options=solver_options)

        self._validate_initial_state(initial_state)

    def _validate_initial_state(self, initial_state: Qobj) -> None:
        _validate_qutip_state(initial_state)
        qt = _require_qutip()
        # MESolver inherits from SESolver, but supports density-matrix evolution.
        if initial_state.isoper and not isinstance(self.native_solver, qt.MESolver):
            raise ValueError(
                "Density-matrix evolution requires MESolver; use solver='mesolve' "
                "or 'auto', or supply a native MESolver"
            )

    def start(self, initial_state: Qobj, time_s: float) -> None:
        """Initialize (or restart) integration at the supplied time in seconds."""
        self._validate_initial_state(initial_state)
        self.native_solver.start(initial_state, time_s)

    def step(self, time_s: float) -> Qobj:
        """Integrate to an observation time and return an independent native state."""
        return self.native_solver.step(time_s, copy=True)

    def physics_metadata(self) -> dict:
        """Capture the effective generator, including native overrides and dissipation.

        A master-equation generator includes collapse terms even when the native
        solver does not retain their separate decomposition. Time-dependent RHS
        objects cannot generally be serialized; never substitute their value at
        one time for the full evolution law.
        """
        rhs = self.native_solver.rhs
        description = {
            "kind": "liouvillian" if rhs.issuper else "schrodinger_generator",
            "unit": "1/s",
            "dims": rhs.dims,
            "constant": bool(rhs.isconstant),
        }
        if not rhs.isconstant:
            return {
                **description,
                "serialized": False,
                "reason": "Time-dependent generator requires its original model or recipe; "
                          "coefficient functions, captured values and feedback are not serialized",
            }
        operator = rhs(0.0)
        as_scipy = getattr(operator.data, "as_scipy", None)
        if as_scipy is not None:
            csr = as_scipy().tocsr()
            data = {
                "format": "csr", "shape": list(csr.shape),
                "data": csr.data.copy(), "indices": csr.indices.copy(),
                "indptr": csr.indptr.copy(),
            }
        else:
            data = {"format": "dense", "data": operator.full()}
        return {**description, "serialized": True, "generator": data}


__all__ = ["QutipSolver", "QutipSolverName"]
