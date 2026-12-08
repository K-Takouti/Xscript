"""Compatibility module; new imports use simulations.implementations.qutip."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module(".implementations.qutip", __package__)
