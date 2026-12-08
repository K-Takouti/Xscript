"""Compatibility alias for xscript.runtime.simulations.implementations.verlet."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.runtime.simulations.implementations.verlet")
