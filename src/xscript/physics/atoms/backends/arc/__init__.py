"""ARC atomic calculations; the external ARC package is loaded when needed."""

from .backend import BackendArc, install_arc_bindings

__all__ = ["BackendArc", "install_arc_bindings"]
