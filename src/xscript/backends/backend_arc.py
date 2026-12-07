"""Compatibility imports; ARC integration now lives in ``backends.arc``."""

from .arc import BackendArc, install_arc_bindings

__all__ = ["BackendArc", "install_arc_bindings"]
