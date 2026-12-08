"""Fit helpers preserve curve_fit's positional and keyword options."""

import numpy as np
import pytest

from xscript.tools import fit_cosine, fit_gaussian, fit_lorentzian, fit_model, fit_sine
from xscript.tools.tools_func import func_cosine, func_gaussian, func_lorentzian, func_sine


@pytest.mark.parametrize("fit, function, parameters", [
    (fit_sine, func_sine, [2.0, 0.7, 0.2, 0.1]),
    (fit_cosine, func_cosine, [2.0, 0.7, 0.2, 0.1]),
    (fit_gaussian, func_gaussian, [2.0, 0.2, 0.7, 0.1]),
    (fit_lorentzian, func_lorentzian, [2.0, 0.2, 0.7, 0.1]),
])
def test_positional_sigma_and_absolute_sigma_are_forwarded(fit, function, parameters):
    x = np.linspace(-2.0, 2.0, 101)
    y = function(x, *parameters) + 0.002 * np.sin(11 * x)
    sigma = np.linspace(0.01, 0.03, x.size)
    positional = fit(x, y, parameters, sigma, True)
    keyword = fit(x, y, parameters, sigma=sigma, absolute_sigma=True)
    direct = fit_model(x, y, function, parameters, sigma, True)
    for result in (keyword, direct):
        np.testing.assert_allclose(result.parameters, positional.parameters)
        np.testing.assert_allclose(result.covariance, positional.covariance)
    np.testing.assert_allclose(positional.parameters, parameters, atol=0.005)
