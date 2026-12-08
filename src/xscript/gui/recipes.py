"""Compatibility alias for xscript.application.gui.recipes."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.application.gui.recipes")
