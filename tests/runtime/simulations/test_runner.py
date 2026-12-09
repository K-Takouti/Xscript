"""Observe complete checkpoint behavior independently of a numerical backend."""

import json
from dataclasses import dataclass

import numpy as np
import pytest

from xscript.runtime.simulations.core import (
    RecordingPolicy,
    SimulationConfig,
    SimulationRunner,
    SimulationState,
    quantity,
)


@dataclass
class Counter(SimulationState):
    value: int = 0


class Increment:
    def step(self, state, context):
        state.value += 1


def runner(policy=None, **options):
    return SimulationRunner(
        SimulationConfig(8, save_every=4), Increment(),
        quantities=[quantity("value", lambda state, context: state.value)],
        recording=policy, **options,
    )


@pytest.mark.parametrize("policy,expected", [
    (None, [0, 4, 8]),
    (RecordingPolicy(), [0, 8]),
    (RecordingPolicy(every=2, steps=(3, 6), condition=lambda s, c: c.step_number == 5),
     [0, 2, 3, 4, 5, 6, 8]),
    (RecordingPolicy(quantity="value", change=3), [0, 3, 6, 8]),
    (RecordingPolicy.at_times([0.3, 0.31, 0.35, 0.4], dt_s=0.1), [0, 3, 4, 8]),
])
def test_recording_criteria_and_policy_reuse(policy, expected):
    for _ in range(2):
        result = runner(policy).run(Counter())
        np.testing.assert_array_equal(result.step_history, expected)
        np.testing.assert_array_equal(result.quantity_history["value"], expected)


@pytest.mark.parametrize("cancel,reason", [(False, "stopped"), (True, "cancelled")])
def test_terminal_unscheduled_checkpoint_and_cancel_precedence(cancel, reason, tmp_path):
    state = Counter()
    progress = []
    result = runner(stop_conditions=[lambda s, c: s.value >= 3]).run(
        state, should_cancel=lambda: cancel and state.value >= 3,
        on_progress=progress.append, recording_directory=tmp_path / "history",
        checkpoint_interval=4,
    )
    assert result.finish_reason == progress[-1].finish_reason == reason
    assert result.steps_completed == progress[-1].steps_completed == 3
    np.testing.assert_array_equal(result.step_history, [0, 3])
    manifest = json.loads((tmp_path / "history" / "checkpoints.json").read_text())
    assert manifest["frames"] == 2  # Final partial batch is committed.


def test_initial_cancellation_retains_exactly_one_checkpoint():
    result = runner().run(Counter(), should_cancel=lambda: True)
    assert result.finish_reason == "cancelled"
    np.testing.assert_array_equal(result.step_history, [0])


def test_actions_invalidate_cached_quantities_before_recording_and_stopping():
    observed = quantity("value", lambda state, context: state.value)

    def action(state, context):
        assert observed.value(state, context) == state.value
        state.value += 10

    run = SimulationRunner(SimulationConfig(2, 1), Increment(), actions=[action],
                            quantities=[observed],
                            stop_conditions=[lambda s, c: observed.value(s, c) >= 20])
    np.testing.assert_array_equal(run.run(Counter()).quantity_history["value"], [0, 11, 22])


@pytest.mark.parametrize("interval", [0, -1, True, 1.5])
def test_invalid_public_disk_commit_interval(interval, tmp_path):
    directory = tmp_path / "invalid"
    with pytest.raises(ValueError, match="checkpoint_interval"):
        runner().run(Counter(), recording_directory=directory, checkpoint_interval=interval)
    assert not directory.exists()


@pytest.mark.parametrize("change, message", [
    ({"config": object()}, "SimulationConfig"),
    ({"stepper": object()}, "stepper"),
    ({"quantities": [object()]}, "SimulationQuantity"),
    ({"quantities": [quantity("value", None)]}, "quantity functions"),
    ({"actions": [None]}, "actions"),
    ({"stop_conditions": [None]}, "stop_conditions"),
])
def test_bad_extension_contracts_fail_before_creating_recordings(change, message, tmp_path):
    from dataclasses import replace

    directory = tmp_path / "invalid"
    with pytest.raises(TypeError, match=message):
        replace(runner(), **change).run(Counter(), recording_directory=directory)
    assert not directory.exists()


@pytest.mark.parametrize("callback", ["on_progress", "should_cancel"])
def test_bad_run_hooks_fail_before_creating_recordings(callback, tmp_path):
    directory = tmp_path / "invalid"
    with pytest.raises(TypeError, match=callback):
        runner().run(Counter(), recording_directory=directory, **{callback: 3})
    assert not directory.exists()


@pytest.mark.parametrize("family", ["verlet", "qutip"])
@pytest.mark.parametrize("policy", [None, RecordingPolicy(steps=(1, 3))])
def test_families_record_and_report_the_shared_effective_policy(family, policy):
    from xscript.runtime.simulations import (
        QutipConfig, QutipModel, VerletConfig, VerletInitialState, VerletModel,
        qutip_run_sim, verlet_run_sim,
    )

    if family == "verlet":
        run = verlet_run_sim
        config, model = VerletConfig(5, dt=0.1, save_every=2), VerletModel()
        initial = VerletInitialState([1], 0)
    else:
        qt = pytest.importorskip("qutip")
        run = qutip_run_sim
        config, model = QutipConfig(5, dt_s=0.1, save_every=2), QutipModel(qt.sigmaz())
        initial = qt.basis(2, 0)
    result = run(config, model, initial_state=initial, recording=policy)
    expected = [0, 2, 4, 5] if policy is None else [0, 1, 3, 5]
    np.testing.assert_array_equal(result.step_history, expected)
    metadata = result.metadata["recording"]
    assert metadata["every"] == (2 if policy is None else None)
    assert metadata["steps"] == ([] if policy is None else [1, 3])


@pytest.mark.parametrize("family", ["verlet", "qutip"])
def test_quantity_validation_happens_before_family_preparation(family, tmp_path):
    from xscript.runtime.simulations import (
        QutipConfig, QutipModel, VerletConfig, VerletModel, qutip_run_sim, verlet_run_sim,
    )

    run, config, model = (
        (verlet_run_sim, VerletConfig(1, dt=0.1), VerletModel()) if family == "verlet" else
        (qutip_run_sim, QutipConfig(1, dt_s=0.1), QutipModel(None))
    )
    # Invalid preparation and no quantum runtime are needed to report this common error.
    with pytest.raises(TypeError, match="SimulationQuantity"):
        run(config, model, initial_state=None, quantities=[object()],
            recording_directory=tmp_path / "unused")
    assert not (tmp_path / "unused").exists()
