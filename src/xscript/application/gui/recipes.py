"""Xscript application composition: initial objects and explicit run recipes.

Forms and signals come from model inspection. Only the choice of calculation,
preparation and plotted quantities belongs here. This module imports no Qt and
never runs calculations on import. Recipes return plain arrays and metadata.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from math import isfinite, pi
from numbers import Integral

from .binding import ExperimentSnapshot, ModelBinding, ModelDefinition, RunView
from .presentation import ModuleConnection, ModulePresentation, ModuleRole


@dataclass(frozen=True)
class RunSettings:
    duration_s: float = field(default=5e-6, metadata={"unit": "s", "label": "Duration"})
    num_steps: int = field(default=1000, metadata={"label": "Observation intervals"})
    save_every: int = field(default=1, metadata={"label": "Save every N intervals"})

    def __post_init__(self):
        if not isfinite(self.duration_s) or self.duration_s <= 0:
            raise ValueError("duration_s must be finite and positive")
        for name in ("num_steps", "save_every"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, Integral) or value < 1:
                raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True)
class MotionSettings(RunSettings):
    initial_displacement_m: float = field(default=0.5e-6, metadata={"unit": "m"})

    def __post_init__(self):
        super().__post_init__()
        if not isfinite(self.initial_displacement_m):
            raise ValueError("initial_displacement_m must be finite")


@dataclass(frozen=True)
class PulseRunSettings:
    num_steps: int = field(default=1000, metadata={"label": "Observation intervals"})
    save_every: int = field(default=1, metadata={"label": "Save every N intervals"})
    steps_per_pulse: int = field(default=20, metadata={
        "label": "Minimum integration steps per shortest pulse",
        "description": "Caps the solver step at the shortest pulse duration divided by this value.",
    })

    def __post_init__(self):
        # Duration comes from the physical sequence, not a second UI time setting.
        RunSettings(num_steps=self.num_steps, save_every=self.save_every)
        if (isinstance(self.steps_per_pulse, bool)
                or not isinstance(self.steps_per_pulse, Integral) or self.steps_per_pulse < 1):
            raise ValueError("steps_per_pulse must be a positive integer")


@dataclass(frozen=True)
class ProfileSettings:
    extent_m: float = field(default=5e-6, metadata={"unit": "m"})
    num_samples: int = 501
    g_f: float = 0.0
    m_f: float = 0.0

    def __post_init__(self):
        if not isfinite(self.extent_m) or self.extent_m <= 0:
            raise ValueError("extent_m must be finite and positive")
        if isinstance(self.num_samples, bool) or not isinstance(self.num_samples, Integral):
            raise ValueError("num_samples must be an integer")
        if self.num_samples < 2:
            raise ValueError("num_samples must be at least 2")
        if not isfinite(self.g_f) or not isfinite(self.m_f):
            raise ValueError("g_f and m_f must be finite")


def _provenance(snapshot, recipe):
    from xscript.runtime.simulations import RunParameter, RunProvenance

    parameters = {}

    def collect(node):
        if node.kind in ("group", "sequence"):
            parameters[f"{node.path or 'request'}.type"] = RunParameter(
                f"{type(node.value).__module__}.{type(node.value).__qualname__}",
                "class", "model declaration",
            )
            for child in node.children:
                collect(child)
        else:
            parameters[node.path] = RunParameter(
                node.value, node.unit or "native model units",
                "GUI input" if node.editable else "model declaration",
            )

    collect(ModelBinding(snapshot).root)
    return RunProvenance(
        model=type(snapshot.model).__name__, parameters=parameters,
        recipe=f"xscript.application.gui.recipes:{recipe}",
    )


def _simulation_view(result, title, series, y_label, settings):
    return RunView(
        title=title,
        x=result.hist_time,
        series=series,
        x_label="Time (s)", y_label=y_label,
        summary=f"{result.finish_reason.capitalize()} — {result.hist_time.size:,} saved samples.",
        fraction=result.steps_completed / settings.num_steps,
        metadata=result.metadata,
    )


def _population_view(result, title, settings):
    return _simulation_view(result, title, {
        "Ground": result.quantity_history["population_g"],
        "Excited": result.quantity_history["population_e"],
    }, "Population", settings)


def run_two_level(job, snapshot: ExperimentSnapshot) -> RunView:
    from xscript.physics.experiments import run_two_level_experiment
    from xscript.runtime.simulations import QutipConfig

    job.raise_if_cancelled()
    settings = snapshot.settings
    physical = snapshot.model
    provenance = _provenance(snapshot, "run_two_level")
    result = run_two_level_experiment(
        physical,
        QutipConfig(
            num_steps=settings.num_steps, dt_s=settings.duration_s / settings.num_steps,
            save_every=settings.save_every, solver_options={"atol": 1e-10, "rtol": 1e-8},
        ),
        on_progress=job.report_progress, should_cancel=job.cancel_requested,
        provenance=provenance,
    )
    return _population_view(result, "Two-level populations", settings)


def run_harmonic_trap(job, snapshot: ExperimentSnapshot) -> RunView:
    from xscript.physics.experiments import run_harmonic_experiment
    from xscript.runtime.simulations import VerletConfig, VerletInitialState

    job.raise_if_cancelled()
    settings = snapshot.settings
    physical = snapshot.model
    provenance = _provenance(snapshot, "run_harmonic_trap")
    result = run_harmonic_experiment(
        physical,
        VerletConfig(
            num_steps=settings.num_steps, dt=settings.duration_s / settings.num_steps,
            num_points=1, save_every=settings.save_every,
        ),
        initial_state=VerletInitialState(
            positions=[physical.center_m + settings.initial_displacement_m], velocities=0.0,
        ),
        record="position",
        on_progress=job.report_progress, should_cancel=job.cancel_requested,
        provenance=provenance,
    )
    return _simulation_view(result, "Harmonic-trap motion", {
        "Position": result.hist_position[:, 0, 0],
    }, "Position (m)", settings)


def run_tweezer_profile(job, snapshot: ExperimentSnapshot) -> RunView:
    import numpy as np
    from xscript.runtime.simulations import SimulationProgress, make_run_metadata

    job.raise_if_cancelled()
    settings = snapshot.settings
    coordinates = np.linspace(-settings.extent_m, settings.extent_m, settings.num_samples)
    potential = snapshot.model.trap_potential_cartesian_j(
        (coordinates, 0.0, 0.0), g_f=settings.g_f, m_f=settings.m_f
    )
    job.raise_if_cancelled()
    job.report_progress(SimulationProgress(1, 1, "completed"))
    return RunView(
        title="Optical-tweezer potential", x=coordinates, series={"Potential": potential},
        x_label="Transverse position (m)", y_label="Potential (J)",
        summary=f"Completed — {settings.num_samples:,} profile samples.",
        metadata=make_run_metadata(
            settings, backend={"name": "xscript", "calculation": "alkali trap potential"},
            preparation={}, provenance=_provenance(snapshot, "run_tweezer_profile"),
        ),
    )


def default_models() -> tuple[ModelDefinition, ...]:
    """The launcher chooses available examples; the UI has no model-specific branches."""
    from xscript.physics.atoms import RB87
    from xscript.physics.devices import DeviceLaserGaussian, DeviceOpticalTweezer
    from xscript.physics.models import HarmonicTrap, TwoLevelSystem
    from xscript.physics.experiments.pulses import PulseSequence
    from xscript.physics.experiments import default_laser_experiment

    from .catalog import default_presentation

    presentation = default_presentation()

    two_level = TwoLevelSystem(rabi_rad_s=2*pi*1e6, decay_rate_s=0.2e6, dephasing_rate_s=0.1e6)
    trap = HarmonicTrap(mass_kg=RB87.mass_kg, omega_rad_s=2*pi*1e3)
    pulsed = TwoLevelSystem(rabi_rad_s=PulseSequence.ramsey(2*pi*1e6, 2e-6))

    return (
        ModelDefinition(
            "Two-level system",
            two_level, RunSettings(), run_two_level,
            description="Explore driven populations in a two-level physical model.",
            presentation=presentation,
        ),
        ModelDefinition(
            "Harmonic trap", trap,
            MotionSettings(duration_s=0.005, num_steps=5000, save_every=10),
            run_harmonic_trap,
            description="Set the trap and initial displacement, then follow the classical motion.",
            presentation=presentation,
        ),
        ModelDefinition(
            "Optical tweezer",
            DeviceOpticalTweezer(
                atom=RB87(),
                laser=DeviceLaserGaussian(
                    name="Trap laser", wavelength_nm=1064.0, power_mw=10.0,
                    waist_um=1.0, polarization=0,
                ),
            ),
            ProfileSettings(), run_tweezer_profile,
            description="Inspect the atom and laser that make up an optical trapping setup.",
            presentation=replace(presentation, connections=(
                ModuleConnection("model.atom", "model", "atomic response"),
                ModuleConnection("model.laser", "model", "trapping light"),
            )),
        ),
        ModelDefinition(
            "Laser-driven atom", default_laser_experiment(),
            RunSettings(duration_s=1e-6), run_laser_atom,
            description="Trace how a laser field and an atomic transition build a two-level model.",
            presentation=replace(presentation, connections=(
                ModuleConnection("model.laser", "model.attenuation", "electric field (V/m)"),
                ModuleConnection("model.attenuation", "model", "transmitted field (V/m)"),
                ModuleConnection("model.atom", "model", "atomic properties"),
                ModuleConnection("model.transition", "model", "selected transition"),
            )),
        ),
        ModelDefinition(
            "Ramsey pulses", pulsed,
            PulseRunSettings(), run_pulses,
            description="Two physical pulses separated by free evolution drive the same model.",
            presentation=replace(
                presentation,
                by_path={**presentation.by_path,
                         "model.rabi_rad_s.pulses": ModulePresentation(
                             ModuleRole.SEQUENCE, "Ordered pulses",
                             "Edit each pulse in sequence order. Times are in seconds.",
                         )},
                connections=(ModuleConnection("model.rabi_rad_s", "model", "Rabi drive (rad/s)"),),
            ),
        ),
    )


def run_laser_atom(job, snapshot):
    from xscript.physics.experiments import run_laser_experiment
    from xscript.runtime.simulations import QutipConfig

    job.raise_if_cancelled()
    settings = snapshot.settings
    result = run_laser_experiment(
        snapshot.model,
        QutipConfig(num_steps=settings.num_steps, dt_s=settings.duration_s / settings.num_steps,
                    save_every=settings.save_every),
        on_progress=job.report_progress, should_cancel=job.cancel_requested,
    )
    return _population_view(result, "Laser-driven populations", settings)


def run_pulses(job, snapshot):
    from xscript.physics.experiments import run_pulse_experiment

    job.raise_if_cancelled()
    settings = snapshot.settings
    result = run_pulse_experiment(
        snapshot.model, num_steps=settings.num_steps,
        save_every=settings.save_every, steps_per_pulse=settings.steps_per_pulse,
        on_progress=job.report_progress, should_cancel=job.cancel_requested,
    )
    return _population_view(result, "Pulse-driven populations", settings)
