"""Xscript application composition: initial objects and explicit run recipes.

Forms and signals come from model inspection. Only the choice of calculation,
preparation and plotted quantities belongs here. This module imports no Qt and
never runs calculations on import. Recipes return plain arrays and metadata.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite, pi
from numbers import Integral

from .binding import ExperimentSnapshot, ModelBinding, ModelDefinition, RunView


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
    num_steps: int = 1000
    save_every: int = 1

    def __post_init__(self):
        # Duration comes from the physical sequence, not a second UI time setting.
        RunSettings(num_steps=self.num_steps, save_every=self.save_every)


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
    from xscript.simulations import RunParameter, RunProvenance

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
        recipe=f"xscript.gui.recipes:{recipe}",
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


def run_two_level(job, snapshot: ExperimentSnapshot) -> RunView:
    from xscript.physics.models import two_level_qutip
    from xscript.simulations import QutipConfig, qutip_run_sim

    job.raise_if_cancelled()
    settings = snapshot.settings
    physical = snapshot.model
    provenance = _provenance(snapshot, "run_two_level")
    model = physical.adapt(two_level_qutip)
    result = qutip_run_sim(
        QutipConfig(
            num_steps=settings.num_steps, dt_s=settings.duration_s / settings.num_steps,
            save_every=settings.save_every, solver_options={"atol": 1e-10, "rtol": 1e-8},
        ),
        model, initial_state=model.states["ground"],
        record=["population_g", "population_e"],
        on_progress=job.report_progress, should_cancel=job.cancel_requested,
        provenance=provenance,
    )
    return _simulation_view(result, "Two-level populations", {
        "Ground": result.quantity_history["population_g"],
        "Excited": result.quantity_history["population_e"],
    }, "Population", settings)


def run_harmonic_trap(job, snapshot: ExperimentSnapshot) -> RunView:
    from xscript.physics.models import harmonic_trap_verlet
    from xscript.simulations import VerletConfig, verlet_run_sim

    job.raise_if_cancelled()
    settings = snapshot.settings
    physical = snapshot.model
    provenance = _provenance(snapshot, "run_harmonic_trap")
    result = verlet_run_sim(
        VerletConfig(
            num_steps=settings.num_steps, dt=settings.duration_s / settings.num_steps,
            num_points=1, save_every=settings.save_every,
        ),
        physical.adapt(harmonic_trap_verlet),
        position_fn=lambda index: physical.center_m + settings.initial_displacement_m,
        velocity_fn=lambda index: 0.0, record="position",
        on_progress=job.report_progress, should_cancel=job.cancel_requested,
        provenance=provenance,
    )
    return _simulation_view(result, "Harmonic-trap motion", {
        "Position": result.hist_position[:, 0, 0],
    }, "Position (m)", settings)


def run_tweezer_profile(job, snapshot: ExperimentSnapshot) -> RunView:
    import numpy as np
    from xscript.devices import DeviceLaserGaussianElliptical
    from xscript.simulations import SimulationProgress
    from xscript.simulations.recording import make_run_metadata

    job.raise_if_cancelled()
    settings = snapshot.settings
    coordinates = np.linspace(-settings.extent_m, settings.extent_m, settings.num_samples)
    axes = (coordinates, 0.0, 0.0) if isinstance(
        snapshot.model.laser, DeviceLaserGaussianElliptical
    ) else (coordinates, 0.0)
    potential = snapshot.model.trap_potential_alkali(
        axes, g_f=settings.g_f, m_f=settings.m_f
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
    from xscript.atoms import RB87
    from xscript.devices import DeviceLaserGaussian, DeviceOpticalTweezer
    from xscript.physics.models import HarmonicTrap, TwoLevelSystem
    from xscript.physics.pulses import PulseSequence
    from xscript.physics.experiments import default_laser_experiment

    two_level = TwoLevelSystem(rabi_rad_s=2*pi*1e6, decay_rate_s=0.2e6, dephasing_rate_s=0.1e6)
    trap = HarmonicTrap(mass_kg=RB87.mass_kg, omega_rad_s=2*pi*1e3)
    pulsed = TwoLevelSystem(rabi_rad_s=PulseSequence.ramsey(2*pi*1e6, 2e-6))

    return (
        ModelDefinition(
            "Two-level system",
            two_level, RunSettings(), run_two_level,
        ),
        ModelDefinition(
            "Harmonic trap", trap,
            MotionSettings(duration_s=0.005, num_steps=5000, save_every=10),
            run_harmonic_trap,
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
        ),
        ModelDefinition(
            "Laser-driven atom", default_laser_experiment(),
            RunSettings(duration_s=1e-6), run_laser_atom,
        ),
        ModelDefinition(
            "Ramsey pulses", pulsed,
            PulseRunSettings(), run_pulses,
        ),
    )


def run_laser_atom(job, snapshot):
    from xscript.physics.experiments import run_laser_experiment
    from xscript.simulations import QutipConfig

    job.raise_if_cancelled()
    settings = snapshot.settings
    result = run_laser_experiment(
        snapshot.model,
        QutipConfig(num_steps=settings.num_steps, dt_s=settings.duration_s / settings.num_steps,
                    save_every=settings.save_every),
        on_progress=job.report_progress, should_cancel=job.cancel_requested,
    )
    return _simulation_view(result, "Laser-driven populations", {
        "Ground": result.quantity_history["population_g"],
        "Excited": result.quantity_history["population_e"],
    }, "Population", settings)


def run_pulses(job, snapshot):
    from xscript.physics.experiments import run_pulse_experiment

    job.raise_if_cancelled()
    settings = snapshot.settings
    result = run_pulse_experiment(
        snapshot.model, num_steps=settings.num_steps,
        save_every=settings.save_every,
        on_progress=job.report_progress, should_cancel=job.cancel_requested,
    )
    return _simulation_view(result, "Pulse-driven populations", {
        "Ground": result.quantity_history["population_g"],
        "Excited": result.quantity_history["population_e"],
    }, "Population", settings)
