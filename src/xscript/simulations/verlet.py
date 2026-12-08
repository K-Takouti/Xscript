"""Compatibility module; new imports use simulations.implementations.verlet."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module(".implementations.verlet", __package__)
