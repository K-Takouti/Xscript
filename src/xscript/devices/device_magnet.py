"""Compatibility alias for xscript.physics.devices.magnet."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.physics.devices.magnet")
