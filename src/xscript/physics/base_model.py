"""Physical models, experiment builders and adapters, independent of any solver."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

ModelT = TypeVar("ModelT", bound="PhysicalModel")
OutputT = TypeVar("OutputT")


class PhysicalModel:
    """Base for user-defined physical models, including dataclass models.

    Subclasses choose their own parameters and mathematical relationships.
    An adapter translates a model into the inputs required by a particular
    consumer; no solver, dimensionality, or physical approximation is prescribed.
    """

    def adapt(self: ModelT, adapter: ModelAdapter[ModelT, OutputT]) -> OutputT:
        """Build the adapter's output from this model, without storing or caching it."""
        return adapter.adapt(self)


class ModelAdapter(ABC, Generic[ModelT, OutputT]):
    """Interface for translating a physical model into a consumer's input type."""

    @abstractmethod
    def adapt(self, model: ModelT) -> OutputT:
        """Build inputs from the supplied model without running a simulation."""
        raise NotImplementedError


class PhysicalExperiment(ABC, Generic[ModelT]):
    """Compose physical inputs into a model with explicit assumptions.

    Concrete experiments define their own inputs and construction steps.
    Building a model does not run a solver; preparation and numerical settings
    belong to the run recipe that consumes it.
    """

    @abstractmethod
    def build_model(self) -> ModelT:
        """Construct the physical model described by this experiment."""
        raise NotImplementedError


__all__ = ["PhysicalModel", "ModelAdapter", "PhysicalExperiment"]
