"""Regression and failure tests for simulation recording.

Run from the root of the project containing the xscript package:
    python -m pytest -q tests/runtime/simulations/test_recording.py
"""

import json
import numpy as np
import pytest

from xscript.runtime.simulations import (
    RunParameter, RunProvenance, SimulationArchive,
    load_run, make_run_metadata, save_run,
)
from xscript.runtime.simulations.recorder import _HistoryRecorder

@pytest.mark.parametrize("directory", [None, "disk"])
def test_recording_growth_and_dtype_promotion(tmp_path, directory):
    root = None if directory is None else tmp_path / directory
    recorder = _HistoryRecorder(0, root, max_capacity=4)
    recorder.append(0, {"a": 1, "vector": np.array([1, 2])})
    recorder.append(2, {"a": 2.5, "vector": np.array([3, 4])})
    recorder.append(4, {"a": 3 + 2j, "vector": np.array([5, 6])})
    steps, quantities = recorder.finish()

    np.testing.assert_array_equal(steps, [0, 2, 4])
    np.testing.assert_array_equal(quantities["a"], [1, 2.5, 3 + 2j])
    np.testing.assert_array_equal(quantities["vector"], [[1, 2], [3, 4], [5, 6]])
    assert np.iscomplexobj(quantities["a"])
    if root is not None:
        manifest = json.loads((root / "checkpoints.json").read_text())
        assert manifest["frames"] == 3
        np.testing.assert_array_equal(
            np.load(root / manifest["quantities"]["a"])[:manifest["frames"]],
            [1, 2.5, 3 + 2j],
        )


def test_checkpoint_interval_and_explicit_flush(tmp_path):
    root = tmp_path / "checkpoints"
    recorder = _HistoryRecorder(1, root, max_capacity=8, checkpoint_interval=3)
    recorder.append(0, {"energy": 1.0})
    assert not (root / "checkpoints.json").exists()
    recorder.append(1, {"energy": 2.0})
    recorder.flush()
    assert json.loads((root / "checkpoints.json").read_text())["frames"] == 2
    recorder.append(2, {"energy": 3.0})
    assert json.loads((root / "checkpoints.json").read_text())["frames"] == 3
    recorder.append(3, {"energy": 4.0})
    assert json.loads((root / "checkpoints.json").read_text())["frames"] == 3
    recorder.finish()
    assert json.loads((root / "checkpoints.json").read_text())["frames"] == 4


def test_buffer_update_failure_keeps_previous_checkpoint_readable(tmp_path, monkeypatch):
    import xscript.runtime.simulations.recorder as recorder_module

    root = tmp_path / "checkpoint-fault"
    recorder = _HistoryRecorder(1, root, max_capacity=4)
    recorder.append(0, {"energy": 1})
    committed = json.loads((root / "checkpoints.json").read_text())
    old_steps_file = root / committed["steps"]
    old_energy_file = root / committed["quantities"]["energy"]

    original_replace = recorder_module.os.replace

    def fail_manifest_replace(src, dst):
        if str(dst).endswith("checkpoints.json"):
            raise OSError("simulated manifest failure")
        return original_replace(src, dst)

    monkeypatch.setattr(recorder_module.os, "replace", fail_manifest_replace)
    with pytest.raises(OSError, match="simulated manifest failure"):
        recorder.append(1, {"energy": 1.5})  # forces growth + dtype promotion

    assert json.loads((root / "checkpoints.json").read_text()) == committed
    np.testing.assert_array_equal(np.load(old_steps_file)[:1], [0])
    np.testing.assert_array_equal(np.load(old_energy_file)[:1], [1])
    monkeypatch.setattr(recorder_module.os, "replace", original_replace)
    recorder.flush()
    new_manifest = json.loads((root / "checkpoints.json").read_text())
    assert new_manifest["frames"] == 2
    np.testing.assert_array_equal(
        np.load(root / new_manifest["quantities"]["energy"])[:2], [1, 1.5]
    )


def test_recorder_invalid_frames_and_limits(tmp_path):
    with pytest.raises(ValueError):
        _HistoryRecorder(-1, None)
    with pytest.raises(ValueError):
        _HistoryRecorder(2, None, max_capacity=1)
    with pytest.raises(ValueError):
        _HistoryRecorder(1, None, checkpoint_interval=0)

    recorder = _HistoryRecorder(1, None)
    recorder.append(0, {"position": [1, 2]})
    with pytest.raises(ValueError, match="changed shape"):
        recorder.append(1, {"position": [1]})
    with pytest.raises(RuntimeError, match="limit"):
        recorder.append(1, {"position": [3, 4]})

    disk = tmp_path / "exclusive"
    _HistoryRecorder(1, disk)
    with pytest.raises(FileExistsError):
        _HistoryRecorder(1, disk)


def test_disk_recording_survives_many_buffer_replacements(tmp_path):
    root = tmp_path / "growing"
    recorder = _HistoryRecorder(1, root, max_capacity=1024, checkpoint_interval=100)
    for step in range(600):
        recorder.append(step, {"energy": float(step)})
    steps, quantities = recorder.finish()
    np.testing.assert_array_equal(steps, np.arange(600))
    np.testing.assert_array_equal(quantities["energy"], np.arange(600))
    manifest = json.loads((root / "checkpoints.json").read_text())
    assert manifest["frames"] == 600
    assert {path.name for path in root.iterdir()} == {
        "checkpoints.json", manifest["steps"], *manifest["quantities"].values(),
    }


def sample_archive():
    return SimulationArchive(
        step_history=np.array([0, 4]),
        hist_time=np.array([0.0, 0.1]),
        quantity_history={"amplitude": np.array([1 + 1j, 2 - 1j])},
        steps_completed=4,
        finish_reason="completed",
        metadata={"backend": {"state": np.array([[1., 2.], [3., 4.]])}, "tags": ["test"]},
    )


def test_save_load_roundtrip_with_metadata_arrays(tmp_path):
    path = save_run(sample_archive(), tmp_path / "output")
    loaded = load_run(path)
    assert path.suffix == ".npz"
    np.testing.assert_array_equal(loaded.step_history, [0, 4])
    np.testing.assert_array_equal(loaded.hist_time, [0.0, 0.1])
    np.testing.assert_array_equal(loaded.quantity_history["amplitude"], [1 + 1j, 2 - 1j])
    np.testing.assert_array_equal(loaded.metadata["backend"]["state"], [[1, 2], [3, 4]])
    assert loaded.finish_reason == "completed"
    assert loaded.metadata["tags"] == ["test"]
    with pytest.raises(FileExistsError):
        save_run(sample_archive(), path)
    save_run(sample_archive(), path, overwrite=True)
    assert load_run(path).steps_completed == 4


@pytest.mark.parametrize("edit,error", [
    (lambda value: setattr(value, "hist_time", np.array([0.])), "different lengths"),
    (lambda value: value.quantity_history.update({"bad": np.array([1])}), "recorded frames"),
    (lambda value: setattr(value, "step_history", np.zeros((2, 1))), "one-dimensional"),
    (lambda value: value.quantity_history.update({"bad": np.array(["a", "b"])}), "numerical"),
    (lambda value: setattr(value, "finish_reason", "invalid"), "finish_reason"),
    (lambda value: setattr(value, "steps_completed", -1), "steps_completed"),
])
def test_invalid_archives_are_rejected(tmp_path, edit, error):
    data = sample_archive()
    edit(data)
    with pytest.raises((ValueError, TypeError), match=error):
        save_run(data, tmp_path / "invalid.npz")
    assert not (tmp_path / "invalid.npz").exists()


def test_existing_archive_is_unmodified_on_serialization_failure(tmp_path):
    path = save_run(sample_archive(), tmp_path / "result.npz")
    before = path.read_bytes()
    data = sample_archive()
    data.metadata["unsupported"] = object()
    with pytest.raises(TypeError):
        save_run(data, path, overwrite=True)
    assert path.read_bytes() == before
    assert not list(tmp_path.glob(".xscript-*.npz"))


def test_provenance_snapshots_are_independent():
    array = np.array([1, 2])
    params = RunProvenance(
        model="two_level", parameters={"omega": RunParameter(3.0, "Hz", "measurement")},
        details={"weights": array},
    )
    metadata = make_run_metadata(
        {"steps": 100}, backend={"solver": "test"}, preparation={}, provenance=params,
    )
    array[0] = 100
    np.testing.assert_array_equal(metadata["provenance"]["details"]["weights"], [1, 2])
    assert metadata["provenance"]["parameters"]["omega"]["unit"] == "Hz"


def test_archive_selection_does_not_read_unselected_members(tmp_path, monkeypatch):
    from zipfile import ZipFile

    data = sample_archive()
    data.quantity_history["unselected"] = np.zeros((2, 100))
    path = save_run(data, tmp_path / "selection.npz")
    opened = []
    original = ZipFile.open

    def track(self, name, *args, **kwargs):
        opened.append(name)
        return original(self, name, *args, **kwargs)

    monkeypatch.setattr(ZipFile, "open", track)
    loaded = load_run(path, quantities="amplitude")
    assert set(loaded.quantity_history) == {"amplitude"}
    assert "quantity_1.npy" not in opened
    assert load_run(path, quantities=()).quantity_history == {}
    with pytest.raises(ValueError, match="Unknown archived quantities"):
        load_run(path, quantities=["missing"])


def test_archive_can_be_streamed_to_readonly_memory_maps(tmp_path):
    data = sample_archive()
    path = save_run(data, tmp_path / "mapped.npz")
    directory = tmp_path / "mapped"
    loaded = load_run(path, mmap_directory=directory)
    for array in (loaded.step_history, loaded.hist_time, loaded.quantity_history["amplitude"],
                  loaded.metadata["backend"]["state"]):
        assert isinstance(array, np.memmap)
        assert not array.flags.writeable
    np.testing.assert_array_equal(loaded.quantity_history["amplitude"],
                                  data.quantity_history["amplitude"])
    # Arrays remain usable after the ZIP reader is closed.
    assert loaded.metadata["backend"]["state"][1, 1] == 4
    with pytest.raises(FileExistsError):
        load_run(path, mmap_directory=directory)


def test_public_simulations_forward_commit_cadence_and_capture_it(tmp_path, monkeypatch):
    from xscript.runtime.simulations import VerletConfig, VerletModel, verlet_run_sim

    frames = []
    original = _HistoryRecorder.flush

    def track(self):
        frames.append(self.count)
        original(self)

    monkeypatch.setattr(_HistoryRecorder, "flush", track)
    result = verlet_run_sim(
        VerletConfig(5, num_points=1, dt=0.1, save_every=1), VerletModel(),
        position_fn=lambda i: 0.0, velocity_fn=lambda i: 1.0,
        recording_directory=tmp_path / "run", checkpoint_interval=4,
    )
    assert frames == [4, 6]
    assert result.metadata["storage"] == {"mode": "disk", "checkpoint_interval": 4}


def test_quantum_recipe_forwards_recording_storage_options(tmp_path):
    pytest.importorskip("qutip")
    from xscript.physics.models import TwoLevelSystem
    from xscript.physics.experiments import run_two_level_experiment
    from xscript.runtime.simulations import QutipConfig

    result = run_two_level_experiment(
        TwoLevelSystem(1.0), QutipConfig(5, dt_s=0.1),
        record="population_e", recording_directory=tmp_path / "quantum", checkpoint_interval=4,
    )
    assert isinstance(result.quantity_history["population_e"], np.memmap)
    assert result.metadata["storage"]["checkpoint_interval"] == 4
    manifest = json.loads((tmp_path / "quantum" / "checkpoints.json").read_text())
    assert manifest["frames"] == 6
