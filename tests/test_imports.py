"""Fresh-interpreter checks of dependency boundaries and historical imports."""

import subprocess
import sys

import pytest


@pytest.mark.parametrize("script", [
    """
from xscript.physics.models import OpticalAttenuation
assert OpticalAttenuation(0.5).power_transmission == 0.5
assert not any(n.startswith('xscript.runtime.simulations') or n.startswith('xscript.runtime.backends.qutip')
               for n in sys.modules)
""",
    """
from xscript.runtime.simulations.core import SimulationRunner
from xscript.runtime.simulations import load_run
assert not any(n.startswith('xscript.runtime.simulations.implementations.') for n in sys.modules)
""",
    """
from xscript.physics.models import HarmonicTrap
assert not any(n.startswith('xscript.runtime.backends.qutip') or
               n == 'xscript.runtime.simulations.implementations.qutip' for n in sys.modules)
""",
    """
import pickle
from xscript.runtime.simulations import VerletConfig, QutipConfig
from xscript.runtime.simulations.verlet import VerletConfig as OldVerlet
from xscript.runtime.simulations.qutip import QutipConfig as OldQutip
from xscript.runtime.simulations.base_simulation import SimulationConfig
from xscript.runtime.simulations.recording import RecordingPolicy
assert OldVerlet is VerletConfig and OldQutip is QutipConfig
assert pickle.loads(b'cxscript.runtime.simulations.verlet\\nVerletConfig\\n.') is VerletConfig
assert pickle.loads(b'cxscript.runtime.simulations.qutip\\nQutipConfig\\n.') is QutipConfig
""",
])
def test_import_boundaries(script):
    result = subprocess.run([sys.executable, "-c", "import sys\n" + script + "\n"
        "assert not any(n in sys.modules for n in ('qutip', 'arc', 'PyQt6', 'matplotlib.pyplot'))"],
        capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
