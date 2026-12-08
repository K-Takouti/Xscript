"""Frontend descriptions stay independent of physics and preserve external models."""

import subprocess
import sys
from dataclasses import dataclass

import pytest

from xscript.application.gui.binding import ExperimentSnapshot, ModelBinding
from xscript.application.gui.presentation import (
    ModuleConnection, ModulePresentation, ModuleRole, PresentationCatalog,
)


@dataclass
class CustomSource:
    strength: float = 1.0

    @property
    def calculated(self):
        raise AssertionError("Presentation must not evaluate properties")


@dataclass
class SpecializedSource(CustomSource):
    width: float = 2.0


def test_catalog_uses_base_type_defaults_and_path_override_without_touching_values():
    binding = ModelBinding(ExperimentSnapshot(SpecializedSource()))
    node = binding.root.children[0]
    catalog = PresentationCatalog(by_type={
        CustomSource: ModulePresentation(ModuleRole.INSTRUMENT, "Custom source"),
    })
    assert catalog.describe(node).role is ModuleRole.INSTRUMENT
    overridden = PresentationCatalog(
        by_type=catalog.by_type,
        by_path={"model": ModulePresentation(ModuleRole.SETUP, "Source assembly")},
    )
    assert overridden.describe(node).title == "Source assembly"
    assert PresentationCatalog().describe(node).title == "Specialized Source"
    assert binding.snapshot({"model.strength": "3.5"}).model.strength == 3.5


def test_declared_connections_must_reference_existing_modules():
    binding = ModelBinding(ExperimentSnapshot(CustomSource()))
    catalog = PresentationCatalog(connections=(
        ModuleConnection("model", "missing", "field"),
    ))
    with pytest.raises(ValueError, match="missing"):
        catalog.validate({"model": binding.root.children[0]})


def test_blueprints_and_pulse_imports_remain_lightweight_and_legacy_paths_work():
    script = """
import pickle
import sys
from xscript.physics import PhysicalModel
from xscript.physics.experiments.pulses import SquarePulse, PulseSequence, run_pulse_experiment
from xscript.physics.pulses import SquarePulse as OldPulse
from xscript.physics.experiments.pulse_sequence import run_pulse_experiment as old_run
assert OldPulse is SquarePulse
assert old_run is run_pulse_experiment
# A historical pickle resolves through the old module path.
assert pickle.loads(b'cxscript.physics.pulses\\nSquarePulse\\n.') is SquarePulse
assert not any(name in sys.modules for name in ('numpy', 'qutip', 'arc', 'PyQt6'))
import xscript.application.gui.catalog
from xscript.application.gui.recipes import default_models
assert len(default_models()) == 5
assert not any(name in sys.modules for name in ('qutip', 'arc', 'PyQt6', 'matplotlib.pyplot'))
"""
    result = subprocess.run([sys.executable, "-c", script], capture_output=True,
                            text=True, timeout=10)
    assert result.returncode == 0, result.stderr
