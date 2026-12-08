"""Optional, Qt-free descriptions of modules and their declared connections.

Types supply reusable defaults; paths can describe a particular use of an object.
The renderer never imports domain classes or guesses physical data flow. Unknown
dataclasses still receive a complete editor using their fields and type name.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING, Mapping

if TYPE_CHECKING:
    from .binding import Parameter


class ModuleRole(Enum):
    COMPONENT = "Component"
    INSTRUMENT = "Instrument"
    SETUP = "Experimental setup"
    EXPERIMENT = "Experiment"
    MODEL = "Physical model"
    ATOM = "Atomic input"
    SEQUENCE = "Pulse sequence"
    PULSE = "Pulse"
    SETTINGS = "Run settings"


@dataclass(frozen=True)
class ModulePresentation:
    role: ModuleRole = ModuleRole.COMPONENT
    title: str = ""
    description: str = ""


@dataclass(frozen=True)
class ModuleConnection:
    """A documented relationship between module paths, not an execution edge."""

    source: str
    target: str
    label: str


def humanize(name: str) -> str:
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name).replace("_", " ")
    return words[:1].upper() + words[1:]


@dataclass(frozen=True)
class PresentationCatalog:
    by_type: Mapping[type, ModulePresentation] = field(default_factory=dict)
    by_path: Mapping[str, ModulePresentation] = field(default_factory=dict)
    connections: tuple[ModuleConnection, ...] = ()

    def describe(self, node: Parameter) -> ModulePresentation:
        presentation = self.by_path.get(node.path)
        if presentation is None:
            presentation = next(
                (self.by_type[cls] for cls in type(node.value).__mro__ if cls in self.by_type),
                ModulePresentation(),
            )
        title = presentation.title or (
            humanize(node.name) if node.kind == "sequence" else humanize(type(node.value).__name__)
        )
        if node.name.isdecimal():
            title = f"{title} {int(node.name) + 1}"
        return replace(presentation, title=title)

    def validate(self, modules: Mapping[str, Parameter]) -> None:
        paths = set(self.by_path)
        for connection in self.connections:
            paths.update((connection.source, connection.target))
        unknown = paths - modules.keys()
        if unknown:
            raise ValueError(f"Presentation refers to unknown module paths: {sorted(unknown)}")
