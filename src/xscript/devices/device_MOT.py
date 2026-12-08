"""Compatibility alias for xscript.physics.devices.mot."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.physics.devices.mot")
