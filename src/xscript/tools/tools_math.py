import numpy as np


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
        

# -----------------------

def report_value(
    *,
    fmt: str = ".6g",
    label_width: int = 28,
    number_width: int = 12,
    scale_width: int = 10,
    **values,
) -> None:

    for name, item in values.items():

        if isinstance(item, str):
            print(f"\n # ---  {item}\n")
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
                scale = f"×10^{exponent}"
            else:
                number = value
                scale = ""

        number_text = format(number, fmt)

        print(
            f"{label:<{label_width}} = "
            f"{number_text:>{number_width}} "
            f"{scale:<{scale_width}} "
            f"{unit}"
        )

    print(f"\n # --- \n")

        
# -------------------------------------------------

__all__ = [
    "math_check_positive",
    "math_check_negative",
    "math_check_zero",
    "math_check_nonzero",
    "report_value",
]