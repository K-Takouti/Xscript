"""Compatibility alias for xscript.runtime.execution.worker."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("xscript.runtime.execution.worker")
