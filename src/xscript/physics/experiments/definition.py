"""Portable, immutable experiment descriptions; no solver objects or callbacks."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from math import isfinite
from uuid import uuid4

from xscript.runtime.backends.qutip.checkpoints import QuantumRepresentation


def _encode(value):
    if isinstance(value, complex):
        if not (isfinite(value.real) and isfinite(value.imag)):
            raise ValueError("Complex values must be finite")
        return {"$complex": [value.real, value.imag]}
    if isinstance(value, dict):
        if any(not isinstance(key, str) or key == "$complex" for key in value):
            raise ValueError("Use string keys; '$complex' is reserved")
        return {key: _encode(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_encode(item) for item in value]
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and isfinite(value):
        return value
    raise TypeError("Descriptions require finite JSON values or complex numbers; no live objects")


def _decode(value):
    if isinstance(value, dict):
        if set(value) == {"$complex"}:
            return complex(*value["$complex"])
        return {key: _decode(item) for key, item in value.items()}
    return [_decode(item) for item in value] if isinstance(value, list) else value


def _pack(value):
    return json.dumps(_encode(value), sort_keys=True, separators=(",", ":"), allow_nan=False)


def _unpack(value):
    return _decode(json.loads(value))


def _label(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")


@dataclass(frozen=True, init=False)
class ExperimentStage:
    """One contiguous evolution interval; resources map local names to setup IDs.

    Overrides replace top-level fields of the referenced resource for this stage
    only. Inputs are explicit model controls. Conversion, when present, describes
    an isometric basis map with source representation, matrix, description and
    information_loss fields.
    """
    _document: str

    def __init__(self, step_id, model, duration_s, representation, *, inputs=None,
                 resources=None, overrides=None, num_steps=100, solver="auto",
                 solver_options=None, record=None, conversion=None):
        _label(step_id, "step_id")
        if model not in {"two_level", "laser_driven_atom", "matrix"}:
            raise ValueError("Supported models: two_level, laser_driven_atom, matrix")
        if isinstance(duration_s, bool) or not isinstance(duration_s, (int, float)) or not isfinite(duration_s) or duration_s <= 0:
            raise ValueError("duration_s must be finite and positive")
        if isinstance(num_steps, bool) or not isinstance(num_steps, int) or num_steps < 1:
            raise ValueError("num_steps must be a positive integer")
        if not isinstance(representation, QuantumRepresentation):
            raise TypeError("representation must be a QuantumRepresentation")
        if solver not in {"auto", "sesolve", "mesolve"}:
            raise ValueError("Unsupported solver")
        inputs, resources, overrides = inputs or {}, resources or {}, overrides or {}
        solver_options = solver_options or {}
        if not all(isinstance(item, dict) for item in (inputs, resources, overrides, solver_options)):
            raise TypeError("Inputs, resources, overrides and solver_options must be dictionaries")
        for alias, resource_id in resources.items():
            _label(alias, "resource alias")
            _label(resource_id, "resource identity")
        if set(overrides) - set(resources) or any(not isinstance(x, dict) for x in overrides.values()):
            raise ValueError("Overrides must be parameter dictionaries for declared resource aliases")
        if record is None:
            record = () if model == "matrix" else ("population_g", "population_e")
        record = (record,) if isinstance(record, str) else tuple(record)
        if len(set(record)) != len(record) or any(not isinstance(x, str) or not x for x in record):
            raise ValueError("Observable names must be distinct nonempty strings")
        if conversion is not None:
            if not isinstance(conversion, dict) or set(conversion) != {"source", "matrix", "description", "information_loss"}:
                raise ValueError("Conversion requires source, matrix, description and information_loss")
            conversion = {**conversion, "source": asdict(QuantumRepresentation(**conversion["source"]))}
            _label(conversion["description"], "conversion description")
            _label(conversion["information_loss"], "information_loss")
        object.__setattr__(self, "_document", _pack(dict(
            step_id=step_id, model=model, duration_s=duration_s,
            representation=asdict(representation), inputs=inputs, resources=resources,
            overrides=overrides, num_steps=num_steps, solver=solver,
            solver_options=solver_options, record=record, conversion=conversion,
        )))

    def to_dict(self):
        return _unpack(self._document)

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        data["representation"] = QuantumRepresentation(**data["representation"])
        return cls(**data)

    @property
    def step_id(self):
        return self.to_dict()["step_id"]

    @property
    def representation(self):
        return QuantumRepresentation(**self.to_dict()["representation"])


@dataclass(frozen=True, init=False)
class ExperimentDefinition:
    """Content-addressed revision with defensive-copy access to setup and stages."""
    _document: str
    experiment_id: str
    revision: str
    parent_revision: object

    def __init__(self, setup, stages, *, experiment_id=None, parent_revision=None):
        if not isinstance(setup, dict) or any(not isinstance(x, dict) for x in setup.values()):
            raise TypeError("Setup maps stable resource IDs to parameter dictionaries")
        for identity in setup:
            _label(identity, "resource identity")
        stages = tuple(stages)
        if not stages or any(not isinstance(x, ExperimentStage) for x in stages):
            raise ValueError("Supply at least one ExperimentStage")
        ids = [x.step_id for x in stages]
        if len(set(ids)) != len(ids):
            raise ValueError("Stage identities must be unique")
        for stage in stages:
            missing = set(stage.to_dict()["resources"].values()) - set(setup)
            if missing:
                raise ValueError(f"{stage.step_id}: missing resources {sorted(missing)}")
        experiment_id = str(uuid4()) if experiment_id is None else experiment_id
        _label(experiment_id, "experiment_id")
        if parent_revision is not None:
            _label(parent_revision, "parent_revision")
        document = _pack({"setup": setup, "stages": [x.to_dict() for x in stages]})
        object.__setattr__(self, "_document", document)
        object.__setattr__(self, "experiment_id", experiment_id)
        object.__setattr__(self, "revision", hashlib.sha256(document.encode()).hexdigest())
        object.__setattr__(self, "parent_revision", parent_revision)

    @property
    def setup(self):
        return _unpack(self._document)["setup"]

    @property
    def stages(self):
        return tuple(ExperimentStage.from_dict(x) for x in _unpack(self._document)["stages"])

    def resolved_resources(self, stage):
        data, setup = stage.to_dict(), self.setup
        return {alias: {**setup[identity], **data["overrides"].get(alias, {})}
                for alias, identity in data["resources"].items()}

    def revise(self, *, setup=None, stages=None):
        return ExperimentDefinition(self.setup if setup is None else setup,
                                    self.stages if stages is None else stages,
                                    experiment_id=self.experiment_id, parent_revision=self.revision)

    def to_dict(self):
        return dict(schema_version=1, experiment_id=self.experiment_id,
                    revision=self.revision, parent_revision=self.parent_revision,
                    **_unpack(self._document))

    @classmethod
    def from_dict(cls, data):
        if data.get("schema_version") != 1:
            raise ValueError("Unsupported experiment schema")
        result = cls(data["setup"], [ExperimentStage.from_dict(x) for x in data["stages"]],
                     experiment_id=data["experiment_id"], parent_revision=data["parent_revision"])
        if result.revision != data["revision"]:
            raise ValueError("Experiment revision does not match its contents")
        return result

    def affected_stages(self, candidate):
        """Return candidate stages invalidated by an edit and their dependents."""
        old, new = self.stages, candidate.stages
        if self.experiment_id != candidate.experiment_id:
            return tuple(x.step_id for x in new)
        for index, stage in enumerate(new):
            if index >= len(old) or old[index] != stage or _pack(self.resolved_resources(old[index])) != _pack(candidate.resolved_resources(stage)):
                return tuple(x.step_id for x in new[index:])
        return ()
