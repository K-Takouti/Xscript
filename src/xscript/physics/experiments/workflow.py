"""Sequential quantum experiments on the existing runtime, independent of any GUI."""
from __future__ import annotations

from copy import deepcopy
from concurrent.futures import CancelledError
from dataclasses import dataclass
import hashlib
from uuid import uuid4

import numpy as np

from xscript.runtime.backends.qutip.checkpoints import (
    QuantumCheckpoint, QuantumRepresentation, StateConversion,
)
from xscript.runtime.simulations import QutipConfig, RunProvenance, SimulationProgress, qutip_run_sim
from xscript.runtime.simulations.provenance import attach_physical_provenance, snapshot_physical_provenance
from .definition import ExperimentDefinition, _pack
from .stage_models import build_stage_model


def _same_state(left, right):
    return (left.representation == right.representation and left.time_s == right.time_s
            and left.state.dims == right.state.dims
            and np.array_equal(left.state.full(), right.state.full()))


def _state_fingerprint(state):
    digest = hashlib.sha256(_pack({"dims": state.dims, "type": state.type}).encode())
    digest.update(np.asarray(state.full(), dtype="<c16").tobytes(order="C"))
    return digest.hexdigest()


def _preparation_matches(preparation, state):
    if (preparation.get("captured") is not True or preparation.get("dims") != state.dims
            or preparation.get("type") != state.type):
        return False
    stored = preparation.get("state")
    if isinstance(stored, dict):
        from scipy.sparse import csr_matrix
        if stored.get("format") != "csr" or stored.get("shape") != list(state.shape):
            return False
        stored = csr_matrix((stored["data"], stored["indices"], stored["indptr"]),
                            shape=tuple(stored["shape"])).toarray()
    return np.array_equal(stored, state.full())


@dataclass(frozen=True, init=False)
class ExperimentRun:
    """Saved revision, physical checkpoints and observations; access returns copies."""
    definition: ExperimentDefinition
    initial: QuantumCheckpoint
    run_id: str
    parent_run_id: object
    reused_stages: int
    _results: tuple
    _checkpoints: tuple

    def __init__(self, definition, initial, results, checkpoints, *, run_id=None,
                 parent_run_id=None, reused_stages=0):
        if not isinstance(definition, ExperimentDefinition) or not isinstance(initial, QuantumCheckpoint):
            raise TypeError("Supply a definition and an initial physical checkpoint")
        results, checkpoints = tuple(results), tuple(checkpoints)
        if len(results) != len(checkpoints) or len(results) != len(definition.stages):
            raise ValueError("A completed run requires one result and checkpoint per stage")
        if isinstance(reused_stages, bool) or not isinstance(reused_stages, int) or not 0 <= reused_stages <= len(results):
            raise ValueError("Invalid reused stage count")
        run_id = str(uuid4()) if run_id is None else run_id
        if not isinstance(run_id, str) or not run_id or (parent_run_id is not None and (not isinstance(parent_run_id, str) or not parent_run_id)):
            raise ValueError("Run identities must be nonempty strings")
        if reused_stages and parent_run_id is None:
            raise ValueError("A reused prefix requires a parent run identity")
        incoming = initial
        for index, (stage, result, checkpoint) in enumerate(zip(definition.stages, results, checkpoints)):
            data = stage.to_dict()
            prepared = _transfer(incoming, stage)
            if not _preparation_matches(result.metadata.get("preparation", {}), prepared.state):
                raise ValueError("Recorded preparation does not match the incoming physical checkpoint")
            if not isinstance(checkpoint, QuantumCheckpoint) or checkpoint.representation != stage.representation:
                raise ValueError("Checkpoint representation does not match its stage")
            expected_end = incoming.time_s + data["duration_s"]
            expected_times = incoming.time_s + np.arange(data["num_steps"] + 1) * (data["duration_s"] / data["num_steps"])
            if (result.finish_reason != "completed" or result.steps_completed != data["num_steps"]
                    or result.hist_time.shape != expected_times.shape
                    or not np.allclose(result.hist_time, expected_times, atol=1e-14, rtol=1e-12)
                    or not np.isclose(checkpoint.time_s, expected_end, atol=1e-14, rtol=1e-12)):
                raise ValueError("Observation times or physical checkpoint do not complete the declared stage")
            if set(result.quantity_history) != set(data["record"]):
                raise ValueError("Recorded observables do not match the stage definition")
            if not np.array_equal(result.step_history, np.arange(data["num_steps"] + 1)):
                raise ValueError("Observation indices do not match the stage schedule")
            for values in result.quantity_history.values():
                if values.shape[0] != len(expected_times) or not np.isfinite(values).all():
                    raise ValueError("Observations must be finite and match the stage schedule")
            metadata = checkpoint.metadata
            if metadata.get("experiment_id") != definition.experiment_id or metadata.get("step_id") != stage.step_id:
                raise ValueError("Checkpoint identity does not match its experiment stage")
            if index >= reused_stages and (metadata.get("revision") != definition.revision or metadata.get("run_id") != run_id):
                raise ValueError("Checkpoint belongs to another run or revision")
            if result.metadata.get("workflow_boundary", {}).get("state_sha256") != _state_fingerprint(checkpoint.state):
                raise ValueError("Physical checkpoint does not match the recorded boundary state")
            if hasattr(result, "final_state") and (
                result.final_state.time_s != checkpoint.time_s or
                _state_fingerprint(result.final_state.physical_state) != _state_fingerprint(checkpoint.state)
            ):
                raise ValueError("Live final state does not match the physical checkpoint")
            details = result.metadata.get("provenance", {}).get("details", {})
            expected_details = snapshot_physical_provenance(RunProvenance(
                model="stage", details={"stage": data,
                                        "resolved_resources": definition.resolved_resources(stage)},
            ))["details"]
            if (details.get("experiment_id") != definition.experiment_id
                    or details.get("revision") != metadata.get("revision")
                    or details.get("run_id") != metadata.get("run_id")
                    or _pack(details.get("stage")) != _pack(expected_details["stage"])
                    or _pack(details.get("resolved_resources")) != _pack(expected_details["resolved_resources"])):
                raise ValueError("Observation provenance does not match the checkpoint and stage")
            incoming = checkpoint
        object.__setattr__(self, "definition", definition)
        object.__setattr__(self, "initial", initial)
        object.__setattr__(self, "run_id", run_id)
        object.__setattr__(self, "parent_run_id", parent_run_id)
        object.__setattr__(self, "reused_stages", reused_stages)
        object.__setattr__(self, "_results", deepcopy(results))
        object.__setattr__(self, "_checkpoints", checkpoints)

    @property
    def results(self):
        return deepcopy(self._results)

    @property
    def checkpoints(self):
        return self._checkpoints

    def stale_stages(self, candidate, *, initial=None):
        if initial is not None and not _same_state(initial, self.initial):
            return tuple(stage.step_id for stage in candidate.stages)
        return self.definition.affected_stages(candidate)


def _transfer(checkpoint, stage):
    conversion = stage.to_dict()["conversion"]
    target = stage.representation
    if conversion is None:
        if checkpoint.representation != target:
            raise ValueError(f"{stage.step_id}: representation changed without an explicit conversion")
        return checkpoint
    source = QuantumRepresentation(**conversion["source"])
    if source != checkpoint.representation:
        raise ValueError("Conversion source basis, frame or subsystem identity does not match the checkpoint")
    from xscript.runtime.backends.qutip.solver import _require_qutip
    qt = _require_qutip()
    matrix = np.asarray(conversion["matrix"], dtype=complex)
    source_size = int(np.prod(checkpoint.representation.dimensions))
    target_size = int(np.prod(target.dimensions))
    if matrix.shape != (target_size, source_size) or not np.isfinite(matrix).all():
        raise ValueError("Conversion matrix must match source and target dimensions")
    if not np.allclose(matrix.conj().T @ matrix, np.eye(source_size), atol=1e-10, rtol=0):
        raise ValueError("Portable conversions must be isometric; lossy reductions are unsupported")
    operator = qt.Qobj(matrix, dims=[list(target.dimensions), list(checkpoint.representation.dimensions)])

    def transform(state):
        return operator * state if state.isket else operator * state * operator.dag()

    return StateConversion(checkpoint.representation, target, transform,
                           conversion["description"], conversion["information_loss"]).apply(checkpoint)


def _execute(definition, initial, *, prefix=None, count=0, parent_run_id=None,
             on_progress=None, should_cancel=None):
    if not isinstance(definition, ExperimentDefinition) or not isinstance(initial, QuantumCheckpoint):
        raise TypeError("Supply an ExperimentDefinition and QuantumCheckpoint")
    results = [] if prefix is None else list(prefix.results[:count])
    checkpoints = [] if prefix is None else list(prefix.checkpoints[:count])
    checkpoint = initial if not checkpoints else checkpoints[-1]
    run_id = str(uuid4())
    total = sum(stage.to_dict()["num_steps"] for stage in definition.stages)
    completed = sum(stage.to_dict()["num_steps"] for stage in definition.stages[:count])
    for stage in definition.stages[count:]:
        if should_cancel is not None and should_cancel():
            raise CancelledError("Experiment cancelled before the next stage")
        checkpoint = _transfer(checkpoint, stage)
        data = stage.to_dict()
        resolved = definition.resolved_resources(stage)
        physical, model, options = build_stage_model(stage, resolved, checkpoint.time_s)
        config = QutipConfig(data["num_steps"], dt_s=data["duration_s"] / data["num_steps"],
                             start_time_s=checkpoint.time_s, solver=data["solver"],
                             solver_options=options)
        provenance = RunProvenance(
            model=type(physical).__name__, recipe="xscript.physics.experiments:run_experiment",
            details={"experiment_id": definition.experiment_id, "revision": definition.revision,
                     "run_id": run_id, "stage": data, "resolved_resources": resolved,
                     "effective_model": physical, "assumptions": "fixed Hilbert space; Markovian"},
        )
        captured = snapshot_physical_provenance(provenance)
        def report(progress):
            if on_progress is not None:
                on_progress(SimulationProgress(completed + progress.steps_completed, total))

        result = qutip_run_sim(config, model, initial_state=checkpoint.state,
                               record=data["record"], provenance=provenance,
                               on_progress=report if on_progress is not None else None,
                               should_cancel=should_cancel)
        attach_physical_provenance(result, captured)
        if result.finish_reason == "cancelled":
            raise CancelledError("Experiment cancelled; earlier saved runs are unchanged")
        if result.finish_reason != "completed":
            raise RuntimeError(f"{stage.step_id}: incomplete evolution cannot supply a stage boundary")
        checkpoint = QuantumCheckpoint(
            result.final_state.physical_state, result.final_state.time_s, stage.representation,
            metadata={**checkpoint.metadata, "experiment_id": definition.experiment_id,
                      "revision": definition.revision, "run_id": run_id, "step_id": stage.step_id},
        )
        result.metadata["workflow_boundary"] = {"state_sha256": _state_fingerprint(checkpoint.state)}
        results.append(result)
        checkpoints.append(checkpoint)
        completed += data["num_steps"]
    if on_progress is not None:
        on_progress(SimulationProgress(total, total, "completed"))
    return ExperimentRun(definition, initial, results, checkpoints, run_id=run_id,
                         parent_run_id=parent_run_id, reused_stages=count)


def run_experiment(definition, initial, *, parent_run_id=None,
                   on_progress=None, should_cancel=None):
    """Run contiguous stages; controls use absolute time except declared local pulses.

    Physical checkpoint state is the sole preparation passed to the next stage.
    No hidden stochastic memory, motion, automatic basis changes, or overlapping
    stage intervals are supported. Numerical settings cannot override stage time.
    """
    return _execute(definition, initial, parent_run_id=parent_run_id,
                    on_progress=on_progress, should_cancel=should_cancel)


def resume_experiment(reference, candidate, *, after_step,
                      on_progress=None, should_cancel=None):
    """Reuse a verified unchanged prefix and continue the candidate from its checkpoint."""
    old_ids = [x.step_id for x in reference.definition.stages]
    if after_step not in old_ids:
        raise ValueError("Unknown checkpoint stage")
    count = old_ids.index(after_step) + 1
    new_ids = [x.step_id for x in candidate.stages]
    if candidate.experiment_id != reference.definition.experiment_id or new_ids[:count] != old_ids[:count]:
        raise ValueError("Checkpoint prefix does not belong to this experiment")
    if set(reference.stale_stages(candidate)).intersection(new_ids[:count]):
        raise ValueError("An upstream dependency changed; recompute before reusing this checkpoint")
    if len(new_ids) < count:
        raise ValueError("Candidate does not contain the checkpoint prefix")
    return _execute(candidate, reference.initial, prefix=reference, count=count,
                    parent_run_id=reference.run_id, on_progress=on_progress,
                    should_cancel=should_cancel)


def rerun_experiment(reference):
    """Re-execute a captured definition and initial physical state as a new run.

    Package versions are captured by each result; this is reproducible input
    reconstruction, not a promise of bitwise identity between software versions.
    """
    return run_experiment(reference.definition, reference.initial, parent_run_id=reference.run_id)


def _differences(left, right, path=""):
    if isinstance(left, dict) and isinstance(right, dict):
        differences = []
        for key in sorted(set(left) | set(right)):
            child = f"{path}.{key}" if path else key
            if key not in left or key not in right:
                differences.append({"path": child, "reference": left.get(key),
                                    "candidate": right.get(key), "change": "added" if key not in left else "removed"})
            else:
                differences.extend(_differences(left[key], right[key], child))
        return differences
    if _pack(left) == _pack(right):
        return []
    return [{"path": path, "reference": left, "candidate": right, "change": "modified"}]


def compare_experiments(reference, candidate, *, step_id, observables=None, allow_different_inputs=False):
    """Compare declared common observables on identical grids; never interpolate silently.

    Matching names cannot establish physical equivalence: the caller declares
    equivalence by requesting observables. Representation changes require an
    explicit observable name mapping, e.g. {'population_e': 'upper_population'}.
    """
    ref_ids = [x.step_id for x in reference.definition.stages]
    new_ids = [x.step_id for x in candidate.definition.stages]
    i, j = ref_ids.index(step_id), new_ids.index(step_id)
    initial_equal = _same_state(reference.initial, candidate.initial)
    left_input = _transfer(reference.initial if i == 0 else reference.checkpoints[i-1], reference.definition.stages[i])
    right_input = _transfer(candidate.initial if j == 0 else candidate.checkpoints[j-1], candidate.definition.stages[j])
    stage_input_equal = _same_state(left_input, right_input)
    if (not initial_equal or not stage_input_equal) and not allow_different_inputs:
        raise ValueError("Initial or stage input states differ; explicitly allow a comparison with changed inputs")
    a, b = reference.results[i], candidate.results[j]
    if a.hist_time.shape != b.hist_time.shape or not np.array_equal(a.hist_time, b.hist_time):
        raise ValueError("Comparison requires identical absolute observation times")
    same_representation = reference.definition.stages[i].representation == candidate.definition.stages[j].representation
    if not same_representation and not isinstance(observables, dict):
        raise ValueError("Different representations require an explicit observable name mapping")
    if observables is None:
        left_stage, right_stage = reference.definition.stages[i], candidate.definition.stages[j]
        if left_stage.to_dict()["model"] == "matrix" or right_stage.to_dict()["model"] == "matrix":
            raise ValueError("Matrix models require explicit observable selection or mapping")
        names = sorted(set(a.quantity_history) & set(b.quantity_history))
        mapping = {name: name for name in names}
    elif isinstance(observables, dict):
        mapping = dict(observables)
    else:
        mapping = {name: name for name in observables}
    if not mapping:
        raise ValueError("No common observables selected")
    values = {}
    for name, other in mapping.items():
        av, bv = a.quantity_history[name], b.quantity_history[other]
        if av.shape != bv.shape:
            raise ValueError(f"Observable shapes differ: {name}, {other}")
        values[name] = {"candidate_name": other, "reference": av.copy(), "candidate": bv.copy(),
                        "difference": bv - av, "max_abs_difference": float(np.max(np.abs(bv - av)))}
    return {"reference_run_id": reference.run_id, "candidate_run_id": candidate.run_id,
            "step_id": step_id, "initial_state_equal": initial_equal,
            "stage_input_equal": stage_input_equal, "time_s": a.hist_time.copy(),
            "changes": _differences(reference.definition.to_dict(), candidate.definition.to_dict()),
            "observables": values}
