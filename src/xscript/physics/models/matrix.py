"""Finite-dimensional, time-independent quantum model with explicit tensor dimensions."""
from dataclasses import dataclass

import numpy as np

from xscript.physics.base_model import PhysicalModel
from xscript.runtime.backends.qutip import QutipAdapter, QutipModel


@dataclass(frozen=True)
class MatrixHamiltonian(PhysicalModel):
    hamiltonian_rad_s: object
    dimensions: tuple
    collapse_operators: tuple = ()
    observables: object = None


def build_matrix_model(model):
    from xscript.runtime.backends.qutip.solver import _require_qutip
    qt = _require_qutip()
    dimensions = tuple(model.dimensions)
    if not dimensions or any(isinstance(n, bool) or not isinstance(n, int) or n < 1 for n in dimensions):
        raise ValueError("Positive integer subsystem dimensions are required")
    size = int(np.prod(dimensions))

    def operator(value, *, hermitian=False):
        array = np.array(value, dtype=complex, copy=True)
        if array.shape != (size, size) or not np.isfinite(array).all():
            raise ValueError("Operators must be finite square matrices matching subsystem dimensions")
        if hermitian and not np.allclose(array, array.conj().T, atol=1e-12, rtol=0):
            raise ValueError("Hamiltonians and measured observables must be Hermitian")
        return qt.Qobj(array, dims=[list(dimensions), list(dimensions)])

    return QutipModel(
        hamiltonian=operator(model.hamiltonian_rad_s, hermitian=True),
        c_ops=tuple(operator(x) for x in model.collapse_operators),
        observables={name: operator(value, hermitian=True)
                     for name, value in (model.observables or {}).items()},
    )


matrix_qutip = QutipAdapter(build_model=build_matrix_model)
