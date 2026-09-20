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

def math_multiply(x,y):
    "TODO"
    pass

# --- 

def math_check_positive(*args, **kwargs):
    for index, value in enumerate(args):
        array = np.asarray(value)

        if np.any(array <= 0):
            raise ValueError(
                f"Argument {index} must contain only positive values, got {value}"
            )

    for name, value in kwargs.items():
        array = np.asarray(value)

        if np.any(array <= 0):
            raise ValueError(
                f"{name} must contain only positive values, got {value}"
            )
        
def math_check_negative(*args, **kwargs):
    for index, value in enumerate(args):
        array = np.asarray(value)

        if np.any(array >= 0):
            raise ValueError(
                f"Argument {index} must contain only negative values, got {value}"
            )

    for name, value in kwargs.items():
        array = np.asarray(value)

        if np.any(array >= 0):
            raise ValueError(
                f"{name} must contain only negative values, got {value}"
            )
        
def math_check_zero(*args, atol=1e-12, **kwargs):
    for index, value in enumerate(args):
        array = np.asarray(value)

        if np.any(~np.isclose(array, 0.0, atol=atol)):
            raise ValueError(
                f"Argument {index} must contain only values close to zero, got {value}"
            )

    for name, value in kwargs.items():
        array = np.asarray(value)

        if np.any(~np.isclose(array, 0.0, atol=atol)):
            raise ValueError(
                f"{name} must contain only values close to zero, got {value}"
            )

def math_check_nonzero(*args, atol=1e-12, **kwargs):
    for index, value in enumerate(args):
        array = np.asarray(value)

        if np.any(np.isclose(array, 0.0, atol=atol)):
            raise ValueError(
                f"Argument {index} must contain only non-zero values, got {value}"
            )

    for name, value in kwargs.items():
        array = np.asarray(value)

        if np.any(np.isclose(array, 0.0, atol=atol)):
            raise ValueError(
                f"{name} must contain only non-zero values, got {value}"
            )
        
# --- 



# -----------------------
import numpy as np


def report_value(
    *,
    fmt: str = ".6g",
    label_width: int = 35,
    number_width: int = 12,
    scale_width: int = 10,
    **values,
) -> None:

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

        value, unit = item if isinstance(item, tuple) else (item, "")
        label = name.replace("_", " ").capitalize()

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