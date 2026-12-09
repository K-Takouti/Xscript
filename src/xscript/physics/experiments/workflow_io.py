"""Portable experiment bundles: definitions, physical checkpoints and observations."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile

from xscript.runtime.backends.qutip.checkpoints import load_checkpoint, save_checkpoint
from xscript.runtime.simulations import load_run, save_run
from .definition import ExperimentDefinition, _pack, _unpack
from .workflow import ExperimentRun


def _write_document(document, path):
    """Publish a new JSON document without replacing an existing file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".experiment-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(_pack(document))
        os.link(temporary, path)
    finally:
        os.unlink(temporary)
    return path


def save_experiment_definition(definition, path):
    return _write_document(definition.to_dict(), path)


def load_experiment_definition(path):
    return ExperimentDefinition.from_dict(_unpack(Path(path).read_text(encoding="utf-8")))


def _digest(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_experiment_run(run, directory):
    """Write a new bundle, publishing its manifest last; existing paths are refused.

    An interrupted write leaves a directory without a valid manifest. Such a
    partial bundle cannot be loaded and never replaces an existing saved run.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    files = [save_experiment_definition(run.definition, directory / "definition.json"),
             save_checkpoint(run.initial, directory / "initial.npz")]
    for index, (result, checkpoint) in enumerate(zip(run.results, run.checkpoints)):
        files.append(save_run(result, directory / f"observations-{index}.npz"))
        files.append(save_checkpoint(checkpoint, directory / f"state-{index}.npz"))
    _write_document({"schema_version": 1, "run_id": run.run_id,
                     "parent_run_id": run.parent_run_id, "reused_stages": run.reused_stages,
                     "stages": len(run.checkpoints),
                     "files": {path.name: _digest(path) for path in files}},
                    directory / "manifest.json")
    return directory


def load_experiment_run(directory):
    """Validate file hashes and restore data only; never import or execute saved code."""
    directory = Path(directory)
    manifest = _unpack((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1:
        raise ValueError("Unsupported experiment bundle schema")
    count = manifest["stages"]
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("Invalid stage count")
    names = {"definition.json", "initial.npz"}
    names.update(f"{prefix}-{i}.npz" for i in range(count) for prefix in ("observations", "state"))
    if set(manifest["files"]) != names:
        raise ValueError("Bundle contains an unexpected file manifest")
    for name in names:
        path = directory / name
        if path.is_symlink() or _digest(path) != manifest["files"][name]:
            raise ValueError(f"Bundle file failed integrity check: {name}")
    definition = load_experiment_definition(directory / "definition.json")
    if len(definition.stages) != count:
        raise ValueError("Stage count does not match definition")
    initial = load_checkpoint(directory / "initial.npz")
    results = [load_run(directory / f"observations-{i}.npz") for i in range(count)]
    checkpoints = [load_checkpoint(directory / f"state-{i}.npz") for i in range(count)]
    return ExperimentRun(definition, initial, results, checkpoints,
                         run_id=manifest["run_id"], parent_run_id=manifest["parent_run_id"],
                         reused_stages=manifest["reused_stages"])
