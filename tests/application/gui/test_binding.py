"""Tree ownership is explicit, including aliases hidden behind read-only fields."""

from dataclasses import dataclass, field

import pytest

from xscript.application.gui.binding import BindingError, ModelBinding


@dataclass
class Component:
    value: float = 1.0


@dataclass
class Pair:
    first: Component
    second: Component


def test_shared_editable_components_are_rejected_with_both_paths():
    component = Component()
    with pytest.raises(BindingError, match="second: shared editable component.*first"):
        ModelBinding(Pair(component, component))


def test_equal_independent_components_remain_independently_editable():
    source = Pair(Component(), Component())
    snapshot = ModelBinding(source).snapshot({"first.value": "2"})
    assert snapshot.first.value == 2
    assert snapshot.second.value == 1
    assert source.first.value == source.second.value == 1


def test_readonly_path_cannot_hide_alias_to_an_editable_component():
    @dataclass
    class Setup:
        reference: Component = field(metadata={"readonly": True})
        editable: Component

    component = Component()
    with pytest.raises(BindingError, match="shared editable component"):
        ModelBinding(Setup(component, component))


def test_cycles_are_rejected_even_inside_readonly_containers():
    @dataclass
    class Setup:
        inputs: object

    container = {}
    container["again"] = container
    with pytest.raises(BindingError, match="cyclic component"):
        ModelBinding(Setup(container))


def test_shared_constant_references_are_allowed():
    @dataclass
    class Setup:
        first: Component = field(metadata={"readonly": True})
        second: Component = field(metadata={"readonly": True})

    value = Component()
    assert not ModelBinding(Setup(value, value)).parameters
