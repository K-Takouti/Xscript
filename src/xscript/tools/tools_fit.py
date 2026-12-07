from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Callable, Iterator, Optional, Union

import numpy as np
from scipy.optimize import curve_fit

from xscript.tools.tools_func import (
    func_gaussian,
    func_lorentzian,
    func_sine,
    func_cosine,
)



################################################### ###################################################
#                                            Fit Important                                            #
################################################### ###################################################

@dataclass(frozen=True)
class FitResult:
    """Result of a model fit."""

    x: np.ndarray
    y: np.ndarray
    func: Callable
    parameters: np.ndarray
    covariance: np.ndarray
    uncertainties: np.ndarray
    y_fit: np.ndarray
    parameter_names: tuple[str, ...]

    @property
    def errors(self) -> np.ndarray:
        """Alias for one-standard-deviation parameter uncertainties."""
        return self.uncertainties

    @property
    def params(self) -> dict[str, float]:
        """Best-fit parameters keyed by model-function parameter names."""
        return dict(zip(self.parameter_names, self.parameters))

    @property
    def residuals(self) -> np.ndarray:
        """Data minus fitted model."""
        return self.y - self.y_fit

    @property
    def rss(self) -> float:
        """Residual sum of squares."""
        return float(np.sum(self.residuals**2))

    @property
    def rms(self) -> float:
        """Root-mean-square residual."""
        return float(np.sqrt(np.mean(self.residuals**2)))

    def __getitem__(self, key: Union[str, int, slice]):
        """Access a fitted parameter by name, index, or slice."""
        if isinstance(key, str):
            try:
                index = self.parameter_names.index(key)
            except ValueError as exc:
                available = ", ".join(self.parameter_names)
                raise KeyError(
                    f"Unknown parameter {key!r}. "
                    f"Available parameters: {available}"
                ) from exc

            return self.parameters[index]

        return self.parameters[key]

    def __iter__(self) -> Iterator[np.ndarray]:
        """Preserve legacy tuple unpacking."""
        yield self.parameters
        yield self.uncertainties
        yield self.y_fit


def _fit_parameter_names(
    func: Callable,
    number_parameters: int,
) -> tuple[str, ...]:
    """Infer fitted parameter names from a model function signature."""

    signature = inspect.signature(func)
    parameters = list(signature.parameters.values())

    if not parameters:
        raise ValueError(
            "Fit model must accept x as its first argument."
        )

    model_parameters = parameters[1:]

    names: list[str] = []
    variadic_name: Optional[str] = None

    for parameter in model_parameters:

        if parameter.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ):
            names.append(parameter.name)

        elif parameter.kind is inspect.Parameter.VAR_POSITIONAL:
            variadic_name = parameter.name
            break

    if len(names) > number_parameters:
        return tuple(names[:number_parameters])

    missing = number_parameters - len(names)

    if missing > 0:
        prefix = variadic_name or "parameter"

        names.extend(
            f"{prefix}_{index}"
            for index in range(missing)
        )

    return tuple(names)


def fit_model(
    x: np.ndarray,
    y: np.ndarray,
    func: Callable,
    initial_parameters,
    *args,
    **kwargs,
) -> FitResult:
    """Fit an arbitrary model to x-y data.

    Additional positional and keyword arguments are forwarded to
    scipy.optimize.curve_fit.

    Examples include:
        bounds
        sigma
        absolute_sigma
        method
        loss
        maxfev
        max_nfev
    """

    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)

    parameters, covariance = curve_fit(
        func,
        x,
        y,
        p0=initial_parameters,
        *args,
        **kwargs,
    )

    uncertainties = np.sqrt(
        np.diag(covariance)
    )

    y_fit = np.asarray(
        func(x, *parameters),
        dtype=float,
    )

    parameter_names = _fit_parameter_names(
        func,
        len(parameters),
    )

    return FitResult(
        x=x,
        y=y,
        func=func,
        parameters=parameters,
        covariance=covariance,
        uncertainties=uncertainties,
        y_fit=y_fit,
        parameter_names=parameter_names,
    )



def fit_sine(
    x: np.ndarray,
    y: np.ndarray,
    initial_parameters,
    *args,
    **kwargs,
) -> FitResult:
    """Fit a sine model.

    Named parameters:
        amplitude
        frequency
        phase
        offset
    """

    return fit_model(
        x,
        y,
        func=func_sine,
        initial_parameters=initial_parameters,
        *args,
        **kwargs,
    )


def fit_cosine(
    x: np.ndarray,
    y: np.ndarray,
    initial_parameters,
    *args,
    **kwargs,
) -> FitResult:
    """Fit a cosine model.

    Named parameters:
        amplitude
        frequency
        phase
        offset
    """

    return fit_model(
        x,
        y,
        func=func_cosine,
        initial_parameters=initial_parameters,
        *args,
        **kwargs,
    )

################################################### ###################################################
#                                            Fit Functions                                            #
################################################### ###################################################

def fit_lorentzian(
    x: np.ndarray,
    y: np.ndarray,
    initial_parameters,
    *args,
    **kwargs,
) -> FitResult:
    """Fit a Lorentzian model.

    Named parameters:
        amplitude
        center
        gamma
        offset
    """

    return fit_model(
        x,
        y,
        func=func_lorentzian,
        initial_parameters=initial_parameters,
        *args,
        **kwargs,
    )


def fit_gaussian(
    x: np.ndarray,
    y: np.ndarray,
    initial_parameters,
    *args,
    **kwargs,
) -> FitResult:
    """Fit a Gaussian model.

    Named parameters:
        amplitude
        center
        sigma
        offset
    """

    return fit_model(
        x,
        y,
        func=func_gaussian,
        initial_parameters=initial_parameters,
        *args,
        **kwargs,
    )


# -------------------------------------------------

__all__ = [
    "FitResult",
    "fit_model",
    "fit_lorentzian",
    "fit_gaussian",
    "fit_sine",
    "fit_cosine",
]



# -------------------------------------------------


if __name__ == "__main__":

    import matplotlib.pyplot as plt

    # -------------------------------------------------
    # Example data
    # -------------------------------------------------

    x = np.linspace(-5, 5, 300)

    y_true = func_gaussian(
        x,
        amplitude=2.0,
        center=0.8,
        sigma=0.7,
        offset=0.2,
    )

    rng = np.random.default_rng(42)

    y = y_true + rng.normal(
        loc=0.0,
        scale=0.08,
        size=x.size,
    )

    # -------------------------------------------------
    # Gaussian fit
    # -------------------------------------------------

    result = fit_gaussian(
        x,
        y,
        initial_parameters=[
            1.5,   # amplitude
            0.0,   # center
            1.0,   # sigma
            0.0,   # offset
        ],
    )

    # -------------------------------------------------
    # Access fit results
    # -------------------------------------------------

    print("\nParameter names:")
    print(result.parameter_names)

    print("\nParameters:")
    print(result.parameters)

    print("\nUncertainties:")
    print(result.uncertainties)

    print("\nNamed parameters:")
    print(result.params)

    print("\nCenter:")
    print(result["center"])

    print("\nSigma:")
    print(result["sigma"])

    print("\nRSS:")
    print(result.rss)

    print("\nRMS:")
    print(result.rms)

    # -------------------------------------------------
    # Legacy tuple unpacking still works
    # -------------------------------------------------

    parameters, uncertainties, y_fit = result

    print("\nLegacy unpacking:")
    print(parameters)
    print(uncertainties)

    # -------------------------------------------------
    # Plot
    # -------------------------------------------------

    plt.plot(
        x,
        y,
        ".",
        label="data",
    )

    plt.plot(
        x,
        result.y_fit,
        label="fit",
    )

    plt.xlabel("x")
    plt.ylabel("y")
    plt.legend()
    plt.grid()

    plt.show()
