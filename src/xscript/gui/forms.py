"""Compatibility alias for xscript.application.gui.forms."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.application.gui.forms")
