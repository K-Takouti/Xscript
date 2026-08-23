import numpy as np

from scipy.optimize import curve_fit

from xscript.tools.tools_func import func_gaussian, func_lorentzian


def fit_model(
    x: np.ndarray,
    y: np.ndarray,
    func,
    initial_parameters: list[float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Fit a model function to x-y data based on scipy curve_fit

    Parameters
    ----------
    x, y
        Data to fit.
    func
        Model function, for example func_lorentzian.
    initial_parameters
        Initial parameter guesses for the model.

    Returns
    -------
    parameters
        Best-fit model parameters.
    uncertainties
        One-standard-deviation uncertainties of the parameters.
    y_fit
        Model evaluated using the best-fit parameters.
        
    """

    parameters, covariance = curve_fit(
        func,
        x,
        y,
        p0=initial_parameters,
    )

    uncertainties   = np.sqrt(np.diag(covariance))
    y_fit           = func(x, *parameters)

    return parameters, uncertainties, y_fit


def fit_lorentzian(
    x: np.ndarray,
    y: np.ndarray,
    initial_parameters: list[float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Fit a Lorentzian model to x-y data.

    Parameter order:
        [amplitude, center, gamma, offset]
    """
    return fit_model(
        x,
        y,
        func=func_lorentzian,
        initial_parameters=initial_parameters,
    )


def fit_gaussian(
    x: np.ndarray,
    y: np.ndarray,
    initial_parameters: list[float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Fit a Gaussian model to x-y data.

    Parameter order:
        [amplitude, center, sigma, offset]
    """
    return fit_model(
        x,
        y,
        func=func_gaussian,
        initial_parameters=initial_parameters,
    )



# -------------------------------------------------

__all__ = [
    "fit_model",
    "fit_lorentzian",
    "fit_gaussian"
]