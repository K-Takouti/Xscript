"""Fresh-interpreter checks of dependency boundaries and canonical exports."""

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
from xscript.runtime.simulations.implementations.verlet import VerletConfig as ConcreteVerlet
from xscript.runtime.simulations.implementations.qutip import QutipConfig as ConcreteQutip
assert ConcreteVerlet is VerletConfig and ConcreteQutip is QutipConfig
config = VerletConfig(3, dt=0.1)
assert pickle.loads(pickle.dumps(config)) == config
""",
])
def test_import_boundaries(script):
    result = subprocess.run([sys.executable, "-c", "import sys\n" + script + "\n"
        "assert not any(n in sys.modules for n in ('qutip', 'arc', 'PyQt6', 'matplotlib.pyplot'))"],
        capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
