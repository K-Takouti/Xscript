"""Compatibility exports; implementation lives in xscript.application.gui."""

from importlib import import_module as _import_module

_target = _import_module("xscript.application.gui")
__all__ = getattr(_target, "__all__", [])


def __getattr__(name):
    return getattr(_target, name)


def __dir__():
    return dir(_target)
