"""Compatibility alias for xscript.physics.units."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.physics.units")
