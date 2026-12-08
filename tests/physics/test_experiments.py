"""Physical compositions and shared recipes work without calibration inputs."""

import subprocess
import sys
from dataclasses import replace
from math import pi
from types import SimpleNamespace

import numpy as np
import pytest

from xscript.physics.constants import HBAR
from xscript.physics.atoms import AtomicLevel, AtomicTransition
from xscript.physics.units import convert_ev_to_hz
from xscript.physics import PhysicalExperiment
from xscript.physics.experiments import LaserDrivenAtom, run_laser_experiment, run_pulse_experiment
from xscript.physics.models import OpticalAttenuation, TwoLevelSystem
from xscript.physics.experiments.pulses import PulseSequence


class ExampleAtom:
    def energy_transition_ev(self, transition):
        return 2.0

    def dipole_matrix_element(self, transition):
        return SimpleNamespace(value_Cm=1e-29)


def laser_experiment():
    return LaserDrivenAtom(
        atom=ExampleAtom(), transition=AtomicTransition(
            AtomicLevel(5, 0, 0.5, mj=0.5), AtomicLevel(5, 1, 1.5, mj=1.5), q=1,
        ),
        laser=SimpleNamespace(
            q=1,
            frequency_hz=convert_ev_to_hz(2.0) + 5e6,
            electric_field_amplitude_v_m=300.0,
        ),
        attenuation=OpticalAttenuation(power_transmission=0.25),
    )


def test_laser_composition_builds_physical_model():
    experiment = laser_experiment()
    assert isinstance(experiment, PhysicalExperiment)
    model = experiment.build_model()
    assert isinstance(model, TwoLevelSystem)
    assert model.rabi_rad_s == pytest.approx(1e-29 * 150.0 / HBAR)
    assert model.detuning_rad_s == pytest.approx(-2*pi*5e6)
    assert model.decay_rate_s == model.dephasing_rate_s == 0
    assert experiment.build_model() == model


def test_laser_recipe_matches_constant_drive_solution():
    pytest.importorskip("qutip")
    from xscript.runtime.simulations import QutipConfig

    experiment = laser_experiment()
    physical = experiment.build_model()
    result = run_laser_experiment(experiment, QutipConfig(num_steps=40, dt_s=2e-9))
    omega = abs(physical.rabi_rad_s)
    generalized = np.hypot(omega, physical.detuning_rad_s)
    expected = (omega/generalized)**2 * np.sin(generalized*result.hist_time/2)**2
    np.testing.assert_allclose(result.quantity_history["population_e"], expected, atol=2e-6)
    provenance = result.metadata["provenance"]
    assert provenance["parameters"]["rabi_rad_s"]["value"] == physical.rabi_rad_s
    assert provenance["parameters"]["detuning_rad_s"]["value"] == physical.detuning_rad_s
    assert set(provenance["details"]) == {"inputs"}
    assert provenance["details"]["inputs"]["detuning_convention"] == "atom_minus_laser"
    assert "ExampleAtom" in provenance["parameters"]["rabi_rad_s"]["source"]


@pytest.mark.parametrize("phase,excited_population", [(0.0, 1.0), (pi, 0.0)])
def test_ramsey_physical_pulses_and_archive(tmp_path, phase, excited_population):
    pytest.importorskip("qutip")
    from xscript.runtime.simulations import load_run, save_run

    drive = PulseSequence.ramsey(2*pi*1e6, 2e-6, second_phase_rad=phase)
    result = run_pulse_experiment(TwoLevelSystem(rabi_rad_s=drive), num_steps=100)
    assert result.finish_reason == "completed"
    assert result.hist_time[-1] == pytest.approx(drive.duration_s)
    assert result.quantity_history["population_e"][-1] == pytest.approx(
        excited_population, abs=2e-6,
    )
    np.testing.assert_allclose(
        result.quantity_history["population_g"] + result.quantity_history["population_e"],
        1.0, atol=1e-8,
    )
    loaded = load_run(save_run(result, tmp_path / "ramsey"))
    inputs = loaded.metadata["provenance"]["details"]["model_inputs"]
    assert inputs["rabi_rad_s"]["pulses"][1]["phase_rad"] == phase
    np.testing.assert_array_equal(loaded.quantity_history["population_e"],
                                  result.quantity_history["population_e"])


def test_pulse_recipe_keeps_cooperative_cancellation():
    pytest.importorskip("qutip")
    drive = PulseSequence.ramsey(2*pi*1e6, 2e-6)
    result = run_pulse_experiment(
        TwoLevelSystem(rabi_rad_s=drive), num_steps=10, should_cancel=lambda: True,
    )
    assert result.finish_reason == "cancelled"
    assert result.steps_completed == 0
    assert len(result.hist_time) == 1


def test_pulse_resolution_is_a_run_choice(monkeypatch):
    import xscript.runtime.simulations as simulations

    drive = PulseSequence.ramsey(2*pi*1e6, 2e-6)
    system = TwoLevelSystem(rabi_rad_s=drive)
    monkeypatch.setattr(TwoLevelSystem, "adapt", lambda *args: SimpleNamespace(states={"ground": 0}))
    monkeypatch.setattr(simulations, "qutip_run_sim", lambda config, *args, **kwargs: config)
    coarse = run_pulse_experiment(system, steps_per_pulse=10)
    fine = run_pulse_experiment(system, steps_per_pulse=40)
    assert coarse.dt_s == fine.dt_s
    assert fine.solver_options["max_step"] == pytest.approx(drive.pulses[0].duration_s / 40)
    assert coarse.solver_options["max_step"] == 4 * fine.solver_options["max_step"]
    assert system.rabi_rad_s is drive


@pytest.mark.parametrize("resolution", [0, -1, True, 1.5])
def test_pulse_resolution_must_be_a_positive_integer(resolution):
    system = TwoLevelSystem(rabi_rad_s=PulseSequence.ramsey(2*pi*1e6, 2e-6))
    with pytest.raises(ValueError, match="steps_per_pulse"):
        run_pulse_experiment(system, steps_per_pulse=resolution)


def test_gui_snapshots_edit_physical_inputs_directly():
    from xscript.application.gui.binding import ExperimentSnapshot, ModelBinding
    from xscript.application.gui.recipes import default_models

    definitions = default_models()
    for definition in definitions:
        snapshot = ExperimentSnapshot(definition.model, definition.settings)
        binding = ModelBinding(snapshot)
        assert {node.name for node in binding.root.children} == {"model", "settings"}
        assert not any("calibration" in key or "overrides" in key for key in binding.parameters)
        binding.snapshot({})

    ramsey = definitions[-1]
    binding = ModelBinding(ExperimentSnapshot(ramsey.model, ramsey.settings))
    edited = binding.snapshot({"model.rabi_rad_s.pulses.1.phase_rad": str(pi)})
    assert edited.model.rabi_rad_s.pulses[1].phase_rad == pi
    assert ramsey.model.rabi_rad_s.pulses[1].phase_rad == 0.0
    assert edited.settings == replace(ramsey.settings)


def test_recipe_imports_do_not_load_optional_runtimes():
    code = """
import sys
import xscript.physics.experiments
import xscript.application.gui.recipes
assert not any(name in sys.modules for name in ('qutip', 'arc', 'PyQt6', 'matplotlib.pyplot'))
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("recipe", ["laser", "pulse"])
def test_experiment_recipes_accept_explicit_preparation_and_provenance(recipe):
    pytest.importorskip("qutip")
    from xscript.runtime.simulations import QutipConfig, QutipInitialState, RunProvenance

    config = QutipConfig(0, dt_s=1e-8, start_time_s=2e-8)
    provenance = RunProvenance(model="measured setup", details={"scan_point": 3})
    options = dict(initial_state=QutipInitialState("excited"), provenance=provenance)
    if recipe == "laser":
        result = run_laser_experiment(laser_experiment(), config, **options)
    else:
        drive = PulseSequence.ramsey(2*pi*1e6, 2e-6)
        result = run_pulse_experiment(TwoLevelSystem(rabi_rad_s=drive), config, **options)
    assert result.metadata["provenance"]["model"] == "measured setup"
    assert result.metadata["provenance"]["details"] == {"scan_point": 3}
    np.testing.assert_array_equal(result.hist_time, [config.start_time_s])
    np.testing.assert_array_equal(result.quantity_history["population_e"], [1])


@pytest.mark.parametrize("requested_factor", [0, 0.5, 2])
def test_pulse_config_is_preserved_and_only_maximum_step_is_capped(monkeypatch, requested_factor):
    import xscript.runtime.simulations as simulations

    drive = PulseSequence.ramsey(2*pi*1e6, 2e-6)
    bound = min(p.duration_s for p in drive.pulses) / 20
    original_options = {"max_step": bound * requested_factor, "atol": 1e-12}
    config = simulations.QutipConfig(30, dt_s=1e-8, start_time_s=1e-8,
                                    save_every=3, solver_options=original_options)
    # Intercept the family entry point to inspect the effective run configuration.
    monkeypatch.setattr(TwoLevelSystem, "adapt", lambda *args: object())
    monkeypatch.setattr(simulations, "qutip_run_sim", lambda config, *args, **kwargs: config)
    effective = run_pulse_experiment(TwoLevelSystem(rabi_rad_s=drive), config)
    assert effective == replace(config, solver_options={
        "max_step": bound * (requested_factor if requested_factor == 0.5 else 1), "atol": 1e-12,
    })
    assert config.solver_options == original_options
    assert config.solver_options is not original_options


def test_pulse_explicit_config_controls_observation_window():
    pytest.importorskip("qutip")
    from xscript.runtime.simulations import QutipConfig

    drive = PulseSequence.ramsey(2*pi*1e6, 2e-6)
    config = QutipConfig(30, dt_s=1e-8, start_time_s=1e-8, save_every=7)
    result = run_pulse_experiment(TwoLevelSystem(rabi_rad_s=drive), config)
    np.testing.assert_allclose(result.hist_time, config.start_time_s +
                               np.array([0, 7, 14, 21, 28, 30]) * config.dt_s)
    assert result.hist_time[-1] < drive.duration_s
    assert config.solver_options == {}


@pytest.mark.parametrize("shortcut", [{"num_steps": 20}, {"save_every": 2}])
def test_pulse_config_and_shortcuts_cannot_silently_conflict(shortcut):
    from xscript.runtime.simulations import QutipConfig

    drive = PulseSequence.ramsey(2*pi*1e6, 2e-6)
    with pytest.raises(ValueError, match="not both"):
        run_pulse_experiment(TwoLevelSystem(rabi_rad_s=drive),
                             QutipConfig(30, dt_s=1e-8), **shortcut)
