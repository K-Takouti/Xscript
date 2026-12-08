"""Toolkit-independent dataclass inspection, validated snapshots and UI contracts.

This module uses only the standard library. It inspects declared fields, never
calls properties or backends, and rebuilds objects through their constructors.
It can be used by a different frontend without importing PyQt or Xscript physics.
"""

from __future__ import annotations

import copy
import inspect
import math
import sys
from dataclasses import dataclass, field, fields, is_dataclass, replace
from enum import Enum
from numbers import Complex, Integral, Real
from typing import Callable, ClassVar, Literal, Mapping, Optional, get_args, get_origin, get_type_hints

from .presentation import PresentationCatalog


@dataclass(frozen=True)
class ExperimentSnapshot:
    model: object
    settings: object = None


@dataclass(frozen=True)
class ModelDefinition:
    """One independent model tab; runner(job_context, snapshot) is optional.

    Supply initialized objects, not guessed defaults. A runner must be importable
    by spawned processes and return RunView. Optional presentation metadata describes
    roles and connections without affecting snapshots. No widget/signal code is needed.
    """

    title: str
    model: object
    settings: object = None
    runner: Optional[Callable] = None
    description: str = ""
    presentation: PresentationCatalog = field(default_factory=PresentationCatalog)


@dataclass(frozen=True)
class RunView:
    """Plain display data, keeping native solvers/backend objects out of the GUI."""

    title: str
    x: object
    series: Mapping[str, object]
    x_label: str
    y_label: str
    summary: str
    fraction: float = 1.0
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Parameter:
    path: str
    name: str
    label: str
    kind: str
    value: object
    editable: bool
    optional: bool = False
    choices: tuple = ()
    children: tuple = ()
    description: str = ""
    unit: str = ""


class BindingError(ValueError):
    """An invalid input, with its path through the object hierarchy."""


def _validate_tree(value: object) -> None:
    """Reject editable aliases/cycles; class constants and private caches are excluded.

    A shared component needs an explicit reference model, which this tree editor
    does not implement. Equal but separately constructed components are allowed.
    """
    seen = {}
    ancestors = set()

    def visit(item, path, editable=True):
        dataclass_instance = is_dataclass(item) and not isinstance(item, type)
        if not dataclass_instance and not isinstance(item, (list, tuple, Mapping)):
            return
        identity = id(item)
        if identity in ancestors:
            raise BindingError(f"{path or 'request'}: cyclic component references are unsupported")
        # Immutable, read-only references may legitimately occur more than once
        # (atomic class constants, for example). Editable aliases are ambiguous.
        if dataclass_instance:
            previous = seen.get(identity)
            if previous is not None and (editable or previous[1]):
                raise BindingError(
                    f"{path or 'request'}: shared editable component also appears at "
                    f"{previous[0]}; use independent component values"
                )
            seen[identity] = (path or "request", editable)
        ancestors.add(identity)
        try:
            if dataclass_instance:
                for descriptor in fields(item):
                    if descriptor.name.startswith("_"):
                        continue
                    child_path = f"{path}.{descriptor.name}" if path else descriptor.name
                    visit(getattr(item, descriptor.name), child_path,
                          editable and descriptor.init
                          and not descriptor.metadata.get("readonly", False))
            elif isinstance(item, Mapping):
                for key, child in item.items():
                    visit(child, f"{path}.{key}", False)
            else:
                for index, child in enumerate(item):
                    visit(child, f"{path}.{index}", editable)
        finally:
            ancestors.remove(identity)

    visit(value, "")


def _label(name: str, metadata: Mapping) -> str:
    label = metadata.get("label", name.replace("_", " ").capitalize())
    unit = metadata.get("unit")
    return f"{label} ({unit})" if unit else label


def _annotations(cls: type) -> dict:
    """Resolve public annotations without requiring TYPE_CHECKING-only caches."""
    result = {}
    for base in reversed(cls.__mro__):
        declared = {
            name: hint for name, hint in getattr(base, "__annotations__", {}).items()
            if not name.startswith("_")
        }
        holder = type("PublicAnnotations", (), {"__annotations__": declared})
        try:
            declared = get_type_hints(holder, vars(sys.modules[base.__module__]), dict(vars(base)))
        except (NameError, TypeError):
            # Runtime values still describe initialized fields with unresolved hints.
            pass
        result.update(declared)
    return result


def _scalar_kind(value, hint):
    arguments = get_args(hint)
    optional = type(None) in arguments
    candidates = tuple(arg for arg in arguments if arg is not type(None)) or (hint,)
    if get_origin(hint) is Literal:
        return "choice", optional, arguments
    if len(candidates) == 1 and get_origin(candidates[0]) is Literal:
        return "choice", optional, get_args(candidates[0])
    enum_type = type(value) if isinstance(value, Enum) else next(
        (arg for arg in candidates if isinstance(arg, type) and issubclass(arg, Enum)), None
    )
    if enum_type is not None:
        return "choice", optional, tuple(enum_type)
    if callable(value):
        return "readonly", optional, ()
    if isinstance(value, bool) or value is None and bool in candidates:
        return "bool", optional, ()
    if complex in candidates or isinstance(value, Complex) and not isinstance(value, Real):
        return "complex", optional, ()
    if float in candidates or isinstance(value, Real) and not isinstance(value, Integral):
        return "float", optional, ()
    if isinstance(value, Integral) or value is None and int in candidates:
        return "int", optional, ()
    if isinstance(value, str) or value is None and str in candidates:
        return "str", optional, ()
    return "readonly", optional, ()


def _describe(value, name, path, hint=object, metadata=None, editable=True, ancestors=()):
    metadata = metadata or {}
    label = _label(name, metadata)
    description = str(metadata.get("description", path))
    if is_dataclass(value) and not isinstance(value, type) and id(value) not in ancestors:
        children = []
        hints = _annotations(type(value))
        ancestry = (*ancestors, id(value))
        for item in fields(value):
            if item.name.startswith("_"):
                continue
            child_path = f"{path}.{item.name}" if path else item.name
            children.append(_describe(
                getattr(value, item.name), item.name, child_path,
                hints.get(item.name, item.type), item.metadata,
                editable and item.init and not item.metadata.get("readonly", False), ancestry,
            ))
        # Declared class constants (such as atomic mass) are visible but not inputs.
        for constant, annotation in hints.items():
            if get_origin(annotation) is not ClassVar:
                continue
            constant_value = inspect.getattr_static(type(value), constant, None)
            if callable(constant_value) or isinstance(constant_value, property):
                continue
            child_path = f"{path}.{constant}" if path else constant
            children.append(_describe(
                constant_value, constant, child_path, get_args(annotation)[0],
                editable=False, ancestors=ancestry,
            ))
        return Parameter(
            path, name, f"{label} · {type(value).__name__}", "group", value,
            editable, children=tuple(children), description=description,
        )
    if isinstance(value, (tuple, list)) and all(is_dataclass(item) for item in value):
        children = tuple(
            _describe(item, str(index), f"{path}.{index}",
                      editable=editable, ancestors=(*ancestors, id(value)))
            for index, item in enumerate(value)
        )
        return Parameter(path, name, label, "sequence", value, editable, children=children)
    kind, optional, choices = _scalar_kind(value, hint)
    return Parameter(
        path, name, label, kind, value, editable and kind != "readonly",
        optional, choices, description=description, unit=str(metadata.get("unit", "")),
    )


def _parse(parameter: Parameter, raw):
    try:
        if raw is None and parameter.optional:
            return None
        if parameter.kind == "choice":
            if raw not in parameter.choices:
                raise ValueError("choose one of the declared values")
            return raw
        if parameter.kind == "bool":
            if not isinstance(raw, bool):
                raise ValueError("expected a Boolean value")
            return raw
        if parameter.kind == "str":
            return str(raw)
        converter = {"int": int, "float": float, "complex": complex}[parameter.kind]
        # int('1.5') must fail rather than truncating a numeric input.
        value = converter(str(raw))
        components = (value.real, value.imag) if isinstance(value, complex) else (value,)
        if not all(math.isfinite(part) for part in components):
            raise ValueError("expected a finite number")
        return value
    except (ValueError, TypeError, OverflowError) as error:
        raise BindingError(f"{parameter.path}: {error}") from error


class ModelBinding:
    """Reflect an initialized dataclass and rebuild validated, independent snapshots.

    Scalar fields use their native model units. Nested dataclasses become groups;
    enums/literals become choices; optional scalars can be unset. Public ClassVar
    values and non-init fields are read-only. Properties/private caches are not
    inspected. Callables, arrays and mappings are read-only. Shared editable
    dataclasses and cycles are rejected rather than silently duplicating inputs.
    """

    def __init__(self, value: object, title: str = "Parameters") -> None:
        if not is_dataclass(value) or isinstance(value, type):
            raise TypeError("ModelBinding requires an initialized dataclass instance")
        _validate_tree(value)
        self.root = _describe(value, title, "")
        self.parameters = {}

        def collect(node):
            if node.kind in ("group", "sequence"):
                for child in node.children:
                    collect(child)
            elif node.editable:
                self.parameters[node.path] = node

        collect(self.root)

    def snapshot(self, values: Mapping[str, object]) -> object:
        unknown = set(values) - self.parameters.keys()
        if unknown:
            raise BindingError(f"Unknown or read-only input paths: {sorted(unknown)}")

        def build(node):
            if not node.editable:
                return copy.deepcopy(node.value)
            if node.kind == "sequence":
                return type(node.value)(build(child) for child in node.children)
            if node.kind != "group":
                if node.path in values:
                    return _parse(node, values[node.path])
                return copy.deepcopy(node.value)
            constructor_fields = {item.name for item in fields(node.value) if item.init}
            updates = {
                child.name: build(child) for child in node.children
                if child.name in constructor_fields
            }
            try:
                return replace(node.value, **updates)
            except (TypeError, ValueError) as error:
                location = node.path or type(node.value).__name__
                raise BindingError(f"{location}: {error}") from error

        return build(self.root)


def display_value(parameter: Parameter) -> str:
    value = parameter.value
    if value is None:
        return ""
    if parameter.kind == "float":
        return repr(float(value))
    if parameter.kind == "complex":
        return str(complex(value))
    if callable(value):
        return f"Callable: {getattr(value, '__qualname__', type(value).__name__)}"
    text = str(value)
    return text if len(text) <= 120 else text[:117] + "…"
