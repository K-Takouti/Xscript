"""Fresh-interpreter checks of dependency boundaries and historical imports."""

import subprocess
import sys

import pytest


@pytest.mark.parametrize("script", [
    """
from xscript.physics.models import OpticalAttenuation
assert OpticalAttenuation(0.5).power_transmission == 0.5
assert not any(n.startswith('xscript.simulations') or n.startswith('xscript.backends.qutip')
               for n in sys.modules)
""",
    """
from xscript.simulations.core import SimulationRunner
from xscript.simulations import load_run
assert not any(n.startswith('xscript.simulations.implementations.') for n in sys.modules)
""",
    """
from xscript.physics.models import HarmonicTrap
assert not any(n.startswith('xscript.backends.qutip') or
               n == 'xscript.simulations.implementations.qutip' for n in sys.modules)
""",
    """
import pickle
from xscript.simulations import VerletConfig, QutipConfig
from xscript.simulations.verlet import VerletConfig as OldVerlet
from xscript.simulations.qutip import QutipConfig as OldQutip
from xscript.simulations.base_simulation import SimulationConfig
from xscript.simulations.recording import RecordingPolicy
assert OldVerlet is VerletConfig and OldQutip is QutipConfig
assert pickle.loads(b'cxscript.simulations.verlet\\nVerletConfig\\n.') is VerletConfig
assert pickle.loads(b'cxscript.simulations.qutip\\nQutipConfig\\n.') is QutipConfig
""",
])
def test_import_boundaries(script):
    result = subprocess.run([sys.executable, "-c", "import sys\n" + script + "\n"
        "assert not any(n in sys.modules for n in ('qutip', 'arc', 'PyQt6', 'matplotlib.pyplot'))"],
        capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
