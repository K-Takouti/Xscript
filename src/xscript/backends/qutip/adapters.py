"""Translate physical descriptions into native QuTiP inputs, without running them."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Optional, TypeVar, Union

from xscript.physics import ModelAdapter, PhysicalModel

if TYPE_CHECKING:
    from qutip import Qobj, QobjEvo


PhysicalModelT = TypeVar("PhysicalModelT", bound=PhysicalModel)


@dataclass(frozen=True)
class QutipModel:
    """Translated physics in native QuTiP objects, independent of a run.

    Supply H/hbar in rad/s for time in seconds. Hamiltonians accept native
    Qobj, QobjEvo, list, and callable forms. ``c_ops`` describes dissipation.
    Optional ``states`` and ``observables`` give names to available preparations
    and operators; they do not choose an initial state or record anything.
    All objects remain accessible for direct QuTiP use.
    """

    hamiltonian: Union[Qobj, QobjEvo, list, Callable]
    c_ops: Sequence[Union[Qobj, QobjEvo]] = ()
    states: Mapping[str, Qobj] = field(default_factory=dict)
    observables: Mapping[str, Union[Qobj, QobjEvo]] = field(default_factory=dict)

    def expectation(
        self,
        name: str,
        physical_state: Qobj,
        *,
        time_s: Optional[float] = None,
    ) -> Union[float, complex]:
        """Evaluate a named observable on a native ket or density matrix.

        Time-dependent QobjEvo observables require ``time_s``. This calculation
        does not record a value; recording is chosen by the simulation caller.
        """
        from .solver import _require_qutip

        qt = _require_qutip()
        operator = self.observables[name]
        if isinstance(operator, qt.QobjEvo):
            if time_s is None:
                raise ValueError("time_s is required for a time-dependent observable")
            operator = operator(time_s)
        return qt.expect(operator, physical_state)


@dataclass(frozen=True)
class QutipAdapter(ModelAdapter[PhysicalModelT, QutipModel]):
    """Use a named builder to translate physical models into QuTiP inputs.

    The builder owns the mathematical translation. One builder can serve any
    models sharing its input contract; parameter changes need no new adapter.
    Different mathematical representations may need different builders, using
    this same adapter class. No level count or approximation is imposed here.
    Initial preparation, recording, and stopping rules belong to the run.
    """

    build_model: Callable[[PhysicalModelT], QutipModel]

    def adapt(self, model: PhysicalModelT) -> QutipModel:
        translated = self.build_model(model)
        if not isinstance(translated, QutipModel):
            raise TypeError("A QuTiP adapter builder must return a QutipModel")
        return translated


__all__ = ["QutipAdapter", "QutipModel"]
