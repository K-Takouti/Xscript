"""Physical experiment compositions and explicit simulation recipes."""

from .pulses import run_pulse_experiment


def __getattr__(name):
    # Importing drive envelopes must not load other models or optional backends.
    from importlib import import_module
    modules = {
        "ExperimentDefinition": "definition", "ExperimentStage": "definition",
        "ExperimentRun": "workflow", "run_experiment": "workflow",
        "resume_experiment": "workflow", "rerun_experiment": "workflow",
        "compare_experiments": "workflow",
        "save_experiment_definition": "workflow_io", "load_experiment_definition": "workflow_io",
        "save_experiment_run": "workflow_io", "load_experiment_run": "workflow_io",
    }
    if name in modules:
        value = getattr(import_module(f".{modules[name]}", __name__), name)
        globals()[name] = value
        return value
    if name in {"LaserDrivenAtom", "default_laser_experiment", "run_laser_experiment"}:
        from . import laser_driven_atom
        value = getattr(laser_driven_atom, name)
        globals()[name] = value
        return value
    if name in {"run_two_level_experiment", "run_harmonic_experiment"}:
        from . import runs
        value = getattr(runs, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "LaserDrivenAtom", "default_laser_experiment", "run_laser_experiment",
    "run_pulse_experiment",
    "run_two_level_experiment", "run_harmonic_experiment",
    "ExperimentDefinition", "ExperimentStage", "ExperimentRun", "run_experiment",
    "resume_experiment", "rerun_experiment", "compare_experiments",
    "save_experiment_definition", "load_experiment_definition",
    "save_experiment_run", "load_experiment_run",
]
