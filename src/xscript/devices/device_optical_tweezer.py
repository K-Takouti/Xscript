"""Compatibility alias for xscript.physics.devices.optical_tweezer."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.physics.devices.optical_tweezer")
