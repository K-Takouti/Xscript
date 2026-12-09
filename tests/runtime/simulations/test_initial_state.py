"""Preparation contracts, repeatable runs, and compatibility with existing inputs."""

import pickle
import subprocess
import sys

import numpy as np
import pytest

from xscript.runtime.simulations import (
    QutipInitialState,
    VerletConfig,
    VerletInitialState,
    VerletModel,
    verlet_run_sim,
)


def test_quantum_config_detaches_caller_solver_options():
    from dataclasses import replace
    from xscript.runtime.simulations import QutipConfig

    options = {"rtol": 1e-8}
    config = QutipConfig(10, dt_s=0.1, solver_options=options)
    options["rtol"] = 0.5
    assert config.solver_options == {"rtol": 1e-8}
    changed = replace(config, num_steps=20)
    changed.solver_options["rtol"] = 0.1
    assert config.solver_options == {"rtol": 1e-8}


@pytest.mark.parametrize("family", ["qutip", "verlet"])
@pytest.mark.parametrize("wrong_input", ["config", "model"])
def test_mixed_family_inputs_fail_before_preparation_or_storage(family, wrong_input, tmp_path):
    from xscript.runtime.simulations import QutipConfig, QutipModel, qutip_run_sim

    configs = {"qutip": QutipConfig(1, dt_s=0.1),
               "verlet": VerletConfig(1, num_points=1, dt=0.1)}
    models = {"qutip": QutipModel(hamiltonian=None), "verlet": VerletModel()}
    other = "verlet" if family == "qutip" else "qutip"
    config = configs[other if wrong_input == "config" else family]
    model = models[other if wrong_input == "model" else family]
    run = qutip_run_sim if family == "qutip" else verlet_run_sim
    directory = tmp_path / "invalid"
    with pytest.raises(TypeError, match=wrong_input):
        run(config, model, initial_state=None, recording_directory=directory)
    assert not directory.exists()


def test_invalid_native_quantum_preparation_reports_the_input_contract():
    qt = pytest.importorskip("qutip")
    from xscript.runtime.simulations import QutipConfig, QutipModel, qutip_run_sim

    with pytest.raises(TypeError, match="initial_state must be a QuTiP ket or density matrix"):
        qutip_run_sim(QutipConfig(1, dt_s=0.1), QutipModel(qt.qeye(2)), initial_state=[1, 0])


@pytest.mark.parametrize("positions, velocities, expected", [
    (1.0, 0.0, (1, 1)),
    ([1.0, 2.0], [0.0, 1.0], (2, 1)),
    ([[1.0, 2.0, 3.0]], 0.0, (1, 3)),
    ([[1.0, 2.0], [3.0, 4.0]], [[0.0, 1.0], [2.0, 3.0]], (2, 2)),
])
def test_classical_shapes(positions, velocities, expected):
    initial = VerletInitialState(positions=positions, velocities=velocities)
    assert initial.positions.shape == initial.velocities.shape == expected
    assert (initial.num_points, initial.dimensions) == expected
    assert not initial.positions.flags.writeable
    assert not initial.velocities.flags.writeable


@pytest.mark.parametrize("positions, velocities, error, message", [
    ([], 0.0, ValueError, "nonempty"),
    ([[]], 0.0, ValueError, "nonempty"),
    (np.zeros((1, 1, 1)), 0.0, ValueError, "points, dimensions"),
    ([np.nan], 0.0, ValueError, "finite"),
    ([1.0], np.inf, ValueError, "finite"),
    ([1j], 0.0, TypeError, "real numbers"),
    ([1.0], 1j, TypeError, "real numbers"),
    ([1.0, 2.0], [0.0], ValueError, "match positions"),
    ([[1.0, 2.0]], [0.0, 0.0], ValueError, "match positions"),
])
def test_invalid_classical_inputs(positions, velocities, error, message):
    with pytest.raises(error, match=message):
        VerletInitialState(positions=positions, velocities=velocities)


@pytest.mark.parametrize("method", ["velocity_verlet", "midpoint"])
def test_repeat_runs_and_legacy_equivalence(method):
    positions = np.array([[1.0, 2.0], [3.0, 4.0]])
    velocities = np.array([[0.5, 0.0], [0.0, 0.5]])
    initial = VerletInitialState(positions, velocities)
    positions[:] = velocities[:] = 99.0
    config = VerletConfig(20, num_points=initial.num_points, dt=0.01, method=method)
    model = VerletModel(accelerations=[lambda state, t: -state.positions])
    first = verlet_run_sim(config, model, initial_state=initial)
    first.final_state.positions[:] = 99.0
    second = verlet_run_sim(config, model, initial_state=initial)
    legacy = verlet_run_sim(
        config, model,
        position_fn=lambda i: initial.positions[i], velocity_fn=lambda i: initial.velocities[i],
    )
    np.testing.assert_array_equal(first.hist_position, second.hist_position)
    np.testing.assert_array_equal(second.hist_position, legacy.hist_position)
    np.testing.assert_array_equal(initial.positions, [[1.0, 2.0], [3.0, 4.0]])
    np.testing.assert_array_equal(second.metadata["preparation"]["positions"], initial.positions)


def test_count_conflicts_missing_preparation_and_model_override():
    config = VerletConfig(1, num_points=2, dt=0.01)
    initial = VerletInitialState([1.0, 2.0], 0.0)
    model = VerletModel(position_fn=lambda i: 99.0, velocity_fn=lambda i: 99.0)
    with pytest.raises(ValueError, match="match config.num_points"):
        verlet_run_sim(config, model, initial_state=VerletInitialState([1.0], 0.0))
    for argument in ("position_fn", "velocity_fn"):
        with pytest.raises(ValueError, match="not both"):
            verlet_run_sim(config, model, initial_state=initial, **{argument: lambda i: 0.0})
    with pytest.raises(TypeError, match="VerletInitialState"):
        verlet_run_sim(config, model, initial_state=[1.0, 2.0])
    with pytest.raises(ValueError, match="initial_state=VerletInitialState"):
        verlet_run_sim(config, VerletModel())
    result = verlet_run_sim(config, model, initial_state=initial)
    np.testing.assert_array_equal(result.final_positions, [[1.0], [2.0]])


def test_gaussian_reproducibility_and_global_rng_isolation():
    global_state = np.random.get_state()
    first = VerletInitialState.gaussian(
        10, position_std=0.5, velocity_std=0.2, dimensions=3, seed=7,
    )
    second = VerletInitialState.gaussian(
        10, position_std=0.5, velocity_std=0.2, dimensions=3, seed=7,
    )
    np.testing.assert_array_equal(first.positions, second.positions)
    np.testing.assert_array_equal(first.velocities, second.velocities)
    assert first.positions.shape == (10, 3)
    for before, after in zip(global_state, np.random.get_state()):
        np.testing.assert_equal(before, after)
    resting = VerletInitialState.gaussian(
        2, position_std=0.0, position_mean=3.0, velocity_std=0.0, seed=7,
    )
    np.testing.assert_array_equal(resting.positions, [[3.0], [3.0]])
    np.testing.assert_array_equal(resting.velocities, [[0.0], [0.0]])
    restored = pickle.loads(pickle.dumps(first))
    np.testing.assert_array_equal(restored.positions, first.positions)
    assert not restored.positions.flags.writeable
    assert not restored.velocities.flags.writeable


@pytest.mark.parametrize("settings, error", [
    ({"num_points": 0}, ValueError),
    ({"num_points": True}, TypeError),
    ({"dimensions": 1.5}, TypeError),
    ({"dimensions": 0}, ValueError),
    ({"position_std": -1.0}, ValueError),
    ({"velocity_std": -1.0}, ValueError),
    ({"velocity_mean": np.nan}, ValueError),
    ({"position_mean": [1.0, 2.0]}, ValueError),
    ({"position_std": 1j}, ValueError),
])
def test_gaussian_validation(settings, error):
    arguments = dict(num_points=3, position_std=1.0, velocity_std=0.0)
    with pytest.raises(error):
        VerletInitialState.gaussian(**{**arguments, **settings})


def test_harmonic_recipe_accepts_preparation():
    from xscript.physics.experiments import run_harmonic_experiment
    from xscript.physics.models import HarmonicTrap

    initial = VerletInitialState([1.0], 0.0)
    result = run_harmonic_experiment(
        HarmonicTrap(mass_kg=1.0, omega_rad_s=0.0),
        VerletConfig(3, num_points=1, dt=0.1), initial_state=initial,
    )
    np.testing.assert_array_equal(result.final_positions, [[1.0]])


def test_named_preparation_does_not_import_optional_dependencies():
    script = """
import sys
from xscript.runtime.simulations import QutipInitialState, VerletInitialState
assert QutipInitialState(state='ground').state == 'ground'
assert VerletInitialState([1.0], 0.0).num_points == 1
assert not any(name in sys.modules for name in ('qutip', 'arc', 'PyQt6', 'matplotlib.pyplot'))
"""
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("density", [False, True])
def test_qutip_named_native_and_wrapped_inputs_agree(density):
    qt = pytest.importorskip("qutip")
    from xscript.physics.models import TwoLevelSystem, two_level_qutip
    from xscript.runtime.simulations import QutipConfig, qutip_run_sim

    model = TwoLevelSystem(rabi_rad_s=1.0).adapt(two_level_qutip)
    native = model.states["ground"].proj() if density else model.states["ground"]
    # Keep density preparation sparse through the wrapper.
    native = native.to("CSR")
    initial = QutipInitialState(state=native)
    assert type(initial.state.data) is type(native.data)
    snapshot = native.copy()
    native.dims = [[1, 2], [1, 2] if density else [1, 1]]
    assert initial.state.dims == snapshot.dims
    config = QutipConfig(10, dt_s=0.1)
    outputs = [qutip_run_sim(config, model, initial_state=state, record="population_e")
               for state in (initial, initial, snapshot, QutipInitialState("ground"), "ground")]
    for result in outputs[1:]:
        np.testing.assert_allclose(result.quantity_history["population_e"],
                                   outputs[0].quantity_history["population_e"], atol=1e-6)
    assert (initial.state - snapshot).norm() == 0
    if density:
        assert outputs[0].metadata["backend"]["solver"] == "mesolve"
        assert outputs[0].metadata["preparation"]["state"]["format"] == "csr"
    assert isinstance(initial.resolve(model), qt.Qobj)


def test_qutip_errors_and_recipe_forwarding():
    qt = pytest.importorskip("qutip")
    from xscript.physics.experiments import run_pulse_experiment, run_two_level_experiment
    from xscript.physics.experiments.pulses import PulseSequence
    from xscript.physics.models import TwoLevelSystem, two_level_qutip
    from xscript.runtime.simulations import QutipConfig, qutip_run_sim

    config = QutipConfig(1, dt_s=0.1)
    system = TwoLevelSystem(rabi_rad_s=0.0)
    with pytest.raises(ValueError, match="nonempty"):
        QutipInitialState("")
    for value in (None, [1.0, 0.0], qt.basis(2, 0).dag()):
        with pytest.raises(TypeError, match="ket or density matrix"):
            QutipInitialState(value)
    from xscript.runtime.simulations import QutipModel

    invalid_model = QutipModel(hamiltonian=qt.sigmaz(), states={"ground": "not a Qobj"})
    with pytest.raises(TypeError, match="ket or density matrix"):
        QutipInitialState("ground").resolve(invalid_model)
    with pytest.raises(ValueError, match="Available states:.*ground"):
        qutip_run_sim(
            config, system.adapt(two_level_qutip), initial_state=QutipInitialState("bad"),
        )
    excited = run_two_level_experiment(system, config, initial_state=QutipInitialState("excited"))
    assert excited.quantity_history["population_e"][-1] == pytest.approx(1.0)
    drive = PulseSequence.ramsey(2*np.pi*1e6, 2e-6)
    result = run_pulse_experiment(
        TwoLevelSystem(rabi_rad_s=drive), num_steps=40,
        initial_state=QutipInitialState("ground"),
    )
    assert result.quantity_history["population_e"][-1] == pytest.approx(1.0, abs=2e-6)


def test_particle_count_belongs_to_preparation_and_config_can_be_reused():
    config = VerletConfig(3, dt=0.1)
    for positions in ([1], [1, 2, 3]):
        initial = VerletInitialState(positions, 2.0)
        result = verlet_run_sim(config, VerletModel(), initial_state=initial)
        np.testing.assert_allclose(result.final_positions[:, 0], np.array(positions) + 0.6)
        assert result.final_state.active.shape == (len(positions),)
        assert result.metadata["preparation"]["positions"].shape == (len(positions), 1)
        assert result.metadata["configuration"]["num_points"] is None
    assert config.num_points is None


def test_callback_factory_prepares_once_and_legacy_inputs_follow_same_path():
    calls = []

    def position(index):
        calls.append(index)
        return [index + 1, index + 2]

    initial = VerletInitialState.from_functions(
        2, position_fn=position, velocity_fn=lambda i: [1, 2],
    )
    for _ in range(2):
        result = verlet_run_sim(VerletConfig(2, dt=0.1), VerletModel(), initial_state=initial)
        np.testing.assert_allclose(result.final_positions, [[1.2, 2.4], [2.2, 3.4]])
    assert calls == [0, 1]
    legacy = verlet_run_sim(
        VerletConfig(2, num_points=2, dt=0.1),
        VerletModel(position_fn=position, velocity_fn=lambda i: [99, 99]),
        velocity_fn=lambda i: [1, 2],
    )
    np.testing.assert_array_equal(result.hist_position, legacy.hist_position)
    assert calls == [0, 1, 0, 1]
    assert not initial.positions.flags.writeable


@pytest.mark.parametrize("value,error", [(float("nan"), ValueError), (1j, TypeError)])
def test_legacy_and_explicit_callbacks_use_the_same_preparation_validation(value, error):
    def position(i):
        return value

    def velocity(i):
        return 0
    with pytest.raises(error):
        VerletInitialState.from_functions(1, position_fn=position, velocity_fn=velocity)
    with pytest.raises(error):
        verlet_run_sim(VerletConfig(1, num_points=1, dt=0.1),
                       VerletModel(position_fn=position, velocity_fn=velocity))


def test_legacy_callbacks_require_an_explicit_count_before_recording(tmp_path):
    with pytest.raises(ValueError, match="Legacy initializers require config.num_points"):
        verlet_run_sim(
            VerletConfig(1, dt=0.1), VerletModel(position_fn=lambda i: 1, velocity_fn=lambda i: 0),
            recording_directory=tmp_path / "unused",
        )
    assert not (tmp_path / "unused").exists()


@pytest.mark.parametrize("initial_kind", ["name", "wrapped", "native"])
def test_quantum_zero_step_preparation_is_owned_by_run_without_starting_native_solver(
    initial_kind, monkeypatch,
):
    qt = pytest.importorskip("qutip")
    from xscript.runtime.simulations import QutipConfig, QutipModel, qutip_run_sim

    original = qt.basis(2, 0)
    model = QutipModel(qt.sigmaz(), states={"ground": original})
    initial = {"name": "ground", "wrapped": QutipInitialState(original), "native": original}[initial_kind]
    solver = qt.SESolver(model.hamiltonian)
    monkeypatch.setattr(solver, "start", lambda *a, **k: pytest.fail("zero steps must not integrate"))
    result = qutip_run_sim(QutipConfig(0, dt_s=0.1), model, initial_state=initial, solver=solver)
    assert result.final_state.physical_state is not original
    if initial_kind == "wrapped":
        assert result.final_state.physical_state is not initial.state
    result.final_state.physical_state.dims = [[1, 2], [1, 1]]
    assert original.dims == [[2], [1]]
    assert result.metadata["preparation"]["dims"] == [[2], [1]]


def test_native_solver_start_uses_the_same_state_contract_as_preparation():
    qt = pytest.importorskip("qutip")
    from xscript.runtime.backends.qutip import QutipModel, QutipSolver

    solver = QutipSolver(QutipModel(qt.sigmaz()), qt.basis(2, 0))
    with pytest.raises(TypeError, match="ket or density matrix"):
        solver.start([1, 0], 0)
    with pytest.raises(ValueError, match="Density-matrix evolution requires MESolver"):
        solver.start(qt.basis(2, 0).proj(), 0)
