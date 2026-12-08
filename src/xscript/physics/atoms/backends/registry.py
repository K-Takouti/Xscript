from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from xscript.physics.atoms.models import Atom
    from xscript.physics.atoms.backends.base import AtomAlkaliBackend


# -------------------------------------------------- Backend Stuff
class BackendName(str, Enum):
    ARC = "arc"
    ANOTHER = "another_backend"

    __str__ = str.__str__
    __format__ = str.__format__


BackendFactory = Callable[[], "AtomAlkaliBackend"]

_backend_factories: dict[
    tuple[type[Atom], BackendName],
    BackendFactory,
] = {}


def register_backend(
    atom_type: type[Atom],
    backend: BackendName,
    factory: BackendFactory,
) -> None:
    key = (atom_type, backend)

    if key in _backend_factories:
        raise ValueError(
            f"{backend!r} is already registered for {atom_type.__name__}"
        )

    _backend_factories[key] = factory


def create_backend(
    atom_type: type[Atom],
    backend: BackendName,
) -> AtomAlkaliBackend:
    key = (atom_type, backend)

    if key not in _backend_factories and backend == BackendName.ARC:
        from xscript.physics.atoms.backends.arc import install_arc_bindings

        install_arc_bindings()

    try:
        factory = _backend_factories[key]
    except KeyError:
        raise ValueError(
            f"{backend!r} is not registered for {atom_type.__name__}"
        ) from None

    return factory()
