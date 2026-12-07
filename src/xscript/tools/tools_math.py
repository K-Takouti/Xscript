import numpy as np



def math_divide(numer, denom):
    """Divide numerator by denominator elementwise.
    Both numer and denom can be a number or an array, in any combination.
    Return NaN wherever the denominator is zero.
    """

    # Broadcasting makes inputs behave as if they have matching shapes
    numer, denom = np.broadcast_arrays(
        np.asarray(numer, dtype=float),
        np.asarray(denom, dtype=float),
    )
    out = np.full(numer.shape, np.nan)
    np.divide(numer, denom, out=out, where=(denom != 0))
    return out.item() if out.ndim == 0 else out

def _check_values(args, kwargs, predicate, requirement):
    """Share naming, finite-value checks and error messages across validators."""
    values = [(f"Argument {index}", value) for index, value in enumerate(args)]
    values.extend(kwargs.items())
    for name, value in values:
        array = np.asarray(value)
        if array.dtype.kind not in "biuf":
            raise TypeError(f"{name} must contain real numerical values")
        if not np.all(np.isfinite(array)):
            raise ValueError(f"{name} must contain only finite values, got {value}")
        if not np.all(predicate(array)):
            raise ValueError(f"{name} must contain only {requirement}, got {value}")


def math_check_positive(*args, **kwargs):
    """Require finite real values greater than zero."""
    _check_values(args, kwargs, lambda x: x > 0, "positive values")


def math_check_negative(*args, **kwargs):
    """Require finite real values less than zero."""
    _check_values(args, kwargs, lambda x: x < 0, "negative values")


def math_check_zero(*args, atol=1e-12, **kwargs):
    """Require finite real values within atol of zero, in the input's units."""
    _check_tolerance(atol)
    _check_values(args, kwargs, lambda x: np.abs(x) <= atol, "values close to zero")


def math_check_nonzero(*args, atol=1e-12, **kwargs):
    """Require finite real values farther than atol from zero."""
    _check_tolerance(atol)
    _check_values(args, kwargs, lambda x: np.abs(x) > atol, "non-zero values")


def _check_tolerance(atol):
    if not np.isfinite(atol) or atol < 0:
        raise ValueError("atol must be finite and non-negative")


# --- Reposting

def report_value(
    *,
    fmt: str = ".6g",
    label_width: int = 35,
    number_width: int = 12,
    scale_width: int = 10,
    **values,
) -> None:

    """
    Print labeled values in a clean, readable format.

    Features
    --------
    - Automatically formats numbers using powers of 10 (for |exponent| >= 4).
    - Supports scalars, tuples, and NumPy arrays.
    - Converts variable names into readable labels (e.g. trap_force -> Trap force).
    - Preserves the order of the provided arguments.

    Special Keywords
    ----------------
    title / title_* : Print a section heading.
    info / info_*   : Print a highlighted information block.
    Other strings   : Print directly without formatting.

    The suffix (*) allows multiple titles or info blocks
    in the same call (e.g. title_1, title_2).

    Value Formats
    -------------
    x=1.23              -> Scalar without unit
    x=(1.23, "N")       -> Scalar with unit
    x=(1.2, 3.4)        -> Tuple
    x=((1.2, 3.4), "N") -> Tuple with unit
    x=np.array([1, 2])  -> NumPy array

    Parameters
    ----------
    fmt : str
        Number format (default: ".6g").
    label_width : int
        Width reserved for labels (default: 35).
    number_width : int
        Width reserved for numbers (default: 12).
    scale_width : int
        Width reserved for scientific notation (default: 10).
    **values
        Named values, titles, or information blocks to display.

    Example
    -------
    report_value(
        title="Trap properties",
        info="Calculated at the trap center",
        trap_force=((1.2e-6, 3.4e-6), "N"),
        trap_depth=(2.5e-4, "J"),
        title_2="Additional results",
        frequency=(1200, "Hz"),
    )
    """


    last_is_title = False
    for name, item in values.items():

        is_title = name == "title" or name.startswith("title_") 
        if is_title and not isinstance(item, str):
            raise TypeError(f"{name!r} must contain a string")

        # Preserve the original handling of all string arguments.
        if is_title and isinstance(item, str):
            last_is_title = True
            print(f"\n# ------------------ {item} ------------------\n")
            continue


        is_info = name == "info" or name.startswith("info_")
        if is_info and not isinstance(item, str):
            raise TypeError(f"{name!r} must contain a string")

        # Preserve the original handling of all string arguments.
        if is_info and isinstance(item, str):
            if last_is_title:
                print(f"# ------------------------------------ ")
                print(f" {item.strip()}")
                print(f"# ------------------------------------")
            else:
                print(f"\n# ------------------------------------ ")
                print(f" {item.strip()}")
                print(f"# ------------------------------------")
            continue

        last_is_title = False

        if isinstance(item, str):
            print(item)
            continue


        value, unit = item if isinstance(item, tuple) and len(item) == 2 and isinstance(item[1], str) else (item, "")
        label = name.replace("_", " ").capitalize()

        if np.ndim(value) > 0:
            formatted = ", ".join(format(float(v), fmt) for v in value)
            print(f"● {label:<{label_width}} = ({formatted}) {unit}")
            continue

        if value == 0:
            number = 0.0
            scale = ""
        else:
            exponent = np.floor(np.log10(abs(value)))

            if abs(exponent) >= 4:
                number = value / 10.0**exponent
                scale = f"×10^{exponent:g}"
            else:
                number = value
                scale = ""

        number_text = format(number, fmt)

        print(
            f"● {label:<{label_width}} = "
            f"{number_text:>{number_width}} "
            f"{scale:<{scale_width}} "
            f"{unit}"
        )

    print(f"\n# ------------------ END ------------------\n")

# -------------------------------------------------

__all__ = [
    "math_check_positive",
    "math_check_negative",
    "math_check_zero",
    "math_check_nonzero",
    "report_value",
]