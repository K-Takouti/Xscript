"""Presentation choices for the bundled examples, separate from generic widgets."""

from .presentation import ModulePresentation, ModuleRole, PresentationCatalog


def default_presentation() -> PresentationCatalog:
    from xscript.physics.atoms.models import Atom, AtomicLevel, AtomicLine, AtomicTransition
    from xscript.physics.devices import CoilAssembly, DeviceOpticalTweezer, MagneticFieldSource
    from xscript.physics.devices.laser import DeviceLaser
    from xscript.physics import PhysicalExperiment, PhysicalModel
    from xscript.physics.experiments import LaserDrivenAtom
    from xscript.physics.experiments.pulses import PulseSequence, SquarePulse
    from xscript.physics.models import HarmonicTrap, OpticalAttenuation, TwoLevelSystem

    return PresentationCatalog(
        by_type={
            PhysicalModel: ModulePresentation(
                ModuleRole.MODEL, description="Physical parameters and mathematical assumptions.",
            ),
            PhysicalExperiment: ModulePresentation(
                ModuleRole.EXPERIMENT, description="Compose physical inputs into a model.",
            ),
            DeviceLaser: ModulePresentation(
                ModuleRole.INSTRUMENT, "Laser",
                "Wavelength, power, polarization and beam geometry.",
            ),
            MagneticFieldSource: ModulePresentation(
                ModuleRole.INSTRUMENT, description="A source of magnetic field.",
            ),
            CoilAssembly: ModulePresentation(
                ModuleRole.SETUP, "Coil assembly", "Combine the fields from individual coils.",
            ),
            DeviceOpticalTweezer: ModulePresentation(
                ModuleRole.SETUP, "Optical tweezer",
                "An atom and a focused laser define the trapping potential.",
            ),
            Atom: ModulePresentation(
                ModuleRole.ATOM, description="Atomic species, reference data and property backend.",
            ),
            AtomicLevel: ModulePresentation(ModuleRole.ATOM, "Atomic level"),
            AtomicLine: ModulePresentation(ModuleRole.ATOM, "Atomic line"),
            AtomicTransition: ModulePresentation(
                ModuleRole.ATOM, "Atomic transition", "Initial and final levels and polarization.",
            ),
            LaserDrivenAtom: ModulePresentation(
                ModuleRole.EXPERIMENT, "Laser-driven atom",
                "Combine an atomic transition and an attenuated field into a two-level model.",
            ),
            TwoLevelSystem: ModulePresentation(
                ModuleRole.MODEL, "Two-level system",
                "Drive and detuning with optional population decay and pure dephasing.",
            ),
            HarmonicTrap: ModulePresentation(
                ModuleRole.MODEL, "Harmonic trap",
                "Classical motion in a one-dimensional quadratic potential.",
            ),
            OpticalAttenuation: ModulePresentation(
                ModuleRole.MODEL, "Optical attenuation",
                "Scale the field amplitude while preserving phase and polarization.",
            ),
            PulseSequence: ModulePresentation(
                ModuleRole.SEQUENCE, "Drive sequence",
                "Ordered, non-overlapping pulses on one physical drive channel.",
            ),
            SquarePulse: ModulePresentation(
                ModuleRole.PULSE, "Square pulse", "Start, duration, amplitude and phase.",
            ),
        },
        by_path={
            "settings": ModulePresentation(
                ModuleRole.SETTINGS, "Run settings",
                "Preparation, numerical sampling and recording choices for this calculation.",
            ),
        },
    )
