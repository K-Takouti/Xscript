"""Exercise new physics and a third simulation family through public contracts."""

import importlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from xscript.physics import PhysicalModel
from xscript.runtime.simulations import (
    RecordingPolicy, SimulationResult, load_run, save_run,
)


@pytest.fixture
def decay(monkeypatch):
    # Treat the authoring example as an external package, including under spawn.
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "examples/extensions"))
    return importlib.import_module("decay")


def test_external_family_analytic_solution_and_preparation_reuse(decay):
    physical = decay.LossExperiment(decay.DecayModel(0.2), decay.DecayModel(0.3)).build_model()
    model = physical.adapt(decay.decay_adapter)
    initial = decay.DecayInitialState(100.0)
    config = decay.DecayConfig(100, save_every=7, dt_s=0.01)
    first = decay.decay_run_sim(config, model, initial_state=initial)
    first.final_state.amount = -1
    second = decay.decay_run_sim(config, model, initial_state=initial)
    assert isinstance(second, SimulationResult)
    np.testing.assert_allclose(second.quantity_history["amount"],
                               100 * np.exp(-0.5 * second.hist_time), rtol=1e-13)
    np.testing.assert_array_equal(first.quantity_history["amount"], second.quantity_history["amount"])
    assert second.final_state.amount > 0 and initial.amount == 100
    assert second.metadata["preparation"]["amount"] == 100
    assert second.metadata["provenance"]["details"]["model_inputs"]["rate_s"] == 0.5


@pytest.mark.parametrize("termination", ["completed", "stopped", "cancelled"])
def test_external_family_recording_terminal_checkpoint_and_archive(decay, tmp_path, termination):
    progress = []
    options = {}
    steps = 20
    if termination == "stopped":
        options["stop_conditions"] = [lambda state, context: context.step_number == 3]
        steps = 3
    elif termination == "cancelled":
        options["should_cancel"] = lambda: bool(progress) and progress[-1].steps_completed >= 3
        steps = 3
    directory = tmp_path / "checkpoints"
    result = decay.decay_run_sim(
        decay.DecayConfig(20, dt_s=0.1), decay.DecayDynamics(0.5),
        initial_state=decay.DecayInitialState(100),
        recording=RecordingPolicy(steps=(1, 2)),
        on_progress=progress.append, progress_interval_s=0,
        recording_directory=directory, checkpoint_interval=4, **options,
    )
    assert result.finish_reason == progress[-1].finish_reason == termination
    assert result.steps_completed == steps
    np.testing.assert_array_equal(result.step_history, [0, 1, 2, steps])
    assert json.loads((directory / "checkpoints.json").read_text())["frames"] == 4
    loaded = load_run(save_run(result, tmp_path / "decay.npz"))
    np.testing.assert_array_equal(loaded.hist_time, result.hist_time)
    np.testing.assert_array_equal(loaded.quantity_history["amount"], result.quantity_history["amount"])
    assert loaded.metadata["configuration"]["dt_s"] == 0.1


def test_external_family_runs_in_worker_with_plain_inputs(decay):
    from xscript.runtime.execution import ProcessWorker

    with ProcessWorker() as worker:
        result = worker.submit(
            decay.decay_run_sim, decay.DecayConfig(10, dt_s=0.1), decay.DecayDynamics(0.5),
            initial_state=decay.DecayInitialState(100),
        ).result(timeout=15)
    assert isinstance(result, SimulationResult)
    assert result.final_state.amount == pytest.approx(100 * np.exp(-0.5))


def test_external_input_bundle_can_be_edited_without_gui_special_cases(decay):
    from xscript.application.gui.binding import BindingError, ModelBinding

    @dataclass(frozen=True)
    class Inputs:
        experiment: decay.LossExperiment
        config: decay.DecayConfig
        initial_state: decay.DecayInitialState

    original = Inputs(decay.LossExperiment(decay.DecayModel(0.2), decay.DecayModel(0.3)),
                      decay.DecayConfig(10, dt_s=0.1), decay.DecayInitialState(100))
    binding = ModelBinding(original)
    edited = binding.snapshot({"experiment.induced.rate_s": "0.8", "initial_state.amount": "50"})
    result = decay.decay_run_sim(
        edited.config, edited.experiment.build_model().adapt(decay.decay_adapter),
        initial_state=edited.initial_state,
    )
    assert result.final_state.amount == pytest.approx(50 * np.exp(-1))
    assert original.initial_state.amount == 100 and original.experiment.induced.rate_s == 0.3
    with pytest.raises(BindingError, match="nonnegative"):
        binding.snapshot({"initial_state.amount": "-1"})


def test_external_family_zero_steps(decay):
    result = decay.decay_run_sim(decay.DecayConfig(0), decay.DecayDynamics(0.5),
                                 initial_state=decay.DecayInitialState(100))
    np.testing.assert_array_equal(result.hist_time, [0])
    np.testing.assert_array_equal(result.quantity_history["amount"], [100])


def test_three_level_physics_uses_unmodified_quantum_runtime():
    qt = pytest.importorskip("qutip")
    from xscript.runtime.backends.qutip import QutipAdapter, QutipModel
    from xscript.runtime.simulations import QutipConfig, QutipInitialState, qutip_run_sim

    @dataclass(frozen=True)
    class ThreeLevelDecay(PhysicalModel):
        upper_rate_s: float
        lower_rate_s: float

    def build(system):
        ground, middle, upper = [qt.basis(3, index) for index in range(3)]
        return QutipModel(
            hamiltonian=0 * qt.qeye(3),
            c_ops=[np.sqrt(system.upper_rate_s) * middle * upper.dag(),
                   np.sqrt(system.lower_rate_s) * ground * middle.dag()],
            states={"upper": upper},
            observables={"upper_population": upper.proj(), "trace": qt.qeye(3)},
        )

    model = ThreeLevelDecay(2.0, 0.5).adapt(QutipAdapter(build))
    result = qutip_run_sim(
        QutipConfig(100, dt_s=0.01, save_every=7, solver_options={"atol": 1e-11, "rtol": 1e-10}),
        model, initial_state=QutipInitialState("upper"), record=("upper_population", "trace"),
    )
    np.testing.assert_allclose(result.quantity_history["upper_population"],
                               np.exp(-2 * result.hist_time), atol=1e-8)
    np.testing.assert_allclose(result.quantity_history["trace"], 1, atol=1e-10)
    assert result.final_state.physical_state.shape == (3, 3)


def test_two_dimensional_physics_uses_unmodified_classical_runtime():
    from xscript.runtime.simulations import (
        VerletAdapter, VerletConfig, VerletInitialState, VerletModel, verlet_run_sim,
    )

    @dataclass(frozen=True)
    class PlanarTrap(PhysicalModel):
        omega_x_rad_s: float
        omega_y_rad_s: float

    def build(system):
        frequencies = np.array([system.omega_x_rad_s, system.omega_y_rad_s])
        return VerletModel(accelerations=[lambda state, t: -frequencies**2 * state.positions])

    physical = PlanarTrap(1, 2)
    initial = VerletInitialState(positions=[[1, 2], [3, 4]], velocities=0)
    result = verlet_run_sim(
        VerletConfig(200, num_points=2, dt=0.001), physical.adapt(VerletAdapter(build)),
        initial_state=initial,
    )
    expected = initial.positions * np.cos(result.hist_time[:, None, None] * np.array([1, 2]))
    np.testing.assert_allclose(result.hist_position, expected, atol=2e-6)
