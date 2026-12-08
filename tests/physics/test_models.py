"""Analytic quantum limits, conventions and physical invariants."""

# Backend imports follow the optional-runtime check.
# ruff: noqa: E402

import numpy as np
import pytest

qt = pytest.importorskip("qutip")

from xscript.physics.experiments import run_two_level_experiment
from xscript.physics.models import TwoLevelSystem, two_level_qutip
from xscript.runtime.simulations import QutipConfig, qutip_quantity


def config():
    return QutipConfig(200, dt_s=0.01, solver_options={"atol": 1e-11, "rtol": 1e-10})


@pytest.mark.parametrize("drive,detuning", [(0j, 1.0), (2.0, 0.0), (2+3j, -1.5)])
def test_rabi_solution_and_total_population(drive, detuning):
    system = TwoLevelSystem(drive, detuning)
    result = run_two_level_experiment(system, config())
    omega = abs(drive)
    generalized = np.hypot(omega, detuning)
    expected = (omega/generalized)**2 * np.sin(generalized*result.hist_time/2)**2
    np.testing.assert_allclose(result.quantity_history["population_e"], expected, atol=1e-8)
    np.testing.assert_allclose(sum(result.quantity_history.values()), 1, atol=1e-10)


@pytest.mark.parametrize("drive", [2+3j, lambda t: (2+3j)*np.exp(1j*t)])
def test_complex_drive_hamiltonian_is_hermitian(drive):
    model = TwoLevelSystem(drive, 0.7).adapt(two_level_qutip)
    for time in (0.0, 0.3, 1.0):
        hamiltonian = (model.hamiltonian(time) if isinstance(model.hamiltonian, qt.QobjEvo)
                       else model.hamiltonian)
        np.testing.assert_allclose(hamiltonian.full(), hamiltonian.dag().full(), atol=1e-14)


@pytest.mark.parametrize("detuning", [-1.3, 1.3])
def test_detuning_sign_is_checked_through_coherence_phase(detuning):
    initial = (qt.basis(2, 0) + qt.basis(2, 1)).unit()
    result = run_two_level_experiment(
        TwoLevelSystem(0j, detuning), config(), initial_state=initial, record=(),
        quantities=[qutip_quantity("coherence", lambda state, t:
                    state.physical_state.proj()[0, 1])],
    )
    # H = diag(-Delta/2, +Delta/2): rho_ge rotates as exp(+i Delta t).
    np.testing.assert_allclose(result.quantity_history["coherence"],
                               0.5*np.exp(1j*detuning*result.hist_time), atol=1e-8)


def test_decay_dephasing_trace_and_positivity():
    initial = (qt.basis(2, 0) + qt.basis(2, 1)).unit()
    result = run_two_level_experiment(
        TwoLevelSystem(0j, decay_rate_s=0.7, dephasing_rate_s=0.3), config(),
        initial_state=initial,
        quantities=[qutip_quantity("density", lambda state, t:
                    (state.physical_state.proj() if state.physical_state.isket
                     else state.physical_state).full())],
    )
    rho = result.quantity_history["density"]
    np.testing.assert_allclose(rho[:, 1, 1], 0.5*np.exp(-0.7*result.hist_time), atol=1e-8)
    np.testing.assert_allclose(rho[:, 0, 1], 0.5*np.exp(-0.65*result.hist_time), atol=1e-8)
    np.testing.assert_allclose(np.trace(rho, axis1=1, axis2=2), 1, atol=1e-10)
    assert np.min(np.linalg.eigvalsh(rho)) >= -1e-10


def test_preparation_is_a_run_choice_and_model_is_reusable():
    system = TwoLevelSystem(0j, decay_rate_s=0.7)
    ground = run_two_level_experiment(system, config())
    excited = run_two_level_experiment(system, config(), initial_state="excited")
    np.testing.assert_allclose(ground.quantity_history["population_e"], 0, atol=1e-12)
    np.testing.assert_allclose(excited.quantity_history["population_e"],
                               np.exp(-0.7*excited.hist_time), atol=1e-8)
    with pytest.raises(ValueError, match="Unknown initial state"):
        run_two_level_experiment(system, config(), initial_state="missing")
