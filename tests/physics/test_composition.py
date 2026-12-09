"""Experiment authors reuse scientific recipes with only a physical builder."""

import importlib
from dataclasses import dataclass, field, replace
from math import pi
from pathlib import Path

import numpy as np
import pytest

from xscript.physics import PhysicalExperiment, PhysicalModel
from xscript.physics.experiments import (
    run_harmonic_experiment, run_pulse_experiment, run_two_level_experiment,
)
from xscript.physics.models import HarmonicTrap, OpticalAttenuation, TwoLevelSystem
from xscript.runtime.simulations import (
    QutipConfig, RunProvenance, VerletConfig, VerletInitialState, load_run, save_run,
)


@pytest.fixture
def attenuated_drive(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "examples/experiments"))
    return importlib.import_module("attenuated_drive").AttenuatedDrive


def test_composition_preserves_phase_and_other_physics_without_mutating_inputs(attenuated_drive):
    drive = TwoLevelSystem(rabi_rad_s=2j, detuning_rad_s=3,
                           decay_rate_s=0.1, dephasing_rate_s=0.2)
    experiment = attenuated_drive(drive, OpticalAttenuation(0.25))
    physical = experiment.build_model()
    assert physical == replace(drive, rabi_rad_s=1j)
    assert experiment.drive.rabi_rad_s == 2j
    assert replace(experiment, attenuation=OpticalAttenuation(0)).build_model().rabi_rad_s == 0
    with pytest.raises(ValueError, match="constant"):
        attenuated_drive(replace(drive, rabi_rad_s=lambda t: 1), OpticalAttenuation(0.25))


def test_external_composition_runs_against_analytic_solution_and_archives_inputs(
    attenuated_drive, tmp_path,
):
    pytest.importorskip("qutip")
    experiment = attenuated_drive(TwoLevelSystem(rabi_rad_s=2*pi*1e6), OpticalAttenuation(0.25))
    result = run_two_level_experiment(experiment, QutipConfig(100, dt_s=1e-8))
    expected = np.sin(pi*0.5e6*result.hist_time)**2
    np.testing.assert_allclose(result.quantity_history["population_e"], expected, atol=2e-6)
    archived = load_run(save_run(result, tmp_path / "composition"))
    details = archived.metadata["provenance"]["details"]
    assert details["experiment_inputs"]["attenuation"]["power_transmission"] == 0.25
    assert details["experiment_inputs"]["drive"]["rabi_rad_s"] == 2*pi*1e6
    assert details["model_inputs"]["rabi_rad_s"] == pi*1e6
    assert details["experiment_type"] == "attenuated_drive.AttenuatedDrive"


@dataclass
class ExampleExperiment(PhysicalExperiment):
    model: PhysicalModel
    builds: int = field(default=0, init=False)

    def build_model(self):
        self.builds += 1
        return self.model


@pytest.mark.parametrize("family", ["classical", "quantum", "pulses"])
@pytest.mark.parametrize("custom_provenance", [False, True])
def test_recipes_build_once_per_run_and_preserve_run_controls(family, custom_provenance, tmp_path):
    if family == "classical":
        model = HarmonicTrap(mass_kg=1, omega_rad_s=1)
        run = run_harmonic_experiment
        config = VerletConfig(10, num_points=1, dt=0.01)
        options = {"initial_state": VerletInitialState([2], 0), "record": "position"}
    else:
        pytest.importorskip("qutip")
        from xscript.physics.experiments.pulses import PulseSequence

        drive = PulseSequence.ramsey(2*pi*1e6, 2e-6) if family == "pulses" else 2*pi*1e6
        model = TwoLevelSystem(rabi_rad_s=drive)
        run = run_pulse_experiment if family == "pulses" else run_two_level_experiment
        config = QutipConfig(10, dt_s=1e-8)
        options = {"initial_state": "excited", "record": "population_e"}
    experiment = ExampleExperiment(model)
    provenance = RunProvenance("custom", details={"source": "measurement"})
    if custom_provenance:
        options["provenance"] = provenance
    progress = []
    result = run(
        experiment, config, **options, should_cancel=lambda: True, on_progress=progress.append,
        recording_directory=tmp_path / "recording", checkpoint_interval=4,
    )
    assert experiment.builds == 1
    assert result.finish_reason == progress[-1].finish_reason == "cancelled"
    assert result.steps_completed == 0
    name = options["record"]
    assert set(result.quantity_history) == {name}
    np.testing.assert_allclose(result.quantity_history[name], 2 if family == "classical" else 1)
    assert (tmp_path / "recording/checkpoints.json").exists()
    captured = result.metadata["provenance"]
    if custom_provenance:
        assert captured["model"] == "custom"
        assert captured["details"] == {"source": "measurement"}
    else:
        assert captured["details"]["experiment_inputs"]["builds"] == 1
        assert captured["details"]["experiment_type"].endswith(".ExampleExperiment")
    run(experiment, config, **options, should_cancel=lambda: True)
    assert experiment.builds == 2


@pytest.mark.parametrize("run,expected", [
    (run_two_level_experiment, "TwoLevelSystem"),
    (run_harmonic_experiment, "HarmonicTrap"),
    (run_pulse_experiment, "TwoLevelSystem"),
])
def test_wrong_composition_reports_builder_and_required_model_before_adaptation(run, expected):
    experiment = ExampleExperiment(OpticalAttenuation(0.5))
    with pytest.raises(TypeError, match=rf"ExampleExperiment.build_model\(\).*{expected}"):
        run(experiment, None)
    assert experiment.builds == 1


def test_built_experiment_is_independent_of_later_mutable_component_changes():
    experiment = ExampleExperiment(HarmonicTrap(mass_kg=1, omega_rad_s=1))
    initial = VerletInitialState([1], 0)
    config = VerletConfig(100, num_points=1, dt=0.001)
    first = run_harmonic_experiment(experiment, config, initial_state=initial)
    experiment.model = HarmonicTrap(mass_kg=1, omega_rad_s=2)
    second = run_harmonic_experiment(experiment, config, initial_state=initial)
    assert first.metadata["provenance"]["details"]["experiment_inputs"]["model"]["omega_rad_s"] == 1
    np.testing.assert_allclose(first.hist_position[:, 0, 0], np.cos(first.hist_time), atol=1e-7)
    np.testing.assert_allclose(second.hist_position[:, 0, 0], np.cos(2*second.hist_time), atol=1e-7)
