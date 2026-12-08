"""Compatibility alias for xscript.physics.atoms.backends.arc.backend."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.physics.atoms.backends.arc.backend")
