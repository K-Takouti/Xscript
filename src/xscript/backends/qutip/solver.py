"""Compatibility alias for xscript.runtime.backends.qutip.solver."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.runtime.backends.qutip.solver")
